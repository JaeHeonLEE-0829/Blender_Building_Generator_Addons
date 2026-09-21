"""Real derivative export checks; run with Blender in a fresh background process."""
import json
from pathlib import Path
import struct
import sys
import tempfile
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

import bpy

from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.adapters.export import (
    export_building, register_export_adapter, unregister_export_adapter)
from building_creator.core.values import digest, new_id


def counts():
    return {key: len(getattr(bpy.data, key)) for key in
            ('objects', 'scenes', 'meshes', 'lights', 'materials', 'texts')}


class ExportTests(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = bpy.context.scene
        self.bid = new_id('bldg')
        self.cid = new_id('cmp')
        mesh = bpy.data.meshes.new('Managed source')
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        mesh.update()
        self.obj = bpy.data.objects.new('Arbitrary display name', mesh)
        self.scene.collection.objects.link(self.obj)
        self.obj['bc_building_id'] = self.bid
        self.obj['bc_component_id'] = self.cid
        self.obj['bc_semantic'] = 'wall'
        self.obj['bc_payload'] = 'AUTHORING_PRIVATE_DATA'
        self.obj.modifiers.new('User-owned thickness', 'SOLIDIFY').thickness = .2
        self.obj.location = (3, 5, 2)
        unrelated = bpy.data.objects.new('Unrelated user object', None)
        self.scene.collection.objects.link(unrelated)
        unrelated.select_set(True)
        bpy.context.view_layer.objects.active = unrelated
        self.text = bpy.data.texts.new('Canonical Blueprint')
        self.text['bc_building_id'] = self.bid
        self.text['bc_role'] = 'blueprint'
        self.text.write('{"canonical": "AUTHORING_PRIVATE_DATA"}')
        self.diagnostics = Diagnostics()
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary.name)

    def tearDown(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.temporary.cleanup()

    def snapshot(self):
        self.scene.view_layers[0].update()
        source = {'matrix': [list(row) for row in self.obj.matrix_world],
                  'vertices': [list(v.co) for v in self.obj.data.vertices],
                  'faces': [list(face.vertices) for face in self.obj.data.polygons],
                  'modifiers': [(m.type, m.name, m.thickness) for m in self.obj.modifiers]}
        return {'counts': counts(), 'source': digest(source),
                'source_pointer': self.obj.as_pointer(), 'data_pointer': self.obj.data.as_pointer(),
                'blueprint': self.text.as_string(), 'selection': [o.name for o in bpy.context.selected_objects],
                'active': bpy.context.view_layer.objects.active.name, 'scene': bpy.context.scene.name,
                'filepath': bpy.data.filepath}

    def test_glb_preserves_scene_and_has_only_managed_evaluated_output(self):
        before = self.snapshot()
        output = self.folder / 'building.glb'
        result = export_building(self.scene, self.bid, output, 'GLB', self.diagnostics)
        self.assertEqual(before, self.snapshot())
        raw = output.read_bytes()
        self.assertEqual(raw[:4], b'glTF')
        length, kind = struct.unpack_from('<II', raw, 12)
        self.assertEqual(kind, 0x4E4F534A)
        document = json.loads(raw[20:20 + length])
        managed = [node for node in document['nodes'] if 'extras' in node]
        self.assertEqual([self.cid], [node['extras']['bc_component_id'] for node in managed])
        self.assertNotIn('AUTHORING_PRIVATE_DATA', json.dumps(document))
        self.assertNotIn('Unrelated user object', json.dumps(document))
        self.assertEqual(result['source_components'], 1)
        # The source triangle becomes a solidified evaluated mesh, proving modifiers
        # were baked in the derivative without being applied to the source.
        self.assertGreater(document['accessors'][0]['count'], 3)
        self.assertEqual(self.diagnostics.records[-1]['event_kind'], 'EXPORT.COMPLETE')

    def test_native_blend_is_real_and_contains_managed_derivative(self):
        before = self.snapshot()
        output = self.folder / 'building.blend'
        export_building(self.scene, self.bid, output, 'BLEND', self.diagnostics)
        self.assertEqual(before, self.snapshot())
        with bpy.data.libraries.load(str(output), link=False) as (source, target):
            self.assertEqual(len(source.scenes), 1)
            self.assertEqual(len(source.objects), 1)
            self.assertEqual(source.texts, [])
            target.scenes = source.scenes
        exported = target.scenes[0]
        self.assertEqual(exported['bc_building_id'], self.bid)
        self.assertTrue(exported['bc_export_derivative'])
        self.assertEqual(exported.objects[0]['bc_component_id'], self.cid)
        self.assertEqual(len(exported.objects[0].modifiers), 0)
        self.assertGreater(len(exported.objects[0].data.vertices), 3)

    def test_fbx_real_round_trip_and_unity_preparation(self):
        before = self.snapshot()
        for target in ('FBX', 'FBX_UNREAL', 'FBX_UNITY'):
            output = self.folder / (target + '.fbx')
            export_building(self.scene, self.bid, output, target, self.diagnostics)
            self.assertEqual(before, self.snapshot())
            self.assertTrue(output.read_bytes().startswith(b'Kaydara FBX Binary'))
        imported = bpy.data.scenes.new('Round trip target')
        with bpy.context.temp_override(scene=imported, view_layer=imported.view_layers[0]):
            self.assertEqual(bpy.ops.import_scene.fbx(filepath=str(self.folder / 'FBX.fbx'),
                                                     use_custom_props=True), {'FINISHED'})
        self.assertEqual(len(imported.objects), 1)
        self.assertEqual(imported.objects[0].get('bc_component_id'), self.cid,
                         [(obj.name, dict(obj.items())) for obj in imported.objects])
        self.assertGreater(len(imported.objects[0].data.vertices), 3)

    def test_failed_export_cleans_derivatives_and_preserves_existing_file(self):
        def fail(scene, path):
            path.write_bytes(b'partial output')
            raise OSError('Injected exporter failure')
        register_export_adapter('test:failure', '.test', fail)
        try:
            output = self.folder / 'existing.test'
            output.write_bytes(b'original file')
            before = self.snapshot()
            with self.assertRaises(OSError):
                export_building(self.scene, self.bid, output, 'test:failure', self.diagnostics)
            self.assertEqual(before, self.snapshot())
            self.assertEqual(output.read_bytes(), b'original file')
            self.assertEqual(list(self.folder.iterdir()), [output])
            self.assertEqual(self.diagnostics.incidents[-1]['severity'], 'ERROR')
            self.assertTrue(any(r.get('code') == 'BC.EXPORT.FAILED' for r in self.diagnostics.records))
        finally:
            unregister_export_adapter('test:failure')

    def test_collection_instances_and_lights_export_without_leaking_source_ids(self):
        collection = bpy.data.collections.new('Instance asset')
        asset_mesh = self.obj.data.copy()
        asset = bpy.data.objects.new('Instance asset mesh', asset_mesh)
        collection.objects.link(asset)
        instance = bpy.data.objects.new('Managed instancer', None)
        instance.instance_type = 'COLLECTION'
        instance.instance_collection = collection
        instance['bc_building_id'] = self.bid
        instance['bc_component_id'] = new_id('cmp')
        self.scene.collection.objects.link(instance)
        light_data = bpy.data.lights.new('Managed fixture light', 'POINT')
        light = bpy.data.objects.new('Managed fixture light', light_data)
        light['bc_building_id'] = self.bid
        light['bc_component_id'] = new_id('cmp')
        self.scene.collection.objects.link(light)
        before = self.snapshot()
        result = export_building(self.scene, self.bid, self.folder / 'instances.glb', 'GLB', self.diagnostics)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(result['source_components'], 3)
        self.assertEqual(result['exported_objects'], 4)

    def test_nonactive_scene_exports_the_requested_building(self):
        other = bpy.data.scenes.new('Nonactive source')
        other.collection.objects.link(self.obj)
        before = self.snapshot()
        output = self.folder / 'nonactive.glb'
        export_building(other, self.bid, output, 'GLB', self.diagnostics)
        self.assertEqual(before, self.snapshot())
        raw = output.read_bytes()
        length, _ = struct.unpack_from('<II', raw, 12)
        document = json.loads(raw[20:20 + length])
        self.assertEqual([self.cid], [node['extras']['bc_component_id']
                                     for node in document['nodes'] if 'extras' in node])

    def test_silent_export_failure_is_detected(self):
        register_export_adapter('test:missing', '.test', lambda scene, path: {'FINISHED'})
        try:
            before = self.snapshot()
            with self.assertRaises(RuntimeError):
                export_building(self.scene, self.bid, self.folder / 'missing.test', 'test:missing', self.diagnostics)
            self.assertEqual(before, self.snapshot())
            self.assertEqual(list(self.folder.iterdir()), [])
        finally:
            unregister_export_adapter('test:missing')

    def test_rejects_current_authoring_destination_and_worker_mutation(self):
        authoring = self.folder / 'authoring.blend'
        bpy.ops.wm.save_as_mainfile(filepath=str(authoring))
        before = authoring.read_bytes()
        with self.assertRaises(ValueError):
            export_building(self.scene, self.bid, authoring, 'BLEND', self.diagnostics)
        self.assertEqual(before, authoring.read_bytes())
        failures = []
        def worker():
            try:
                export_building(self.scene, self.bid, self.folder / 'worker.glb', 'GLB', self.diagnostics)
            except RuntimeError as exc:
                failures.append(str(exc))
        thread = Thread(target=worker)
        thread.start()
        thread.join()
        self.assertEqual(failures, ['Blender mutation outside main thread'])
        self.assertFalse((self.folder / 'worker.glb').exists())


if __name__ == '__main__':
    outcome = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not outcome.wasSuccessful():
        raise SystemExit(1)
