from pathlib import Path
from unittest.mock import patch
import tempfile,json
import bpy
from test_look_preview_native import LookPreviewNative
from building_creator.blender import look_runtime as look,thumbnail_jobs,preset_browser_index as indexing
from building_creator.blender.persistence import lighting_presets as library
from building_creator.blender.adapters.scene_look import load_look
from building_creator.blender.village_runtime import inventory
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.lighting_presets import BINDING

class LightingBrowserNative(LookPreviewNative):
    def setUp(self):
        super().setUp();self.root=Path(tempfile.mkdtemp(prefix='owned-light-browser-',dir=tempfile.gettempdir()));self.directory_patch=patch.object(library,'directory',return_value=self.root);self.directory_patch.start();self.thumbnail_patch=patch.object(thumbnail_jobs,'lighting',return_value=self.root/'not-rendered.png');self.thumbnail_patch.start()
    def tearDown(self):
        indexing.shutdown();self.thumbnail_patch.stop();self.directory_patch.stop();super().tearDown()
    def test_lighting_browser_public_save_preserves_scene_and_original_source(self):
        doc=self.apply();raw=doc.dumps();before=inventory();original=self.path.read_bytes();s=self.scene.bc_environment;s.look_preset_name='실제 저장';s.look_preset_copy=True;self.assertEqual({'FINISHED'},bpy.ops.building_creator.lighting_preset_save());paths=list(self.root.glob('*/preset.json'));self.assertEqual(1,len(paths));self.assertEqual(raw,load_look(self.scene).dumps());self.assertEqual(before,inventory());self.assertEqual(original,self.path.read_bytes());p=library.read(paths[0]);self.assertEqual('실제 저장',p.data['name']);self.assertNotEqual(str(self.path),library.resolve_hdri(p,paths[0]));self.assertEqual(1,thumbnail_jobs.lighting.call_count)
    def test_lighting_browser_selection_preview_adopts_current_id_and_preserves_opaque(self):
        target=self.apply();source=SceneLookDocument().controls({**target.data['lighting'],'strength':.33});source=source.edited(lambda d:(d.update(future_root={'preserved':True}),d['extensions'].update(future={'x':[1,2]})));path=library.save(source,'선택 조명',copy_hdri=True);before=load_look(self.scene).dumps();lib=indexing.get_library('LIGHT',self.scene);lib.poll();self.assertEqual(1,len(lib.items));item=next(iter(lib.items.values()));indexing.activate(lib,item,bpy.context);self.assertEqual(before,load_look(self.scene).dumps());self.assertEqual(str(path),self.scene.bc_environment.look_preset_path);self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_controls(action='PREVIEW'));draft=look._drafts[self.scene.as_pointer()];self.assertEqual(target.building_id,draft['doc'].building_id);self.assertNotEqual(source.building_id,draft['doc'].building_id);self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_confirm());after=load_look(self.scene);self.assertEqual(target.building_id,after.building_id);self.assertEqual({'preserved':True},after.data['future_root']);self.assertEqual({'x':[1,2]},after.data['extensions']['future']);self.assertEqual(library.read(path).data['preset_id'],after.data['extensions'][BINDING]['preset_id']);self.assertEqual('',self.scene.bc_environment.look_preset_path)
    def test_lighting_browser_changed_preset_blocks_confirm_cancel_exact(self):
        target=self.apply();source=target.controls({'strength':.42});path=library.save(source,'元',copy_hdri=True);look.load_preset(self.scene,path);before=inventory();raw=load_look(self.scene).dumps();look.preview(self.scene);data=json.loads(path.read_text());data['name']='user edit during preview';path.write_text(json.dumps(data),encoding='utf8');self.assertEqual({'CANCELLED'},bpy.ops.building_creator.scene_look_confirm());self.assertTrue(look._drafts);look.cancel(self.scene);self.assertEqual(before,inventory());self.assertEqual(raw,load_look(self.scene).dumps());self.assertEqual('user edit during preview',library.read(path).data['name'])
    def test_lighting_browser_restore_does_not_require_missing_old_hdri(self):
        self.apply();original=self.path.read_bytes();self.path.unlink();self.scene.bc_environment.look_mode='RESTORE'
        try:self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_controls(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_confirm());self.assertEqual(self.world,self.scene.world);self.assertFalse(load_look(self.scene).data['active'])
        finally:self.path.write_bytes(original)
