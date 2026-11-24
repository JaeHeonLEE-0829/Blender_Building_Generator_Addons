"""Copied HDRI/sun preview correctness; private Scene, actual installed runtime."""
from pathlib import Path
import tempfile,unittest
from unittest.mock import patch
import bpy
from building_creator.blender import look_runtime as look
from building_creator.blender.adapters.scene_look import SceneLookAdapter,world_facts,sun_facts,load_look,DOCUMENT
from building_creator.blender.village_runtime import inventory
from building_creator.application.services.transaction import TransactionFailure
from building_creator.validation.reconciliation import reconcile

class LookPreviewNative(unittest.TestCase):
    def setUp(self):
        self.old=bpy.context.window.scene;self.baseline={k:{v.as_pointer() for v in getattr(bpy.data,k)} for k in ('scenes','objects','worlds','lights','images','node_groups')};self.scene=bpy.data.scenes.new('Private HDRI controls');bpy.context.window.scene=self.scene;self.world=bpy.data.worlds.new('Original user World');self.world.use_nodes=True;self.world['future']={'nested':{'numbers':[1,2,3]}};self.scene.world=self.world
        self.path=Path(tempfile.gettempdir())/'owned-asymmetric-light.exr';im=bpy.data.images.new('Owned HDRI fixture',width=32,height=16,float_buffer=True);im.pixels=[v for y in range(16) for x in range(32) for v in ((5. if x<4 else .1),(.8 if x>20 else .1),(.4 if y>8 else .05),1.)];im.filepath_raw=str(self.path);im.file_format='OPEN_EXR';im.save();bpy.data.images.remove(im)
        look.load_controls(self.scene);s=self.scene.bc_environment;s.look_mode='HDRI';s.look_hdri=str(self.path)
    def tearDown(self):
        look.cancel(self.scene);bpy.context.window.scene=self.old
        # Only this isolated fixture's resources, after each method's leak audit.
        for kind in ('scenes','objects','worlds','lights','images','node_groups'):
            for obj in list(getattr(bpy.data,kind)):
                if obj.as_pointer() not in self.baseline[kind]:getattr(bpy.data,kind).remove(obj,do_unlink=True)
    def apply(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_controls(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_confirm());return load_look(self.scene)
    def test_look_preview_cancel_raw_ids_original_world_nodes_and_orphans_exact(self):
        orphan=bpy.data.images.new('Unrelated orphan Image',width=4,height=4);raw=self.scene.get(DOCUMENT);before=inventory();facts=world_facts(self.world,2);d=look.preview(self.scene);self.assertIsNot(self.world,self.scene.world);self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertEqual(facts,world_facts(self.world,2));self.assertFalse(reconcile(d['plan'],d['adapter'].bindings(d['doc'].building_id)));look.cancel(self.scene);self.assertEqual(before,inventory());self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertEqual(self.world,self.scene.world);self.assertEqual(facts,world_facts(self.world,2));self.assertIn(orphan,bpy.data.images[:])
    def test_look_independent_world_and_sun_preview_changes_only_selected_component(self):
        doc=self.apply();adapter=SceneLookAdapter(self.scene);sun=adapter.sun(doc.building_id);world=self.scene.world;native=(sun.as_pointer(),sun.data.as_pointer(),sun_facts(sun));look.load_controls(self.scene);self.scene.bc_environment.look_strength=.8;doc2=self.apply();sun2=adapter.sun(doc.building_id);self.assertEqual(native,(sun2.as_pointer(),sun2.data.as_pointer(),sun_facts(sun2)));self.assertEqual(doc.building_id,doc2.building_id)
        look.load_controls(self.scene);self.scene.bc_environment.look_sun_energy=4;before=inventory();world=self.scene.world;original=sun_facts(sun2);d=look.preview(self.scene);self.assertEqual(world,self.scene.world);self.assertNotEqual(sun2,d['adapter'].sun(doc.building_id));self.assertFalse(reconcile(d['plan'],SceneLookAdapter(self.scene).bindings(doc.building_id)));look.cancel(self.scene);self.assertEqual(before,inventory());self.assertEqual(sun2,adapter.sun(doc.building_id));self.assertEqual(original,sun_facts(sun2))
    def test_look_restore_preview_cancel_then_confirm_and_disable_sun(self):
        doc=self.apply();look.load_controls(self.scene);self.scene.bc_environment.look_sun_enabled=False;off=self.apply();self.assertFalse(any(o.get('bc_scene_look_id')==doc.building_id for o in self.scene.objects));look.load_controls(self.scene);self.scene.bc_environment.look_sun_enabled=True;self.apply();look.load_controls(self.scene);self.scene.bc_environment.look_mode='RESTORE';raw=self.scene[DOCUMENT];before=inventory();world=self.scene.world;look.preview(self.scene);self.assertEqual(self.world,self.scene.world);self.assertEqual(raw,self.scene[DOCUMENT]);look.cancel(self.scene);self.assertEqual(world,self.scene.world);self.assertEqual(before,inventory());self.apply();self.assertEqual(self.world,self.scene.world);self.assertFalse(load_look(self.scene).data['active']);self.assertNotIn('bc_original_world',self.scene)
    def test_look_native_failure_and_confirmation_persistence_failure_restore_exact(self):
        before=inventory();raw=self.scene.get(DOCUMENT);original=world_facts(self.world,2)
        with patch.object(look.PreviewAdapter,'persist',side_effect=RuntimeError('owned PRECOMMIT fault')):
            with self.assertRaises(TransactionFailure):look.preview(self.scene)
        self.assertEqual(before,inventory());self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertEqual(original,world_facts(self.world,2));self.assertFalse(look._drafts)
        d=look.preview(self.scene);preview=inventory()
        def fail(adapter,doc,plan):adapter.scene[DOCUMENT]=doc.dumps();raise RuntimeError('owned publication fault')
        with patch.object(SceneLookAdapter,'persist',fail):
            with self.assertRaisesRegex(RuntimeError,'publication'):look.confirm(self.scene)
        self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertEqual(preview,inventory());look.cancel(self.scene);self.assertEqual(before,inventory())
    def test_look_source_change_blocks_confirm_but_cancel_does_not_depend_on_file(self):
        before=inventory();d=look.preview(self.scene);saved=self.path.read_bytes();self.path.write_bytes(saved+b'owned external file change')
        try:
            with self.assertRaisesRegex(ValueError,'HDRI'):look.confirm(self.scene)
            look.cancel(self.scene);self.assertEqual(before,inventory())
        finally:self.path.write_bytes(saved)
    def test_look_late_user_pixel_and_sun_edits_are_retained_on_cancel(self):
        d=look.preview(self.scene);world=self.scene.world;sun=d['adapter'].sun(d['doc'].building_id);sun.location.x+=.1234567;sun['future']={'user':True};image=next(n.image for n in world.node_tree.nodes if getattr(n,'image',None));image.pixels[0]=9.25
        with self.assertRaises(ValueError):look.confirm(self.scene)
        look.cancel(self.scene);self.assertEqual(self.world,self.scene.world);self.assertIsNone(self.scene.get(DOCUMENT));self.assertEqual(9.25,image.pixels[0]);self.assertEqual(True,sun['future']['user']);self.assertAlmostEqual(.1234567,sun.location.x,places=7);refs=[self.scene[k] for k in self.scene.keys() if k.startswith('bc_look_recovered_')];self.assertIn(world,refs);self.assertIn(sun,refs);self.assertTrue(sun['bc_detached']);self.assertFalse(look._drafts)
    def test_look_save_boundary_cancels_preview_before_writing_and_retains_late_edits(self):
        from building_creator.blender.runtime import before_save
        before=inventory();look.preview(self.scene);before_save();self.assertFalse(look._drafts);self.assertEqual(before,inventory());self.assertEqual(self.world,self.scene.world)
        look.preview(self.scene);edited=self.scene.world;next(n for n in edited.node_tree.nodes if n.type=='BACKGROUND').inputs['Strength'].default_value=1.25;before_save();self.assertFalse(look._drafts);self.assertEqual(self.world,self.scene.world);self.assertIsNone(self.scene.get(DOCUMENT));self.assertIn(edited,[self.scene[k] for k in self.scene.keys() if k.startswith('bc_look_recovered_')]);self.assertEqual(1.25,next(n for n in edited.node_tree.nodes if n.type=='BACKGROUND').inputs['Strength'].default_value)
    def test_look_invalid_hdr_decode_does_not_leak_an_image_or_world(self):
        bad=Path(tempfile.gettempdir())/'owned-invalid-light.exr';bad.write_bytes(b'Not an HDRI');self.scene.bc_environment.look_hdri=str(bad);before=inventory();raw=self.scene.get(DOCUMENT)
        with self.assertRaises(TransactionFailure):look.preview(self.scene)
        self.assertEqual(before,inventory());self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertEqual(self.world,self.scene.world);self.assertFalse(look._drafts)
