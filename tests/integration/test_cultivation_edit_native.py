import unittest
from pathlib import Path
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.operators import cultivation
from building_creator.core.cultivation import record


class CultivationEditNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        path=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\ui-countryside-267\Countryside.blend')
        bpy.ops.wm.open_mainfile(filepath=str(path));self.scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.scene
        environment_runtime._development_regions=frozenset(('COUNTRYSIDE',));self.env=load_environment(self.scene);self.pid=next(pid for pid,p in self.env.data['parcels'].items() if record(p));self.scene.bc_environment.cultivation_selection=self.pid

    def tearDown(self):
        cultivation.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def test_existing_operator_crop_boundary_preserves_other_actual_resources_and_large_seed(self):
        from building_creator.blender.cultivation_runtime import contacts
        from building_creator.validation.reconciliation import reconcile
        sc=self.scene;s=sc.bc_environment;old=load_environment_plan(sc);raw=(sc['bc_environment_document'],sc['bc_environment_plan'],sc['bc_city_document']);before=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='LOAD'));seed=record(self.env.data['parcels'][self.pid])['seed'];self.assertEqual(str(seed),s.cultivation_seed)
        s.cultivation_crop_height=.9;self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'));self.assertFalse(cultivation._drafts[sc.as_pointer()]['blocked'])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='CANCEL'));self.assertEqual(before,inventory());self.assertEqual(raw,(sc['bc_environment_document'],sc['bc_environment_plan'],sc['bc_city_document']))
        s.cultivation_width=0;self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'));self.assertTrue(cultivation._drafts[sc.as_pointer()]['blocked']);self.assertEqual(before,inventory());bpy.ops.building_creator.cultivation_edit(action='CANCEL')
        bpy.ops.building_creator.cultivation_edit(action='LOAD');s.cultivation_crop_height=.9;s.cultivation_width+=.4;s.cultivation_seed='18446744073709551615'
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'));q=cultivation._drafts[sc.as_pointer()];self.assertFalse(q['blocked'],q['report']);desired=q['environment'];changed=set(q['report']['changed_components']);kept={o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer()) for o in EnvironmentAdapter(sc).objects(self.env.building_id) if o['bc_environment_component'] not in changed}
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'),s.message);self.assertEqual(desired.dumps(),sc['bc_environment_document']);self.assertEqual(raw[2],sc['bc_city_document'])
        self.assertEqual(kept,{o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer()) for o in EnvironmentAdapter(sc).objects(self.env.building_id) if o['bc_environment_component'] in kept});self.assertEqual(set(old.by_id),set(load_environment_plan(sc).by_id));self.assertEqual(self.env.data['parcels'][self.pid]['point_ids'],desired.data['parcels'][self.pid]['point_ids'])
        self.assertEqual(18446744073709551615,record(desired.data['parcels'][self.pid])['seed']);contacts(sc,desired,load_environment_plan(sc));self.assertEqual([],reconcile(load_environment_plan(sc),EnvironmentAdapter(sc).bindings(self.env.building_id)))

    def test_actual_mutation_cancel_persist_failure_and_direct_crop_edits_preserved(self):
        from building_creator.application.services.transaction import TransactionFailure
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        sc=self.scene;s=sc.bc_environment;keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');raw=tuple(sc.get(k) for k in keys);before=inventory();signature=EnvironmentAdapter(sc).snapshot_signature(self.env.building_id)
        bpy.ops.building_creator.cultivation_edit(action='LOAD');s.cultivation_crop_height=.8;self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'));q=cultivation._drafts[sc.as_pointer()];self.assertFalse(q['blocked'],q['report'])
        obj=next(o for o in sc.objects if o.get('bc_cultivation_surface')==self.pid);old_mesh=obj.data.as_pointer()
        with self.assertRaises(TransactionFailure) as caught:
            for _ in commit_steps(sc,self.env,q['environment'],load_city(sc),q['city'],input_validator=q['validate'],prepared_environment=q['prepared'],cancelled=lambda:obj.data.as_pointer()!=old_mesh):pass
        self.assertTrue(caught.exception.receipt['rollback']['succeeded']);self.assertEqual(raw,tuple(sc.get(k) for k in keys));self.assertEqual(before,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.cultivation_edit(action='CANCEL')
        bpy.ops.building_creator.cultivation_edit(action='LOAD');s.cultivation_crop_height=.82;self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'));original=EnvironmentCityAdapter.persist
        def fail(self,*args,**kw):original(self,*args,**kw);raise RuntimeError('Cultivation existing combined transaction PERSIST fault')
        EnvironmentCityAdapter.persist=fail
        try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'))
        finally:EnvironmentCityAdapter.persist=original
        self.assertEqual(raw,tuple(sc.get(k) for k in keys));self.assertEqual(before,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(self.env.building_id))
        bpy.ops.building_creator.cultivation_edit(action='LOAD');z=obj.data.vertices[0].co.z;obj.data.vertices[0].co.z+=.0000001;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'));self.assertNotEqual(z,obj.data.vertices[0].co.z);self.assertEqual(raw,tuple(sc.get(k) for k in keys));obj.data.vertices[0].co.z=z
