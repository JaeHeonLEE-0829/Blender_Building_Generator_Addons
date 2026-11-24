"""Versioned row direction over the existing crop transaction; API proof."""
import math,unittest
from pathlib import Path
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import raw
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.core.cultivation import record,follows,ROW_VERSION
from building_creator.core.values import digest
from building_creator.operators import cultivation


class CultivationRowsNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        bpy.ops.wm.open_mainfile(filepath=str(Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\ui-drainage-display-289\Drainage.blend')))
        self.scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.scene;environment_runtime._development_regions=frozenset(('COUNTRYSIDE',))
        self.env=load_environment(self.scene);self.city=load_city(self.scene);self.pid=next(pid for pid,p in self.env.data['parcels'].items() if follows(p));s=self.scene.bc_environment;s.cultivation_selection=self.pid;s.cultivation_operation='EDIT'
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='LOAD'));s.cultivation_row_yaw=math.radians(37)

    def tearDown(self):cultivation.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def preview(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'),self.scene.bc_environment.message);q=cultivation._drafts[self.scene.as_pointer()];self.assertFalse(q['blocked'],q['report']);return q

    def test_native_row_rotation_changes_only_target_crop_with_exact_contacts_and_refs(self):
        from building_creator.blender.cultivation_runtime import contacts
        from building_creator.validation.reconciliation import reconcile
        sc=self.scene;before=raw(sc);ids=inventory();old=load_environment_plan(sc);target=next(e.component_id for e in old.components if e.component['semantic']=='cultivation:'+self.pid)
        kept={o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer(),digest(facts(o))) for o in EnvironmentAdapter(sc).objects(self.env.building_id) if o.get('bc_environment_component')!=target}
        q=self.preview();self.assertEqual([target],q['report']['changed_components']);bpy.ops.building_creator.cultivation_edit(action='CANCEL');self.assertEqual(before,raw(sc));self.assertEqual(ids,inventory())
        q=self.preview();desired=q['environment'];self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'),sc.bc_environment.message);current=load_environment(sc);self.assertEqual(desired.dumps(),current.dumps());self.assertEqual(ROW_VERSION,record(current.data['parcels'][self.pid])['version'])
        self.assertEqual(self.env.data['parcels'][self.pid]['polygon'],current.data['parcels'][self.pid]['polygon']);self.assertEqual(self.env.data['parcels'][self.pid]['point_ids'],current.data['parcels'][self.pid]['point_ids'])
        for key in self.env.data:
            if key not in ('revision','parcels'):self.assertEqual(self.env.data[key],current.data[key],key)
        self.assertEqual(self.city.dumps(),load_city(sc).dumps());self.assertEqual(kept,{o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer(),digest(facts(o))) for o in EnvironmentAdapter(sc).objects(self.env.building_id) if o.get('bc_environment_component')!=target})
        plan=load_environment_plan(sc);contacts(sc,current,plan);self.assertFalse(reconcile(plan,EnvironmentAdapter(sc).bindings(current.building_id)))

    def test_actual_rotated_mesh_persist_cancel_and_failure_restore_raw_plans_and_resources(self):
        from building_creator.application.services.transaction import Cancelled,TransactionFailure
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        sc=self.scene;before=raw(sc);ids=inventory();signature=EnvironmentAdapter(sc).snapshot_signature(self.env.building_id);q=self.preview()
        with self.assertRaises((Cancelled,TransactionFailure)):
            for _ in commit_steps(sc,self.env,q['environment'],self.city,q['city'],prepared_environment=q['prepared'],input_validator=q['validate'],cancelled=lambda:raw(sc)!=before):pass
        self.assertEqual(before,raw(sc));self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.cultivation_edit(action='CANCEL')
        q=self.preview();original=EnvironmentCityAdapter.persist
        def fail(adapter,*args,**kwargs):original(adapter,*args,**kwargs);raise RuntimeError('Row direction PERSIST injected failure')
        EnvironmentCityAdapter.persist=fail
        try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'))
        finally:EnvironmentCityAdapter.persist=original
        self.assertEqual(before,raw(sc));self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(self.env.building_id))


if __name__=='__main__':unittest.main()
