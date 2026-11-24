import bpy,json
from threading import Event
from unittest.mock import patch
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_parcel_movement_native import snapshots
from parcel_group_fixture import fixture
from parcel_group_support import add_fences
from building_creator.blender.parcel_movement import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,roots,source_scene
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import digest

class GroupNative(GroundModesIntegrationTests):
 def fixture(self,independent=True):
    e,c,ids,bps=fixture(False,False);self.publish({'environment':e,'city':c},blueprints=bps);add_fences(self.scene,ids,self.publish,independent)
    s=self.scene.bc_environment;s.move_mode='GROUP';s.move_group_ids=json.dumps(ids);s.move_parcel_id=ids[0];s.move_delta=(2,0);return ids
 def health(self):
    e=load_environment(self.scene);self.assertFalse(reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(e.building_id)))
    keys=[]
    for entry in load_environment_plan(self.scene).components:
      if any(entry.component['semantic'].startswith('fence:'+fid+':') for fid,f in e.data['fences'].items() if f.get('shared')):
        objs=[o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id];self.assertEqual(1,len(objs));o=objs[0];keys.append(digest([list(map(list,o.matrix_world)),[list(v.co) for v in o.data.vertices],[list(p.vertices) for p in o.data.polygons]]))
    self.assertEqual(len(keys),len(set(keys)))
 def test_group_native_fences_gates_sources_ids_and_non_grid_samples(self):
    ids=self.fixture();e=load_environment(self.scene);c=load_city(self.scene);old=load_environment_plan(self.scene);source={bid:{o.as_pointer():o.data.as_pointer() if o.data else None for o in source_scene(bid).objects} for bid in c.data['designs']};samples=[]
    for delta in ((.17,0),(.73,0),(1.37,.19),(2,0)):
      self.scene.bc_environment.move_delta=delta;q=proposal(self.scene);samples.append({'delta':delta,'blocked':q['blocked'],'reasons':q['report']['reasons']})
    self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health();d=load_environment(self.scene)
    self.assertEqual(e.data['roads'],d.data['roads']);self.assertEqual(e.data['vegetation'],d.data['vegetation']);self.assertEqual(c.data['designs'],load_city(self.scene).data['designs']);self.assertEqual(set(old.by_id),set(load_environment_plan(self.scene).by_id))
    for bid,before in source.items():self.assertEqual(before,{o.as_pointer():o.data.as_pointer() if o.data else None for o in source_scene(bid).objects})
    from pathlib import Path
    Path(r'D:\blender_background_generator_addon\.local\environment-v1\night-20261025\unit3-fractional-cases.json').write_text(json.dumps(samples,ensure_ascii=False,indent=2),encoding='utf8')
 def test_group_native_cancel_failures_and_real_resources_exact(self):
    self.fixture();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);before=self.state();ids=inventory();native=snapshots(self.scene)
    bpy.ops.building_creator.parcel_movement(action='PREVIEW');bpy.ops.building_creator.parcel_movement(action='CANCEL');self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
    for phase in ('BEFORE','PRECOMMIT'):
      def fault(at):
        if at==phase:raise RuntimeError('Group fault '+phase)
      with self.assertRaises(Exception):self.publish(q,fault=fault)
      self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,snapshots(self.scene))
    from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
    apply=EnvironmentCityAdapter.apply
    for stop_at in (1,5,15):
      writes=[];stop=Event()
      def changed(adapter,change,context):
        result=apply(adapter,change,context);writes.append(change.component_id)
        if len(writes)==stop_at:stop.set()
        return result
      with patch.object(EnvironmentCityAdapter,'apply',changed),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
      self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,snapshots(self.scene))
    persist=EnvironmentAdapter.persist
    def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Group persist fault')
    with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
 def test_group_native_unselected_lock_late_edit_and_silent_partial(self):
    selected=self.fixture(False);s=self.scene.bc_environment;s.move_group_ids=json.dumps(selected[:2]);q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('fenc_',str(q['report']['reasons']));s.move_group_ids=json.dumps(selected)
    obj=roots(self.scene)[0];obj['bc_locked']=True;self.assertTrue(proposal(self.scene)['blocked']);del obj['bc_locked'];q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);obj['late_group_attachment']={'values':[1]}
    with self.assertRaises(ValueError):q['validate']()
    del obj['late_group_attachment'];q=proposal(self.scene);before=self.state();ids=inventory();apply=EnvironmentAdapter.apply
    def wrong(adapter,change,context):
      result=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('fence:'):
        o=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);o.data.vertices[0].co.z+=.02
      return result
    with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
 def test_group_native_unselected_empty_parcel_ground_is_protected(self):
    from copy import deepcopy
    from building_creator.core.values import new_id
    selected=self.fixture(False);e=load_environment(self.scene);pid=new_id('parcel');p=deepcopy(e.data['parcels'][selected[-1]])
    # An explicitly authored empty neighbor between the road and the frontage.
    # It has no site or fence through which the old check could protect it.
    p.update(polygon=[[18,3.2],[19,3.2],[19,4.8],[18,4.8]],point_ids=[new_id('ppt') for _ in range(4)],extensions={},locked=True)
    e=e.edited(lambda d:d['parcels'].__setitem__(pid,p));self.publish({'environment':e,'city':load_city(self.scene)})
    before=self.state();resources=inventory();native=snapshots(self.scene);q=proposal(self.scene)
    self.assertTrue(q['blocked'],q['report']);self.assertIn(pid,str(q['report']['reasons']));self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene));self.health()
 def test_group_native_house_path_keeps_parcels_and_shared_fence_geometry(self):
    selected=self.fixture();e=load_environment(self.scene);c=load_city(self.scene);s=self.scene.bc_environment
    pid=next(pid for pid,p in c.data['placements'].items() if e.data['sites'][p['site_id']]['parcel_id']==selected[0])
    old=load_environment_plan(self.scene);fixed={entry.component_id:entry.payload['geometry'] for entry in old.components if entry.component['semantic'].startswith(('parcel:','fence:'))}
    s.move_mode='HOUSE';s.move_placement_id=pid;s.move_delta=(.17,0);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health()
    self.assertEqual(e.data['parcels'],load_environment(self.scene).data['parcels']);self.assertEqual(fixed,{entry.component_id:entry.payload['geometry'] for entry in load_environment_plan(self.scene).components if entry.component_id in fixed})
    self.assertEqual(c.data['designs'],load_city(self.scene).data['designs']);self.assertEqual([pid],q['report']['placement_ids'])
