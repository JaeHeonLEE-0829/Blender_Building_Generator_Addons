import bpy,unittest,math
from threading import Event
from unittest.mock import patch
from test_parcel_movement_native import ParcelMovementNativeTests,snapshots
from test_ground_modes import inventory
from building_creator.blender.parcel_movement import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.core.roads import identities

class ReconnectNative(ParcelMovementNativeTests):
 def fixture(self):
    p,s,pid=super().fixture();self.configure(p,s);return p,s,pid
 def configure(self,p,s):
    e=load_environment(self.scene);rid=next(iter(e.data['roads']));road=e.data['roads'][rid];a,b=road['points'][:2];u=[(b[i]-a[i])/math.dist(a[:2],b[:2]) for i in (0,1)];start=e.data['sites'][s]['access'][0];settings=self.scene.bc_environment
    settings.move_mode='RECONNECT';settings.move_parcel_id=p;settings.reconnect_site_id=s;settings.reconnect_road_id=rid;settings.reconnect_segment_id=identities(road,rid)[1][0];settings.reconnect_gate_id=next(f['gate']['gate_id'] for f in e.data['fences'].values() if f.get('gate'));settings.reconnect_along=sum((start[i]-a[i])*u[i] for i in (0,1))+.4
 def test_reconnect_native_exact_fixed_poses_fences_and_repeat(self):
    p,s,pid=self.fixture();e=load_environment(self.scene);c=load_city(self.scene);old=load_environment_plan(self.scene);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);native={x.component_id:next((o.as_pointer(),facts(o)) for o in self.scene.objects if o.get('bc_environment_component')==x.component_id) for x in old.components if x.component['semantic'].startswith(('fence:','road:','parcel:'))};self.publish(q);self.health()
    self.assertEqual(c.dumps(),load_city(self.scene).dumps());d=load_environment(self.scene);self.assertEqual(e.data['sites'][s]['access'],d.data['sites'][s]['access'][1:]);self.assertEqual(e.data['roads'],d.data['roads'])
    for cid,before in native.items():self.assertEqual(before,next((o.as_pointer(),facts(o)) for o in self.scene.objects if o.get('bc_environment_component')==cid))
    self.assertTrue(proposal(self.scene)['blocked']);self.scene.bc_environment.reconnect_along+=.2;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health()
    self.scene.bc_environment.move_mode='HOUSE';self.scene.bc_environment.move_delta=(.17,0);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health()
 def test_reconnect_cancel_failures_and_stale_inputs_exact(self):
    self.fixture();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);before=self.state();ids=inventory();native=snapshots(self.scene)
    self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
    for phase in ('BEFORE','PRECOMMIT'):
      def fault(at):
       if at==phase:raise RuntimeError('Reconnect fault '+phase)
      with self.assertRaises(Exception):self.publish(q,fault=fault)
      self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,snapshots(self.scene))
    from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
    apply=EnvironmentCityAdapter.apply;stop=Event();changes=[]
    def changed(adapter,change,context):
      result=apply(adapter,change,context);changes.append(change.component_id);stop.set();return result
    with patch.object(EnvironmentCityAdapter,'apply',changed),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
    self.assertTrue(changes);self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,snapshots(self.scene))
    persist=EnvironmentAdapter.persist
    def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Reconnect persist fault')
    with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,snapshots(self.scene));self.health()
    self.scene.bc_environment.reconnect_along+=.1
    with self.assertRaises(ValueError):q['validate']()
 def test_reconnect_native_user_edits_and_silent_partial(self):
    self.test_movement_locks_tiny_edit_late_unknown_and_silent_partial()
