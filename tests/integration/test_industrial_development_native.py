import unittest
from test_district_development_native import DistrictDevelopmentNative
from building_creator.blender.adapters.environment import EnvironmentAdapter
from building_creator.blender.village_runtime import inventory


class IndustrialDevelopmentNative(unittest.TestCase):
    setUp=DistrictDevelopmentNative.setUp
    tearDown=DistrictDevelopmentNative.tearDown

    def test_actual_factory_fence_gate_paving_power_and_full_persist_rollback(self):
        sc,env,plan=DistrictDevelopmentNative.create(self,'INDUSTRIAL',size=192)
        from building_creator.blender.fence_runtime import contacts as fences
        from building_creator.blender.yard_runtime import contacts as yards
        from building_creator.blender.utility_contacts import contacts as wires
        for fence in env.data['fences'].values():fences(sc,env,plan,fence)
        yards(sc,env,plan);wires(sc,env,plan)
        curves=[o for o in sc.objects if o.type=='CURVE' and o.get('bc_environment_id')==env.building_id];self.assertEqual(12,len(curves))
        from building_creator.application.services.environment import EnvironmentService
        from building_creator.application.services.diagnostics import Diagnostics
        from building_creator.application.services.transaction import TransactionFailure
        from building_creator.generators.environment import EnvironmentGenerator
        before=inventory();keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');raw=tuple(sc.get(k) for k in keys);signature=EnvironmentAdapter(sc).snapshot_signature(env.building_id)
        service=EnvironmentService(EnvironmentAdapter(sc),Diagnostics(),EnvironmentGenerator(_development_regions=('INDUSTRIAL',)));persist=service.adapter.persist
        def fail(*args,**kw):persist(*args,**kw);raise RuntimeError('Industrial native full resources PERSIST fault')
        service.adapter.persist=fail;desired=env.edited(lambda d:d.update(expression='REALISTIC'))
        with self.assertRaises(TransactionFailure) as caught:
            for _ in service.execute_steps(env,desired,plan):pass
        self.assertTrue(caught.exception.receipt['rollback']['succeeded']);self.assertEqual(raw,tuple(sc.get(k) for k in keys));self.assertEqual(before,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(env.building_id));wires(sc,env,plan)
