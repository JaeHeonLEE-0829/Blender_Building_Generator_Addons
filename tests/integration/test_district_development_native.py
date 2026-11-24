import unittest
import bpy
from building_creator.blender import environment_runtime
from building_creator.operators import environment
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile


class DistrictDevelopmentNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions

    def tearDown(self):
        environment.cancel_all();environment_runtime._development_regions=getattr(self,'_prev_dev_regions',environment_runtime._development_regions)

    def create(self,kind,*,size=128):
        sc=bpy.data.scenes.new('Inactive '+kind+' native');bpy.context.window.scene=sc;environment_runtime._development_regions=frozenset((kind,));s=sc.bc_environment;s.development_kind=kind;s.size=size
        before=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'));preview=environment._previews[sc.as_pointer()];raw=preview['document'].dumps();city=preview['city'].dumps();self.assertEqual(before,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='APPLY'));self.assertEqual(raw,sc['bc_environment_document']);self.assertEqual(city,sc['bc_city_document'])
        env=load_environment(sc);plan=load_environment_plan(sc);self.assertEqual([],reconcile(plan,EnvironmentAdapter(sc).bindings(env.building_id)));return sc,env,plan

    def test_commercial_real_junction_sidewalk_asset_plaza_and_shop_sources(self):
        sc,env,plan=self.create('COMMERCIAL')
        from building_creator.blender.road_crossing_runtime import contacts as crossings
        from building_creator.blender.facility_runtime import contacts as facilities
        from building_creator.blender.yard_runtime import contacts as yards
        crossings(sc,env,plan);facilities(sc,env,plan);yards(sc,env,plan)
        from building_creator.blender.adapters.execution import load_blueprint,load_plan
        from building_creator.blender.adapters.city import source_scene,root_for
        city=load_city(sc);self.assertEqual(3,len(city.data['placements']))
        for pid,p in city.data['placements'].items():
            bp=load_blueprint(p['design_id']);body=load_plan(p['design_id']);self.assertTrue(bp and body and source_scene(p['design_id']) and root_for(sc,pid));self.assertEqual(body.input_hash,bp.hash)
        self.assertEqual(10,len(env.data['facilities']));self.assertEqual(4,sum(f['asset_kind']=='SIGN_SPEED' for f in env.data['facilities'].values()));self.assertTrue(any(o.type=='LIGHT' and o.get('bc_environment_id')==env.building_id for o in sc.objects))

    def test_green_real_path_scatter_rest_and_cancel_native_resources(self):
        sc,env,plan=self.create('GREEN')
        from building_creator.application.services.environment import EnvironmentService
        from building_creator.application.services.diagnostics import Diagnostics
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.application.services.transaction import TransactionFailure
        old=inventory();raw=(sc['bc_environment_document'],sc['bc_environment_plan']);signature=EnvironmentAdapter(sc).snapshot_signature(env.building_id);desired=env.edited(lambda d:d.update(expression='REALISTIC'));service=EnvironmentService(EnvironmentAdapter(sc),Diagnostics(),EnvironmentGenerator(_development_regions=('GREEN',)))
        with self.assertRaises(TransactionFailure) as caught:
            for _ in service.execute_steps(env,desired,plan,cancelled=lambda:bool(service.adapter.touched)):pass
        self.assertTrue(caught.exception.receipt['rollback']['succeeded']);self.assertEqual(old,inventory());self.assertEqual(raw,(sc['bc_environment_document'],sc['bc_environment_plan']));self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(env.building_id))
