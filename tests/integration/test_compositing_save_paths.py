"""Save-time migration of legacy packed compositor labels, without re-adoption."""
from pathlib import Path
import os
import unittest
from unittest.mock import patch
import bpy
from building_creator.blender.adapters.scene_look import load_look,SceneLookAdapter
from building_creator.blender.compositor_resource import CompositorResource,prepare_save
from building_creator.blender.compositor_inputs import packed_bytes
from building_creator.validation.reconciliation import reconcile


class CompositorSavePathsNative(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.open_mainfile(filepath=os.environ['BC_COMPOSITOR_LEGACY_FILE'])
        self.scene=next(s for s in bpy.data.scenes if s.get('bc_compositor_original_set'))
        self.doc=load_look(self.scene)
        self.images=[im for im in bpy.data.images if im.get('bc_compositor_image_id')]

    def state(self):
        return (self.scene['bc_scene_look_document'],dict(self.scene.compositing_node_group.items()),
                [(im.name,im.filepath,packed_bytes(im)) for im in self.images])

    def test_path_edit_is_not_adopted_as_a_save_migration(self):
        image=self.images[0];image.filepath+='user-edit';before=self.state()
        with self.assertRaises(ValueError):prepare_save()
        self.assertEqual(before,self.state())

    def test_partial_migration_failure_restores_paths_and_observation_metadata(self):
        before=self.state();original=CompositorResource.actual
        def fail(resource,tree):
            if any(not im.filepath.startswith('//') for im in self.images):raise RuntimeError('injected save migration failure')
            return original(resource,tree)
        with patch.object(CompositorResource,'actual',fail):
            with self.assertRaisesRegex(RuntimeError,'injected'):prepare_save()
        self.assertEqual(before,self.state())

    def test_save_as_other_directories_keeps_document_bytes_and_realized_bindings(self):
        raw=self.scene['bc_scene_look_document'];payloads=[packed_bytes(im) for im in self.images]
        evidence=Path(os.environ['BC_COMPOSITOR_EVIDENCE'])
        for directory in ('first-save','second-save'):
            target=evidence/directory/'Compositor.blend';target.parent.mkdir(exist_ok=True)
            bpy.ops.wm.save_as_mainfile(filepath=str(target))
            self.assertEqual(raw,self.scene['bc_scene_look_document'])
            self.assertEqual(payloads,[packed_bytes(im) for im in self.images])
            self.assertTrue(all(Path(im.filepath).is_absolute() for im in self.images))
            self.assertFalse(reconcile(self.doc.plan(),SceneLookAdapter(self.scene).bindings(self.doc.building_id)))
