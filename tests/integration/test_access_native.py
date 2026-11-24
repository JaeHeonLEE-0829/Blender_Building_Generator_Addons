from threading import Event
from unittest.mock import patch
import bpy
from test_yards_native import YardsNative
from test_ground_modes import inventory
from test_parcel_movement_native import snapshots
from building_creator.blender.parcel_movement import proposal
from building_creator.blender.yard_runtime import proposal as yard
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.core.access import metadata

class AccessNative(YardsNative):
 def setup_access(self):
    p,s,k,b=self.setup_yard();self.publish(yard(self.scene));settings=self.scene.bc_environment;settings.move_mode='ACCESS';settings.move_parcel_id=p;settings.reconnect_site_id=s;settings.access_action='ADD';settings.access_index=2;settings.access_position=(-9,8.5,0);return p,s,k,b
 def controls(self):
    settings=self.scene.bc_environment
    for index,y in [(2,8.5),(3,9.25),(4,10.)]:
      settings.access_action='ADD';settings.access_index=index;settings.access_position=(-9,y,0);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health()
 def actual_anchors(self,sid):
    e=load_environment(self.scene);site=e.data['sites'][sid];entry=next(x for x in load_environment_plan(self.scene).components if x.component['semantic']=='site:'+sid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);offset=len(site['polygon'])*4;n=len(site['access'])*2
    return tuple(tuple(obj.data.vertices[i].co) for i in [*range(offset,offset+4),*range(offset+n-4,offset+n)])
 def test_access_actual_route_keeps_gate_building_yard_and_native_join_vertices(self):
    p,s,k,b=self.setup_access();e=load_environment(self.scene);city=load_city(self.scene).dumps();anchors=self.actual_anchors(s);fixed={o.as_pointer():facts(o) for o in EnvironmentAdapter(self.scene).objects(e.building_id) if any((o.get('bc_parcel_boundary'),o.get('bc_region_boundary'))) or (o.get('bc_environment_component') and next(x.component['semantic'] for x in load_environment_plan(self.scene).components if x.component_id==o['bc_environment_component']).startswith(('fence:','yard:','road:')))}
    self.controls();self.assertEqual(anchors,self.actual_anchors(s));settings=self.scene.bc_environment;settings.access_action='MOVE';settings.access_index=4;settings.access_position=(-8.9,9.25,.03);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);ids=metadata(load_environment(self.scene).data['sites'][s])['point_ids'];self.publish(q);self.health();self.assertEqual(ids,metadata(load_environment(self.scene).data['sites'][s])['point_ids']);self.assertEqual(anchors,self.actual_anchors(s));self.assertEqual(city,load_city(self.scene).dumps())
    self.assertTrue(all(facts(o)==fixed[o.as_pointer()] for o in self.scene.objects if o.as_pointer() in fixed));settings.access_action='DELETE';q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();self.assertIn(ids[3],metadata(load_environment(self.scene).data['sites'][s])['retired_points'])
 def test_access_preview_cancel_faults_and_actual_write_cancel_restore_exact_resources(self):
    self.setup_access();before=self.state();native=snapshots(self.scene);resources=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'));bpy.ops.building_creator.parcel_movement(action='CANCEL');self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory());q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons'])
    for phase in ('BEFORE','PRECOMMIT'):
      def fault(at):
        if at==phase:raise RuntimeError('Access fault '+phase)
      with self.assertRaises(Exception):self.publish(q,fault=fault)
      self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory())
    apply=EnvironmentAdapter.apply;stop=Event()
    def changed(adapter,change,context):
      result=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('site:'):stop.set()
      return result
    with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
    self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory())
    persist=EnvironmentAdapter.persist
    def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Access persisted fault')
    with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory());self.health()
 def test_access_lock_late_property_silent_native_corruption_and_unsafe_anchor_block(self):
    p,s,k,b=self.setup_access();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);obj=next(o for o in self.scene.objects if o.get('bc_environment_component') in q['report']['changed_components']);obj['late_path_attachment']={'keep':[1]}
    with self.assertRaises(ValueError):q['validate']()
    del obj['late_path_attachment'];obj['bc_locked']=True;blocked=proposal(self.scene);self.assertTrue(blocked['blocked']);del obj['bc_locked'];q=proposal(self.scene);before=self.state();native=snapshots(self.scene);resources=inventory();apply=EnvironmentAdapter.apply
    def corrupt(adapter,change,context):
      result=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('site:'):
        target=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);target.data.vertices[0].co.z+=.02
      return result
    with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory());settings=self.scene.bc_environment;settings.access_action='MOVE';settings.access_index=1;settings.access_position=(-9,4,0);blocked=proposal(self.scene);self.assertTrue(blocked['blocked']);self.assertEqual(before,self.state())
