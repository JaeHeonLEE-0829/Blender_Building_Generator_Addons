"""Existing water editor in the actual cultivated countryside; API evidence."""
import unittest
from pathlib import Path
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import raw
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.core.values import digest
from building_creator.operators import water_network


class CountrysideDrainageNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        path=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\ui-cultivation-selection-288\Cultivation.blend')
        bpy.ops.wm.open_mainfile(filepath=str(path));self.scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.scene
        environment_runtime._development_regions=frozenset(('COUNTRYSIDE',));self.env=load_environment(self.scene);self.city=load_city(self.scene);self.edge_id=next(iter(sorted(self.env.data['water_edges'])))
        s=self.scene.bc_environment;s.region=self.env.data['water_edges'][self.edge_id]['region_id'];s.water_mode='EDGE';s.water_edge=self.edge_id;s.water_edge_action='EDIT'

    def tearDown(self):water_network.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def preview(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'),self.scene.bc_environment.message)
        q=water_network._drafts[self.scene.as_pointer()]['proposal'];return q

    def dimensions(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='LOAD'))
        s=self.scene.bc_environment;s.water_width=1.05;s.water_depth=.55;s.water_bank_width=.7;s.water_flow_speed=.45
        q=self.preview();self.assertFalse(q['blocked'],q['report']);return q

    def test_existing_drain_dimensions_and_outlet_keep_crops_farmstead_and_native_resources(self):
        from building_creator.blender.cultivation_runtime import contacts as crop_contacts
        from building_creator.blender.water_runtime import contacts as water_contacts
        from building_creator.validation.reconciliation import reconcile
        sc=self.scene;before=raw(sc);ids=inventory();crops={o['bc_cultivation_surface']:(o.as_pointer(),o.data.as_pointer(),digest(facts(o))) for o in sc.objects if o.get('bc_cultivation_surface')}
        q=self.dimensions();bpy.ops.building_creator.water_network_edit(action='CANCEL');self.assertEqual(before,raw(sc));self.assertEqual(ids,inventory())
        q=self.dimensions();desired=q['environment'];self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='APPLY'),sc.bc_environment.message);self.assertEqual(desired.dumps(),sc['bc_environment_document'])
        current=load_environment(sc);self.assertEqual(self.env.data['parcels'],current.data['parcels']);self.assertEqual(self.env.data['sites'],current.data['sites']);self.assertEqual(self.env.data['vegetation'],current.data['vegetation']);self.assertEqual(self.city.dumps(),load_city(sc).dumps())
        self.assertEqual(crops,{o['bc_cultivation_surface']:(o.as_pointer(),o.data.as_pointer(),digest(facts(o))) for o in sc.objects if o.get('bc_cultivation_surface')})
        s=sc.bc_environment;s.water_mode='NODE';s.water_node_action='EDIT';s.water_node=current.data['water_edges'][self.edge_id]['target_id'];bpy.ops.building_creator.water_network_edit(action='LOAD');s.water_position.z-=.1
        q=self.preview();self.assertFalse(q['blocked'],q['report']);self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='APPLY'),s.message)
        env=load_environment(sc);plan=load_environment_plan(sc);crop_contacts(sc,env,plan);water_contacts(sc,env,plan);self.assertFalse(reconcile(plan,EnvironmentAdapter(sc).bindings(env.building_id)))
        self.assertEqual(self.env.data['parcels'],env.data['parcels']);self.assertEqual(self.env.data['sites'],env.data['sites']);self.assertEqual(self.env.data['vegetation'],env.data['vegetation']);self.assertEqual(self.city.dumps(),load_city(sc).dumps())

    def test_changed_drain_cancel_failure_and_cultivation_collision_restore_exact(self):
        from building_creator.application.services.transaction import TransactionFailure,Cancelled
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        sc=self.scene;before=raw(sc);ids=inventory();signature=EnvironmentAdapter(sc).snapshot_signature(self.env.building_id);q=self.dimensions()
        with self.assertRaises((TransactionFailure,Cancelled)):
            for _ in commit_steps(sc,self.env,q['environment'],self.city,q['city'],prepared_environment=q['prepared'],input_validator=q['validate'],cancelled=lambda:raw(sc)!=before):pass
        self.assertEqual(before,raw(sc));self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.water_network_edit(action='CANCEL')
        q=self.dimensions();original=EnvironmentCityAdapter.persist
        def fail(adapter,*args,**kwargs):original(adapter,*args,**kwargs);raise RuntimeError('Countryside drain final PERSIST injected failure')
        EnvironmentCityAdapter.persist=fail
        try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.water_network_edit(action='APPLY'))
        finally:EnvironmentCityAdapter.persist=original
        self.assertEqual(before,raw(sc));self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(self.env.building_id))
        # Move the authored channel into a cultivated parcel, without moving it.
        s=sc.bc_environment;s.water_mode='EDGE';s.water_edge_action='ADD_POINT';s.water_index=1;s.water_position=(-26.,-24.,-.275)
        q=self.preview();self.assertTrue(q['blocked']);self.assertIn('경작',str(q['report']['reasons']));self.assertIn('parcel_',str(q['report']['reasons']));self.assertEqual(before,raw(sc));self.assertEqual(ids,inventory())


if __name__=='__main__':unittest.main()
