"""Installed bridge coverage; no cached display view can authorize a command."""
from types import SimpleNamespace
from unittest.mock import patch
import time, unittest
import bpy
from building_creator.core.environment import EnvironmentDocument
from building_creator.blender import display_environment as display
from building_creator.blender.adapters import environment as authority
from building_creator.application.services.display_environment import DisplayEnvironment


class DisplayNative(unittest.TestCase):
    def setUp(self):
        import building_creator
        if not hasattr(bpy.types.Scene, 'bc_environment'):
            building_creator.register()
        self.scene = bpy.data.scenes.new('BC private display read')
        self.scene['bc_environment_document'] = EnvironmentDocument().dumps()
        self.context = SimpleNamespace(scene=self.scene, region=SimpleNamespace(type='UI', width=600))

    def tearDown(self):
        display.clear(); bpy.data.scenes.remove(self.scene)

    def ready(self):
        deadline = time.monotonic()+15
        while time.monotonic()<deadline:
            result=display.state(self.scene)
            if result.status!='PENDING':return result
            time.sleep(.005)
        self.fail('Display worker did not finish')

    def test_panel_nested_enum_reads_are_immutable_but_commands_read_fresh(self):
        from building_creator.blender.property_groups import fences, roads, vegetation, environment
        from building_creator.blender.property_groups.environment import BCEnvironmentSettings
        if not hasattr(bpy.types.Scene, 'bc_environment'):
            self.fail('Installed add-on was not registered')
        self.assertEqual('READY',self.ready().status)
        seen=[]
        class FakePanel:
            @classmethod
            def poll(cls,c):return display.load_environment(c.scene) is not None
            def draw(panel,c):
                doc=display.load_environment(c.scene);seen.append(doc)
                s=c.scene.bc_environment
                fences.options(s,'parcel');roads.options(s,'road');vegetation.grounds(s,c);environment.parcel_items(s,c)
                with self.assertRaises(TypeError):doc.data['seed']=98
        FakePanel=display.display_panel(FakePanel)
        with patch.object(authority,'load_environment',wraps=authority.load_environment) as fresh:
            for _ in range(3):
                self.assertTrue(FakePanel.poll(self.context));FakePanel().draw(self.context)
            self.assertEqual(0,fresh.call_count)
            first=display.load_environment(self.scene);second=display.load_environment(self.scene)
            self.assertEqual(2,fresh.call_count);self.assertIsNot(first,second)
            self.assertIs(type(first),EnvironmentDocument)
        self.assertTrue(all(isinstance(v,DisplayEnvironment) for v in seen))
        self.assertTrue(all(v is seen[0] for v in seen))
        self.assertIsNone(display._scope.get())

    def test_raw_change_error_future_version_and_deleted_scene_have_no_stale_widgets(self):
        import json
        original=self.scene['bc_environment_document'];self.ready()
        class BC_PT_environment:
            @classmethod
            def poll(cls,c):return True
            def draw(self,c):raise AssertionError('Invalid/read-only document exposed edit widgets')
        Base=display.display_panel(BC_PT_environment)
        labels=[]
        panel=Base();panel.layout=SimpleNamespace(label=lambda **kw:labels.append(kw),column=lambda:None)
        self.scene['bc_environment_document']=0
        self.assertEqual('ERROR',display.state(self.scene).status)
        panel.draw(self.context)
        self.assertEqual(0,self.scene['bc_environment_document'])
        # Malformed input is a visible error, never a new default document.
        self.scene['bc_environment_document']='{broken';self.assertEqual('ERROR',self.ready().status)
        self.assertTrue(Base.poll(self.context));panel.draw(self.context)
        self.assertEqual('{broken',self.scene['bc_environment_document'])
        # Error text wrapping uses layout.label only.
        raw=json.loads(original);raw['version']='900.0.0'
        self.scene['bc_environment_document']=json.dumps(raw)
        self.assertTrue(self.ready().view.read_only);panel.draw(self.context)
        self.assertTrue(labels)
        pointer=self.scene.as_pointer();other=bpy.data.scenes.new('BC private temporary display read')
        other['bc_environment_document']=original;display.state(other);key=other.as_pointer();bpy.data.scenes.remove(other)
        display._tick();self.assertNotIn(key,display._reads.slots);self.assertIn(pointer,display._reads.slots)
        display.clear();self.assertFalse(display._reads.slots);self.assertFalse(bpy.app.timers.is_registered(display._tick))

    def test_scope_is_reset_even_when_a_panel_raises(self):
        self.ready()
        class BrokenPanel:
            @classmethod
            def poll(cls,c):return True
            def draw(self,c):raise RuntimeError('injected display error')
        BrokenPanel=display.display_panel(BrokenPanel)
        with self.assertRaisesRegex(RuntimeError,'injected'):BrokenPanel().draw(self.context)
        self.assertIsNone(display._scope.get())
        self.assertIs(type(display.load_environment(self.scene)),EnvironmentDocument)
