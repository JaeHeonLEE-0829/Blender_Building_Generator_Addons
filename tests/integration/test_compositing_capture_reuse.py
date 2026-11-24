"""Private capture regressions for physical EXR reuse and failed prepared bindings."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest

import bpy
from building_creator.blender import compositor_inputs, compositor_prepared
from building_creator.blender.compositor_capture import Capture, read_completed
from building_creator.blender.compositor_resource import _bind_native_references, tree_facts
from building_creator.core.values import canonical_json, digest, new_id
from test_asset_sources import _ids
from test_compositing_capture import fixture


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CapturePlateReuseNative(unittest.TestCase):
    def setUp(self):
        self.start = set(_ids())

    def tearDown(self):
        extras = [item for key, item in _ids().items() if key not in self.start]
        if extras:
            bpy.data.batch_remove(extras)

    def test_transparent_film_reuses_full_and_background_alpha_at_native_resolution(self):
        scene, vfx = fixture()
        scene.render.film_transparent = True
        layer = scene.view_layers[0]
        before = set(_ids())
        with TemporaryDirectory() as tmp:
            job = Capture(scene, vfx, layer, directory=Path(tmp))
            try:
                deadline = monotonic() + 180
                while job.poll() is None:
                    self.assertLess(monotonic(), deadline)
                    sleep(.1)
                refs, receipt = job.result()
                passes = receipt['passes']
                self.assertEqual(passes['FULL'], passes['FULL_COVERAGE'])
                self.assertEqual(passes['BACKGROUND'], passes['BG_COVERAGE'])
                self.assertNotEqual(passes['FULL']['sha256'], passes['BACKGROUND']['sha256'])
                phases = [v['phase'] for v in receipt['timings']]
                self.assertNotIn('FULL_COVERAGE', phases)
                self.assertNotIn('BG_COVERAGE', phases)
                self.assertEqual(len(phases), receipt['scene_renders'] + receipt['compositor_renders'])
                self.assertEqual('Alpha', refs['BG_MASK']['channel'])
                self.assertEqual(refs['FULL']['sha256'], refs['FULL_MASK']['sha256'])
                self.assertEqual(refs['BACKGROUND']['sha256'], refs['BG_MASK']['sha256'])
                for ref in refs.values():
                    compositor_inputs.resolve(ref)
            finally:
                job.cancel()
                job.cleanup()
        self.assertTrue(scene.render.film_transparent)
        self.assertEqual(before, set(_ids()))

    def test_failure_after_recovering_a_missing_guide_restores_exact_resources(self):
        for reuse_existing in (False, True):
            with self.subTest(reuse_existing=reuse_existing), TemporaryDirectory() as tmp:
                root = Path(tmp)
                image = bpy.data.images.new('Coverage binding test', width=2, height=2, float_buffer=True)
                image.file_format = 'OPEN_EXR'
                path = root / 'guide.exr'
                try:
                    image.filepath_raw = str(path)
                    image.save()
                finally:
                    bpy.data.images.remove(image)
                group = bpy.data.node_groups.new('Existing prepared input', 'CompositorNodeTree')
                group.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
                output = group.nodes.new('NodeGroupOutput')
                output[compositor_prepared.PORT] = True
                key = new_id('ctail')
                group[compositor_prepared.TAG] = key
                group[compositor_prepared.INPUTS] = canonical_json({})
                group['bc_compositor_observation_version'] = 3
                _bind_native_references(group, key)
                stamp = digest(tree_facts(group))
                group['bc_look_realized'] = stamp
                reference = dict(version=1, tree_id=key, sha256=stamp, inputs={})
                transport = compositor_prepared.export(group, reference, root/'tail.blend')
                if not reuse_existing:
                    bpy.data.node_groups.remove(group)
                item = dict(file=path.name, sha256=sha(path), bytes=path.stat().st_size)
                recovered = dict(image_id=new_id('cimg'), sha256=item['sha256'], size=[2,2])
                absent = dict(image_id=new_id('cimg'), sha256='f'*64, size=[2,2])
                receipt = dict(capture_version='1.3.0', size=[2,2], prepared_tail=transport,
                    probe_contract=dict(version=2, emission='original black minus emission-muted black',
                        transmission='emission-muted white minus black', original_closure_coverage_preserved=True),
                    passes={'EMISSION':item}, prepared_inputs={'EMISSION':recovered, 'FULL':absent})
                manifest = root/'capture-result.json'
                manifest.write_text(json.dumps(receipt), encoding='utf8')
                before = set(_ids())
                prepared = {}
                with self.assertRaisesRegex(ValueError, '파생 파일 대응'):
                    read_completed(root, expected_sha256=sha(manifest), prepared=prepared)
                self.assertEqual(before, set(_ids()))
                self.assertEqual({}, prepared)
                if reuse_existing:
                    compositor_prepared.verify(group, reference)
                    bpy.data.node_groups.remove(group)
