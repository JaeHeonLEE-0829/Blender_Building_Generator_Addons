"""Run with Blender --background --factory-startup --python this_file.py."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import bpy
from building_creator.assets import content_hash
from building_creator.blender.adapters.execution import object_facts
from building_creator.blender.adapters.thumbnails import render_thumbnail
from building_creator.core.values import canonical_json, stable_id, Transform
from building_creator.application.services.disk_cache import ManagedCache
from building_creator.blender import cache_runtime


def metadata(profile='PROP_3Q', mode='AUTO_STUDIO'):
    return dict(asset_schema_version='1.0.0', asset_id=stable_id('ast', 'thumbnail-test', profile), version='1.0.0',
                type='STATIC_ASSET', semantic='FIXTURE.TEST', display_name='Thumbnail fixture',
                content_hash=content_hash({'fixture': 'cube'}), source={'kind': 'OBJECT', 'locator': 'fixture'},
                adapter_transform=Transform().to_dict(), anchors=[], ports=[], clearance=[],
                compatibility=dict(building_types=[], architectural_styles=[], regions=[], eras=[], hosts=[],
                                   render_styles=[], required_capabilities=[]), lod={},
                thumbnail=dict(mode=mode, path='unused.png', profile=profile, version=1),
                extensions={'org.buildingcreator.thumbnail': {'size': 96, 'samples': 4}})


def counts():
    return tuple(len(getattr(bpy.data, name)) for name in ('objects', 'meshes', 'cameras', 'lights', 'worlds', 'scenes', 'materials'))


class ThumbnailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bpy.ops.mesh.primitive_cube_add(size=2)
        cls.source = bpy.context.object
        cls.source.location = (2, 3, 1)
        cls.source['user_property'] = 'preserve me'
        material = bpy.data.materials.new('Thumbnail Source Material')
        material.diffuse_color = (.7, .2, .1, 1)
        cls.source.data.materials.append(material)
        cls.material = material
        bpy.context.view_layer.update()

    @classmethod
    def tearDownClass(cls):
        mesh = cls.source.data
        bpy.data.objects.remove(cls.source, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        bpy.data.materials.remove(cls.material)

    def test_profiles_render_cache_preserve_source_and_cleanup(self):
        for profile in ('WINDOW_FRONT', 'PROP_3Q', 'PROFILE_SIDE', 'MATERIAL_SPHERE', 'CUSTOM'):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as directory:
                document = metadata(profile)
                if profile == 'CUSTOM':
                    document['extensions']['org.buildingcreator.thumbnail'].update(camera_position=[5, -5, 4], target=[2, 3, 1])
                before = canonical_json(object_facts(self.source))
                before_counts, active_scene = counts(), bpy.context.scene
                with patch.object(cache_runtime,'store',return_value=ManagedCache(directory,reserve=0)):
                    output = render_thumbnail(self.source, document, Path(directory) / 'output.png')
                    data = output.read_bytes()
                    self.assertEqual((96, 96), struct.unpack('>II', data[16:24]))
                    self.assertGreater(len(data), 200)
                    # Load pixels to prove this is rendered geometry, not an empty image.
                    image = bpy.data.images.load(str(output), check_existing=False)
                    try:
                        self.assertGreater(max(image.pixels[3::4]), .1)
                    finally:
                        bpy.data.images.remove(image)
                    cache = next((Path(directory) / 'managed-v1' / 'thumbnail').glob('*.png'))
                    stamp = cache.stat().st_mtime_ns
                    second = render_thumbnail(self.source, document, Path(directory) / 'second.png')
                    self.assertEqual(data, second.read_bytes())
                    self.assertEqual(stamp, cache.stat().st_mtime_ns)
                    if profile == 'PROP_3Q':
                        cache.write_bytes(b'incomplete render')
                        rebuilt = render_thumbnail(self.source, document)
                        self.assertEqual(data, rebuilt.read_bytes())
                self.assertEqual(before, canonical_json(object_facts(self.source)))
                self.assertEqual('preserve me', self.source['user_property'])
                self.assertEqual(before_counts, counts())
                self.assertEqual(active_scene, bpy.context.scene)

    def test_missing_context_and_failed_render_cleanup(self):
        before = counts()
        document = metadata('CUSTOM')
        with self.assertRaisesRegex(ValueError, 'camera_position'):
            render_thumbnail(self.source, document)
        with self.assertRaisesRegex(ValueError, '3D View'):
            render_thumbnail(self.source, metadata(mode='VIEWPORT'))
        original_camera = bpy.context.scene.camera
        bpy.context.scene.camera = None
        try:
            with self.assertRaisesRegex(ValueError, 'scene camera'):
                render_thumbnail(self.source, metadata(mode='CAMERA'))
        finally:
            bpy.context.scene.camera = original_camera
        bpy.ops.mesh.primitive_cube_add()
        untextured = bpy.context.object
        after_source = counts()
        try:
            with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'LOCALAPPDATA': directory}):
                with self.assertRaisesRegex(ValueError, 'source material'):
                    render_thumbnail(untextured, metadata('MATERIAL_SPHERE'))
            self.assertEqual(after_source, counts())
        finally:
            mesh = untextured.data
            bpy.data.objects.remove(untextured, do_unlink=True)
            bpy.data.meshes.remove(mesh)
        self.assertEqual(before, counts())

    def test_camera_and_user_image_modes(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'LOCALAPPDATA': directory}):
            camera_data = bpy.data.cameras.new('Thumbnail Test Camera')
            camera = bpy.data.objects.new('Thumbnail Test Camera', camera_data)
            bpy.context.scene.collection.objects.link(camera)
            original = bpy.context.scene.camera
            bpy.context.scene.camera = camera
            camera.location = (2, -4, 1)
            from mathutils import Vector
            camera.rotation_euler = (Vector((2, 3, 1)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
            bpy.context.view_layer.update()
            try:
                output = render_thumbnail(self.source, metadata(mode='CAMERA'))
                document = metadata(mode='USER_IMAGE')
                document['thumbnail']['path'] = str(output)
                converted = render_thumbnail(None, document)
                self.assertEqual(b'\x89PNG\r\n\x1a\n', converted.read_bytes()[:8])
                self.assertEqual((96, 96), struct.unpack('>II', converted.read_bytes()[16:24]))
            finally:
                bpy.context.scene.camera = original
                bpy.data.objects.remove(camera, do_unlink=True)
                bpy.data.cameras.remove(camera_data)


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ThumbnailTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
