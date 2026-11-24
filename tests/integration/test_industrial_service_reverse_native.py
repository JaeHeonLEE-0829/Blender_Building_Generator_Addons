import unittest,json
import bpy
import test_industrial_service_native as fixture
from building_creator.operators import yards
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.village_runtime import inventory

class IndustrialServiceReverseNative(unittest.TestCase):
 def setUp(self):
  fixture.IndustrialServiceNative.setUp(self);s=self.sc.bc_environment;s.service_loading_motion='REVERSE';s.service_loading_side='RIGHT';s.service_entry_radius=8.2
 tearDown=fixture.IndustrialServiceNative.tearDown
 raw=fixture.IndustrialServiceNative.raw
 preview=fixture.IndustrialServiceNative.preview
 def test_reverse_actual_support_motion_stale_cancel_clear_and_authorities(self):
  from building_creator.blender.industrial_service_runtime import safety
  from building_creator.validation.reconciliation import reconcile
  from building_creator.core.contracts.generation import PlannedComponent
  raw=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);self.preview();self.sc.bc_environment.service_loading_motion='FORWARD';self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='APPLY'));self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.sc.bc_environment.service_loading_motion='REVERSE'
  self.preview();bpy.ops.building_creator.yard_edit(action='CANCEL');self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));q=self.preview();desired=q['environment'].dumps();self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='APPLY'),self.sc.bc_environment.message);d=load_environment(self.sc);plan=load_environment_plan(self.sc);self.assertEqual(desired,self.sc['bc_environment_document']);self.assertEqual(raw[2:],self.raw()[2:]);self.assertEqual(self.env.data['sites'],d.data['sites']);self.assertEqual(self.env.data['roads'],d.data['roads']);self.assertFalse(reconcile(plan,EnvironmentAdapter(self.sc).bindings(d.building_id)))
  result=safety(self.sc,d,plan);self.assertEqual(1,len(result));metrics={k:v for k,v in result[0].items() if k not in ('floor','route')};self.assertFalse(metrics['continuous_BOX_and_G1_route']);self.assertTrue(metrics['continuous_BODY_pose_with_explicit_gear_stops']);self.assertEqual(1,len(metrics['gear_stops']));self.assertEqual('REVERSE',metrics['gear_stops'][0]['after']);(self.out/'actual-reverse.json').write_text(json.dumps(metrics,indent=2),encoding='utf8')
  self.sc.bc_environment.yard_action='CLEAR_LINK';self.preview();self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='APPLY'),self.sc.bc_environment.message);old=json.loads(raw[1]);self.assertEqual({cid:PlannedComponent(cid,p).hash for cid,p in old['components']},{e.component_id:e.hash for e in load_environment_plan(self.sc).components})
 def test_reverse_reached_persist_cancel_fault_raw4_all_ids_and_facts(self):
  fixture.IndustrialServiceNative.test_reached_persist_cancel_and_injected_failure_restore_raw4_all_ids_facts(self)
