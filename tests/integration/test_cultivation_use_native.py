import unittest
from pathlib import Path
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.core.cultivation import record
from building_creator.core.cultivation_use import history
from building_creator.core.values import digest
from building_creator.operators import cultivation


class CultivationUseNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        path=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\ui-cultivation-surface-283\Cultivation.blend');bpy.ops.wm.open_mainfile(filepath=str(path));self.scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.scene
        environment_runtime._development_regions=frozenset(('COUNTRYSIDE',));self.env=load_environment(self.scene);self.pid=next(pid for pid,p in self.env.data['parcels'].items() if record(p));self.scene.bc_environment.cultivation_selection=self.pid

    def tearDown(self):cultivation.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def preview(self,mode,key=''):
        s=self.scene.bc_environment;s.cultivation_operation=mode;s.cultivation_history=key
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='LOAD'),s.message);self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'),s.message)
        return cultivation._drafts[self.scene.as_pointer()]

    def test_existing_operator_general_restore_and_explicit_new_field_preserve_other_native_resources(self):
        from building_creator.blender.cultivation_runtime import contacts
        from building_creator.validation.reconciliation import reconcile
        sc=self.scene;s=sc.bc_environment;keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');raw=[sc.get(k) for k in keys];ids=inventory();old=load_environment_plan(sc);original=record(self.env.data['parcels'][self.pid]);q=self.preview('TO_GENERAL');self.assertFalse(q['blocked'],q['report']);removed=q['report']['removed_components'];self.assertEqual(1,len(removed));crop_id=removed[0]
        bpy.ops.building_creator.cultivation_edit(action='CANCEL');self.assertEqual(raw,[sc.get(k) for k in keys]);self.assertEqual(ids,inventory())
        q=self.preview('TO_GENERAL');kept={o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer()) for o in EnvironmentAdapter(sc).objects(self.env.building_id) if o['bc_environment_component']!=crop_id};desired=q['environment']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'),s.message);self.assertEqual(desired.dumps(),sc['bc_environment_document']);self.assertFalse(any(o.get('bc_cultivation_surface')==self.pid for o in sc.objects));self.assertEqual(original,history(desired.data['parcels'][self.pid])['records'][digest(original)])
        self.assertEqual(kept,{o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer()) for o in EnvironmentAdapter(sc).objects(self.env.building_id)});self.assertEqual(raw[2:], [sc.get(k) for k in keys[2:]])
        q=self.preview('RESTORE',digest(original));self.assertFalse(q['blocked'],q['report']);self.assertEqual([crop_id],q['report']['created_components']);self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'),s.message)
        now=load_environment_plan(sc);self.assertEqual(set(old.by_id),set(now.by_id));self.assertTrue(all(e.hash==now.by_id[e.component_id].hash for e in old.components));contacts(sc,load_environment(sc),now)
        q=self.preview('TO_GENERAL');self.assertFalse(q['blocked']);bpy.ops.building_creator.cultivation_edit(action='APPLY')
        q=self.preview('CREATE');self.assertFalse(q['blocked'],q['report']);self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'),s.message);new=load_environment(sc);self.assertEqual('1.1.0',record(new.data['parcels'][self.pid])['version']);contacts(sc,new,load_environment_plan(sc));self.assertFalse(reconcile(load_environment_plan(sc),EnvironmentAdapter(sc).bindings(new.building_id)))

    def test_persisted_delete_cancel_and_failure_restore_all_ids_then_user_metadata_blocks(self):
        from building_creator.application.services.transaction import Cancelled,TransactionFailure
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        sc=self.scene;keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');raw=[sc.get(k) for k in keys];ids=inventory();signature=EnvironmentAdapter(sc).snapshot_signature(self.env.building_id);q=self.preview('TO_GENERAL');self.assertFalse(q['blocked'],q['report'])
        with self.assertRaises((Cancelled,TransactionFailure)):
            for _ in commit_steps(sc,self.env,q['environment'],load_city(sc),q['city'],input_validator=q['validate'],prepared_environment=q['prepared'],cancelled=lambda:sc.get('bc_environment_document')!=raw[0]):pass
        self.assertEqual(raw,[sc.get(k) for k in keys]);self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.cultivation_edit(action='CANCEL')
        q=self.preview('TO_GENERAL');original=EnvironmentCityAdapter.persist
        def fail(adapter,*args,**kw):original(adapter,*args,**kw);raise RuntimeError('Explicit cultivation-use PERSIST failure after crop removal staging')
        EnvironmentCityAdapter.persist=fail
        try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'))
        finally:EnvironmentCityAdapter.persist=original
        self.assertEqual(raw,[sc.get(k) for k in keys]);self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(self.env.building_id))
        obj=next(o for o in sc.objects if o.get('bc_cultivation_surface')==self.pid);obj['user_note']={'future':'keep'};q=self.preview('TO_GENERAL');self.assertTrue(q['blocked']);self.assertEqual('keep',obj['user_note']['future']);self.assertEqual(raw,[sc.get(k) for k in keys]);bpy.ops.building_creator.cultivation_edit(action='CANCEL');del obj['user_note']
        mat=obj.data.materials[0];mat['user_note']={'future':'material keep'};q=self.preview('TO_GENERAL');self.assertTrue(q['blocked']);self.assertEqual('material keep',mat['user_note']['future']);self.assertEqual(raw,[sc.get(k) for k in keys])

    def test_last_crop_retirement_releases_only_exact_unused_farm_materials(self):
        from building_creator.application.commands.cultivation import set_use
        from building_creator.blender.coast_materials import release_retired
        from building_creator.blender.environment_materials import cultivation_retirement_candidates
        from building_creator.blender.adapters.environment import facts
        sc=self.scene;e=self.env;city=load_city(sc);crop_objects=[o for o in sc.objects if o.get('bc_cultivation_surface')];materials={m for o in crop_objects for m in o.data.materials};pointers={m.as_pointer() for m in materials};before=inventory();other={m.as_pointer() for m in bpy.data.materials}-pointers
        desired=e
        for pid,p in e.data['parcels'].items():
            if record(p):desired=set_use(desired,pid,'TO_GENERAL')
        for _ in commit_steps(sc,e,desired,city,city):pass
        self.assertFalse(any(o.get('bc_cultivation_surface') for o in sc.objects));self.assertFalse(pointers&{m.as_pointer() for m in bpy.data.materials});self.assertEqual(other,{m.as_pointer() for m in bpy.data.materials});self.assertEqual(4,len(before['objects'])-len(inventory()['objects']))

    def test_general_result_uses_actual_city_manual_site_path_and_occupied_restore_blocks(self):
        from building_creator.blender.adapters.city import root_for
        sc=self.scene;s=sc.bc_environment;e=load_environment(sc)
        self.pid=next(pid for pid,p in e.data['parcels'].items() if record(p) and p['polygon'][0][0]<0 and p['polygon'][0][1]>0);s.cultivation_selection=self.pid
        original=record(e.data['parcels'][self.pid]);q=self.preview('TO_GENERAL');self.assertFalse(q['blocked'],q['report']);self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'),s.message)
        e=load_environment(sc);city=load_city(sc);p=e.data['parcels'][self.pid];center=[sum(q[i] for q in p['polygon'])/len(p['polygon']) for i in (0,1)];s.use_parcel=True;s.parcel_selection_id=self.pid;old_placements=set(city.data['placements']);did=next(iter(city.data['designs']))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=did,position=(*center,0.)),sc.bc_city.message)
        current=load_city(sc);added=set(current.data['placements'])-old_placements;self.assertEqual(1,len(added));placed=current.data['placements'][next(iter(added))];env=load_environment(sc);self.assertEqual(self.pid,env.data['sites'][placed['site_id']]['parcel_id']);self.assertIsNotNone(root_for(sc,placed['placement_id']));self.assertEqual(2,len(current.data['placements']))
        keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');raw=[sc.get(k) for k in keys];ids=inventory();q=self.preview('RESTORE',digest(original));self.assertTrue(q['blocked']);self.assertTrue(any(placed['site_id'] in reason and self.pid in reason for reason in q['report']['reasons']));self.assertEqual(raw,[sc.get(k) for k in keys]);self.assertEqual(ids,inventory())

    def test_saved_dynamic_selection_uses_persistent_ids_not_old_enum_ordinals(self):
        from building_creator.blender.property_groups.cultivation import choices,histories
        path=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\ui-cultivation-use-resume-287\Selector-mismatch.blend')
        bpy.ops.wm.open_mainfile(filepath=str(path));sc=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=sc;s=sc.bc_environment
        keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');raw=[sc.get(k) for k in keys];ids=inventory();pid=s.cultivation_id;key=s.cultivation_history
        self.assertTrue(key.startswith('f2330f065341'))
        self.assertEqual(pid,s.cultivation_selection);self.assertEqual(key,s.cultivation_history_selection)
        # Reading without a UI context must still project this scene's stable IDs.
        self.assertIn(pid,[v[0] for v in choices(s,None)]);self.assertIn(key,[v[0] for v in histories(s,None)])
        s.cultivation_selection=pid;self.assertEqual(key,s.cultivation_history)
        other=next(k for k in history(load_environment(sc).data['parcels'][pid])['records'] if k!=key)
        s.cultivation_history_selection=other;self.assertEqual(other,s.cultivation_history)
        s.cultivation_history=key;self.assertEqual(key,s.cultivation_history_selection)
        s.cultivation_selection=next(p for p in load_environment(sc).data['parcels'] if p!=pid)
        self.assertEqual('',s.cultivation_history);self.assertEqual('NONE',s.cultivation_history_selection)
        s.cultivation_id=pid;self.assertEqual(pid,s.cultivation_selection)
        s.cultivation_history='missing-history';self.assertEqual('NONE',s.cultivation_history_selection);self.assertEqual('missing-history',s.cultivation_history)
        self.assertEqual(raw,[sc.get(k) for k in keys]);self.assertEqual(ids,inventory())


if __name__=='__main__':unittest.main()
