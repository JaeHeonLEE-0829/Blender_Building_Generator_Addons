"""Real registration, persistence, explicit resolution and undo smoke checks."""
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter,object_facts
from building_creator.blender.adapters.editing import resolve_edit
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.values import digest


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        building_creator.register()

    def tearDown(self):
        building_creator.unregister()
        for obj in list(bpy.data.objects):
            if obj.get('bc_building_id'):
                bpy.data.objects.remove(obj,do_unlink=True)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id'):
                bpy.data.texts.remove(text)

    def build(self):
        blueprint=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        with runtime.MutationGuard():
            return runtime.service().generate(blueprint)

    def test_register_defers_initial_lifecycle_scan(self):
        building_creator.unregister()
        original=runtime.lifecycle
        calls=[]
        def forbidden(*args):
            calls.append(args)
            raise AssertionError('lifecycle scan ran synchronously during register')
        runtime.lifecycle=forbidden
        try:
            building_creator.register()
            self.assertEqual([],calls)
            self.assertTrue(bpy.app.timers.is_registered(runtime._initial_lifecycle))
        finally:
            building_creator.unregister()
            runtime.lifecycle=original

    def test_register_unregister_idempotent_and_operator(self):
        building_creator.register()
        self.assertTrue(hasattr(bpy.types.Scene,'bc_settings'))
        self.assertEqual(1,bpy.app.handlers.load_post.count(runtime.lifecycle))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='CAPTURE'))
        building_creator.unregister(); building_creator.unregister()
        self.assertNotIn(runtime.lifecycle,bpy.app.handlers.load_post)
        self.assertFalse(hasattr(bpy.types.Scene,'bc_settings'))

    def test_save_reopen_restores_blueprint_and_reconciliation(self):
        blueprint,plan,_=self.build(); bid=blueprint.building_id; expected=blueprint.hash
        with tempfile.TemporaryDirectory() as folder:
            path=str(Path(folder)/'roundtrip.blend')
            bpy.ops.wm.save_as_mainfile(filepath=path)
            bpy.ops.wm.open_mainfile(filepath=path)
            self.assertEqual(expected,load_blueprint(bid).hash)
            self.assertEqual(plan.hash,load_plan(bid).hash)
            self.assertEqual([],runtime.service().health(load_blueprint(bid),load_plan(bid)))

    def test_external_edit_accept_detach_restore(self):
        blueprint,plan,_=self.build(); bid=blueprint.building_id
        obj=next(o for o in bpy.context.scene.objects if o.get('bc_building_id')==bid and o.type=='MESH')
        obj.location.x+=.5; bpy.context.view_layer.update()
        blueprint,plan=resolve_edit(bpy.context.scene,obj,blueprint,plan,'ACCEPT',runtime.diagnostics())
        self.assertEqual('OVERRIDDEN',blueprint.to_dict()['components'][obj['bc_component_id']]['state']['override'])
        self.assertEqual([],runtime.service().health(blueprint,plan))
        blueprint,plan=resolve_edit(bpy.context.scene,obj,blueprint,plan,'DETACH',runtime.diagnostics())
        self.assertTrue(obj['bc_detached'])
        obj.location.x+=2; bpy.context.view_layer.update()
        self.assertEqual([],runtime.service().health(blueprint,plan))
        before=digest(object_facts(obj))
        _,plan,_=runtime.service().generate(blueprint,plan)
        self.assertEqual(before,digest(object_facts(obj)))

    def test_modifier_and_material_edit_observed(self):
        blueprint,plan,_=self.build(); bid=blueprint.building_id
        obj=next(o for o in bpy.context.scene.objects if o.get('bc_building_id')==bid and o.type=='MESH')
        modifier=obj.modifiers.new('User bevel','BEVEL')
        before=digest(object_facts(obj)); modifier.width=.8
        self.assertNotEqual(before,digest(object_facts(obj)))
        before=digest(object_facts(obj))
        obj.data.materials[0].node_tree.nodes.get('Principled BSDF').inputs['Roughness'].default_value=.13
        self.assertNotEqual(before,digest(object_facts(obj)))


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        raise SystemExit(1)
