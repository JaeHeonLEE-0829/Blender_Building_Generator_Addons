"""Contract tests for kits and the existing shared/individual city edit flow."""
from pathlib import Path
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from importlib.util import find_spec
if find_spec('building_creator.core.city') is None:
    if __name__=='__main__':
        print('SKIP: city mode is developed separately; run in a combined compatibility snapshot.')
        raise SystemExit(0)
    raise unittest.SkipTest('City mode is not included in this checkout.')
from building_creator.blender import runtime,city_catalog
from building_creator.blender.adapters.city import CityAdapter,load_city,roots,root_for,source_collection
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.property_groups.settings import synchronize
from building_creator.core.city import CityDocument,placement
from building_creator.operators.city_jobs import commit_city
from building_creator.operators import city_jobs
from building_creator.operators.city import select_root
from building_creator.profiles.authoring import create_blueprint


class ArchitectureCityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def test_shared_shape_edit_and_individual_style_fork_preserve_transforms(self):
        scene=bpy.data.scenes.new('Kit city compatibility')
        bpy.context.window.scene=scene
        with runtime.MutationGuard():
            bp,plan,_=runtime.service(scene).generate(create_blueprint(parameters={
                'building.style':'SEOUL_LOWRISE','building.archetype':'RECTANGLE'}))
        synchronize(scene.bc_settings,bp);did=bp.building_id
        placements=[placement(did,(x,0,0),angle) for x,angle in ((0,.3),(30,-.5))]
        city=CityDocument().edited(lambda d:(d['designs'].update({did:{'design_id':did,'name':'Kit'}}),
            d['placements'].update({p['placement_id']:p for p in placements})))
        commit_city(scene,None,city)
        before={o['bc_city_placement_id']:[list(row) for row in o.matrix_world] for o in roots(scene)}
        # Shared edit uses the same source scene and transaction as city authoring.
        with runtime.MutationGuard():
            bp,plan,_=runtime.service(scene).generate(bp.edited(lambda d:d['parameters'].update({
                'building.archetype':'U','site.width':20,'building.floor_count':5})),plan)
        self.assertEqual(before,{o['bc_city_placement_id']:[list(row) for row in o.matrix_world] for o in roots(scene)})
        city_catalog.invalidate()
        self.assertEqual(20,city_catalog.entries(scene)[did]['shape']['width'])
        self.assertEqual([],runtime.service(scene).health(bp,plan))
        self.assertTrue(all(o.instance_collection==source_collection(did) for o in roots(scene)))
        first,second=[p['placement_id'] for p in placements]
        select_root(bpy.context,first)
        with patch.object(city_catalog,'render_thumbnail',return_value=None):
            self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.city_prepare(
                mode='FORK',design_id=did,placement_id=first))
            op=next(iter(city_jobs._active));start=time.monotonic()
            while city_jobs.running():
                op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
                if time.monotonic()-start>120:self.fail('City fork timed out')
                time.sleep(.001)
        self.assertEqual('SUCCESS',runtime.monitor.recent()[0]['state'])
        fork=load_city(scene).data['placements'][first]['design_id']
        self.assertNotEqual(fork,did)
        with runtime.MutationGuard():
            changed,changed_plan,_=runtime.service(scene).generate(load_blueprint(fork).edited(
                lambda d:d['parameters'].update({'building.style':'TOKYO_SHOWA'})),load_plan(fork))
        self.assertEqual('SEOUL_LOWRISE',load_blueprint(did).to_dict()['parameters']['building.style'])
        self.assertEqual('TOKYO_SHOWA',changed.to_dict()['parameters']['building.style'])
        self.assertEqual(before,{o['bc_city_placement_id']:[list(row) for row in o.matrix_world] for o in roots(scene)})
        self.assertEqual(did,load_city(scene).data['placements'][second]['design_id'])
        self.assertEqual([],runtime.service(scene).health(changed,changed_plan))


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():raise SystemExit(1)
