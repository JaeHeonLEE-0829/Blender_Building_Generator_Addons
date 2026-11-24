import bpy,json,unittest,sys
from pathlib import Path
from unittest.mock import patch
from array import array
from building_creator.blender import environment_runtime
from building_creator.operators import facilities
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps

class FacilityRoadsideNative(unittest.TestCase):
 def setUp(self):
  self._prev_dev_regions=environment_runtime._development_regions
  self.out=Path(sys.argv[sys.argv.index('--')+1]);bpy.ops.wm.open_mainfile(filepath=str(self.out.parent/'ui-industrial-service-reverse-307/Reverse.blend'));self.sc=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.sc;environment_runtime._development_regions=frozenset(('INDUSTRIAL',));self.env=load_environment(self.sc);self.city=load_city(self.sc);self.rid=next(iter(self.env.data['roads']));road=self.env.data['roads'][self.rid];s=self.sc.bc_environment;s.facility_action='CREATE';s.facility_kind='SIGN_SPEED';s.facility_region_id=road['region_id'];s.facility_mount_mode='ROADSIDE';s.facility_road_id=self.rid;s.facility_segment_id=road['segment_ids'][0];s.facility_surface_side='RIGHT';s.facility_surface_station=10.;s.facility_surface_inset=2.5;s.facility_surface_facing='OPPOSITE';s.facility_sign_rule='KR';s.facility_sign_travel='FORWARD';s.facility_sign_junction_id='';s.facility_sign_crossing_id='';s.facility_sign_exit_road_id='';s.facility_sign_speed=30
 def tearDown(self):facilities.cancel_all();environment_runtime._development_regions=self._prev_dev_regions
 def raw(self):return [self.sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')]
 def preview(self):
  self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'),self.sc.bc_environment.message);q=facilities._drafts[self.sc.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']['reasons']);return q
 def test_actual_ground_sign_cancel_apply_remote_meshes_and_stale_host_guards(self):
  from building_creator.blender.facility_runtime import contacts
  from building_creator.validation.reconciliation import reconcile
  raw=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);old={o.get('bc_environment_component'):(o.as_pointer(),o.data.as_pointer() if o.data else None) for o in EnvironmentAdapter(self.sc).objects(self.env.building_id)};q=self.preview();self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());bpy.ops.building_creator.facility_edit(action='CANCEL');self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));q=self.preview();desired=q['environment'].dumps();self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'),self.sc.bc_environment.message);d=load_environment(self.sc);plan=load_environment_plan(self.sc);fid=q['report']['facility_id'];self.assertEqual(desired,self.sc['bc_environment_document']);self.assertEqual(raw[2:],self.raw()[2:]);self.assertEqual('ROADSIDE',d.data['facilities'][fid]['surface_binding']['mode']);self.assertEqual(self.env.data['sites'],d.data['sites']);self.assertEqual(self.env.data['roads'],d.data['roads']);self.assertEqual(self.env.data['parcels'],d.data['parcels']);self.assertFalse(reconcile(plan,EnvironmentAdapter(self.sc).bindings(d.building_id)));contacts(self.sc,d,plan)
  for o in EnvironmentAdapter(self.sc).objects(d.building_id):
   if o.get('bc_environment_component') in old:self.assertEqual(old[o['bc_environment_component']],(o.as_pointer(),o.data.as_pointer() if o.data else None))
  self.sc.bc_environment.facility_action='MOVE';self.sc.bc_environment.facility_selection_id=fid;self.sc.bc_environment.facility_surface_station=12.;q=self.preview();host=next(o for o in self.sc.objects if o.get('bc_environment_component')==next(e.component_id for e in plan.components if e.component['semantic']=='road:'+self.rid));original=array('f',[v for p in host.data.vertices for v in p.co]);changed=array('f',original);changed[2]+=.01;host.data.vertices.foreach_set('co',changed);host.data.update();self.sc.view_layers[0].update()
  with self.assertRaisesRegex(ValueError,'직접|달라'):q['validate']()
  host.data.vertices.foreach_set('co',original);host.data.update();self.sc.view_layers[0].update();bpy.ops.building_creator.facility_edit(action='CANCEL');before=self.raw();host['bc_locked']=True;self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'));blocked=facilities._drafts[self.sc.as_pointer()]['proposal'];self.assertTrue(blocked['blocked']);self.assertIn('잠금',str(blocked['report']['reasons']));self.assertEqual(before,self.raw());del host['bc_locked'];bpy.ops.building_creator.facility_edit(action='CANCEL');(self.out/'actual-ground-sign.json').write_text(json.dumps({'passed':True,'facility_id':fid,'road_id':self.rid,'remote_native_objects_and_meshes_reused':True,'ground_read_only_unchanged':True,'actual_support_contacts':True,'native_road_edit_lock_and_raw_guards':True}),encoding='utf8')
 def test_reached_persist_cancel_and_fault_restore_raw4_all_ids_and_native_facts(self):
  from building_creator.application.services.transaction import Cancelled,TransactionFailure
  from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
  raw=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);q=self.preview();reached={'cancel_after_persist':False,'fault_after_persist':False}
  def cancelled():
   changed=self.sc.get('bc_environment_document')!=raw[0];reached['cancel_after_persist']|=changed;return changed
  with self.assertRaises((Cancelled,TransactionFailure)):
   for _ in commit_steps(self.sc,self.env,q['environment'],self.city,q['city'],input_validator=q['validate'],cancelled=cancelled):pass
  self.assertTrue(reached['cancel_after_persist']);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.facility_edit(action='CANCEL');self.preview();original=EnvironmentCityAdapter.persist
  def fail(adapter,*a,**kw):original(adapter,*a,**kw);reached['fault_after_persist']=True;raise RuntimeError('Roadside native PERSIST failure')
  with patch.object(EnvironmentCityAdapter,'persist',fail):self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
  self.assertTrue(reached['fault_after_persist']);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));(self.out/'persist-evidence.json').write_text(json.dumps(reached),encoding='utf8')
