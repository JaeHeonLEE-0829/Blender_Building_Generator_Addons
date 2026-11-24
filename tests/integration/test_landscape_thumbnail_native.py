import unittest,tempfile,hashlib,json
from pathlib import Path
from unittest.mock import patch
import bpy
from building_creator.blender import environment_runtime,thumbnail_jobs,thumbnail_worker
from building_creator.application.commands.village import group_existing,capture
from building_creator.core.city import CityDocument
from building_creator.generators.districts import green
from building_creator.blender.persistence import villages


class LandscapeThumbnailNative(unittest.TestCase):
    def setUp(self):self._prev_dev_regions=environment_runtime._development_regions

    def bundle(self,path):
        e,c,vid=group_existing(green(),CityDocument().edited(lambda d:d.update(version='1.2.0')),'green thumbnail');bundle=capture(e,c,vid,{});villages.write(path,bundle);return {'village_preset':str(path),'preset_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'output':str(path.with_suffix('.png'))}

    def tearDown(self):environment_runtime._development_regions=self._prev_dev_regions

    def test_request_captures_explicit_or_all_regions_scope(self):
        from building_creator.core.environment import REGIONS
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'green.bcvillage.json';self.bundle(path)
            with patch.object(thumbnail_jobs,'_enqueue',side_effect=lambda job,force:job):
                environment_runtime._development_regions=frozenset(('GREEN',));dev=thumbnail_jobs.village(path);environment_runtime._development_regions=frozenset();normal=thumbnail_jobs.village(path)
            self.assertEqual(['GREEN'],dev['development_regions']);self.assertEqual(sorted(set(REGIONS)-{'RESIDENTIAL'}),normal['development_regions']);self.assertEqual(dev['hash'],normal['hash']);self.assertEqual(dev['preset_sha256'],normal['preset_sha256'])

    def test_actual_worker_scene_assembly_works_by_default_and_restores_scope(self):
        from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
        from building_creator.validation.reconciliation import reconcile
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'green.bcvillage.json';job=self.bundle(path);assembled=[]
            def inspect(scene,*a,**kw):
                e=load_environment(scene);self.assertTrue(e);self.assertEqual([],reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(e.building_id)));self.assertEqual(4,len(e.data['facilities']));assembled.append(e.building_id)
            before=environment_runtime._development_regions
            with patch.object(thumbnail_worker,'render',side_effect=inspect):thumbnail_worker.main(job)
            self.assertEqual(1,len(assembled));self.assertEqual(before,environment_runtime._development_regions);self.assertFalse(Path(job['output']).exists())
            with patch.object(thumbnail_worker,'render',side_effect=inspect):thumbnail_worker.main({**job,'development_regions':['GREEN']})
            self.assertEqual(2,len(assembled));self.assertEqual(before,environment_runtime._development_regions)
            with self.assertRaisesRegex(ValueError,'최종 게이트'):
                with patch.object(thumbnail_worker,'render',side_effect=AssertionError('Explicitly restricted request must block')):thumbnail_worker.main({**job,'development_regions':[]})
            self.assertEqual(before,environment_runtime._development_regions)
            with self.assertRaisesRegex(ValueError,'개발 환경 범위'):thumbnail_worker.main({**job,'development_regions':['UNKNOWN']})
            self.assertEqual(before,environment_runtime._development_regions)
