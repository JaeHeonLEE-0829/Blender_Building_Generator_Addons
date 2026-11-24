from threading import Event
from unittest.mock import patch
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_parcel_movement_native import snapshots
from parcel_movement_fixture import fixture
from building_creator.blender.yard_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.validation.reconciliation import reconcile

class YardsNative(GroundModesIntegrationTests):
 def setup_yard(self):
    e,c,p,s,k,b=fixture(False)
    self.publish({'environment':e,'city':c},blueprints={b.building_id:b});settings=self.scene.bc_environment;settings.fence_parcel_id=p;settings.fence_site_id=s;settings.fence_gate='SWING'
    from building_creator.blender.fence_runtime import proposal as fence
    f=fence(self.scene);self.assertFalse(f['blocked'],f['report']['reasons']);self.publish(f)
    settings.yard_parcel_id=p;settings.yard_action='CREATE';settings.yard_polygon='[[-14,23],[-5,23],[-5,25],[-14,25]]';return p,s,k,b
 def health(self):
    e,c=load_environment(self.scene),load_city(self.scene);self.assertFalse(reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(e.building_id)));self.assertFalse(reconcile(c.plan(e.data['frames']),CityAdapter(self.scene).bindings(c.building_id)))
 def test_yard_real_surface_and_related_house_whole_movement(self):
    from building_creator.blender.parcel_movement import proposal as move
    p,s,k,b=self.setup_yard();e=load_environment(self.scene);native={o.as_pointer():facts(o) for o in EnvironmentAdapter(self.scene).objects(e.building_id)};q=proposal(self.scene);self.publish(q);self.health();y=q['report']['yard_id'];plan=load_environment_plan(self.scene);entry=next(e for e in plan.components if e.component['semantic']=='yard:'+y);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);self.assertGreater(len(obj.data.polygons),2)
    self.assertTrue(all(facts(o)==native[o.as_pointer()] for o in self.scene.objects if o.as_pointer() in native));self.assertEqual(e.data['sites'],load_environment(self.scene).data['sites'])
    before={o.as_pointer():facts(o) for o in EnvironmentAdapter(self.scene).objects(e.building_id)};q=move(self.scene,mode='HOUSE',placement_id=k,parcel_id=p,delta=[.3,0],follow=False);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health();self.assertEqual(before[obj.as_pointer()],facts(obj))
    blocked=move(self.scene,mode='PARCEL',placement_id='',parcel_id=p,delta=[1,0],follow=False);self.assertTrue(blocked['blocked']);self.assertTrue(any('접지' in x for x in blocked['report']['reasons']))
    # Retain the established native movement sequence, including its actual
    # fractional-house and grid-whole support constraints. No tolerance change.
    q=move(self.scene,mode='HOUSE',placement_id=k,parcel_id=p,delta=[-.1,0],follow=False);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health()
    q=move(self.scene,mode='PARCEL',placement_id='',parcel_id=p,delta=[2,0],follow=False);self.assertTrue(q['blocked']);self.assertTrue(any('보호' in x for x in q['report']['reasons']));self.health();self.assertEqual(y,load_environment(self.scene).data['parcels'][p]['yard']['yard_id'])
 def test_yard_unoccupied_parcel_whole_movement_keeps_real_surface(self):
    from building_creator.blender.parcel_movement import proposal as move
    from building_creator.core.city import CityDocument
    e,c,p,s,k,b=fixture(False);e=e.edited(lambda d:d['sites'].clear());c=c.edited(lambda d:(d['placements'].clear(),d['designs'].clear()));self.publish({'environment':e,'city':c})
    settings=self.scene.bc_environment;settings.yard_parcel_id=p;settings.yard_action='CREATE';settings.yard_polygon='[[-14,23],[-5,23],[-5,25],[-14,25]]'
    self.publish(proposal(self.scene));e=load_environment(self.scene);y=e.data['parcels'][p]['yard'];self.health()
    q=move(self.scene,mode='PARCEL',placement_id='',parcel_id=p,delta=[1,0],follow=False);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();after=load_environment(self.scene);self.assertEqual(e.data['roads'],after.data['roads']);self.assertEqual(y['yard_id'],after.data['parcels'][p]['yard']['yard_id']);self.assertEqual([[v[0]+1,v[1]] for v in y['polygon']],after.data['parcels'][p]['yard']['polygon'])
 def test_yard_preview_cancel_failures_cancel_after_write_and_postpersist_restore(self):
    self.setup_yard();raw=self.state();native=snapshots(self.scene);resources=inventory();bpy.ops.building_creator.yard_edit(action='PREVIEW');from building_creator.operators.yards import _drafts
    self.assertIn(self.scene.as_pointer(),_drafts);bpy.ops.building_creator.yard_edit(action='CANCEL');self.assertEqual(raw,self.state());self.assertEqual(resources,inventory())
    q=proposal(self.scene)
    for phase in ('BEFORE','PRECOMMIT'):
      def fault(at):
        if at==phase:raise RuntimeError('Yard fault '+phase)
      with self.assertRaises(Exception):self.publish(q,fault=fault)
      self.assertEqual(raw,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory())
    apply=EnvironmentAdapter.apply;stop=Event()
    def cancel_after_write(adapter,change,context):
      result=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('yard:'):stop.set()
      return result
    with patch.object(EnvironmentAdapter,'apply',cancel_after_write),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
    self.assertTrue(stop.is_set());self.assertEqual(raw,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory())
    persist=EnvironmentAdapter.persist
    def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Yard postpersist fault')
    with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(raw,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory());self.health()
 def test_yard_locks_late_attachment_silent_mesh_corruption_and_delete(self):
    self.setup_yard();q=proposal(self.scene);self.publish(q);e=load_environment(self.scene);entry=next(x for x in load_environment_plan(self.scene).components if x.component['semantic'].startswith('yard:'));obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);s=self.scene.bc_environment;s.yard_action='STYLE';s.yard_material='rock';obj['bc_locked']=True
    with self.assertRaises(ValueError):proposal(self.scene)
    del obj['bc_locked'];q=proposal(self.scene);obj['late_attachment']={'keep':[1]}
    with self.assertRaises(ValueError):q['validate']()
    del obj['late_attachment'];q=proposal(self.scene);raw=self.state();resources=inventory();native=snapshots(self.scene);apply=EnvironmentAdapter.apply
    def corrupt(adapter,change,context):
      value=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('yard:'):
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);obj.data.vertices[0].co.z+=.02
      return value
    with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(raw,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene));s.yard_action='REMOVE';obj['custom_yard_data']={'keep':[2]}
    with self.assertRaisesRegex(ValueError,'사용자'):proposal(self.scene)
    del obj['custom_yard_data'];self.publish(proposal(self.scene));self.health();self.assertFalse(any(x.component['semantic'].startswith('yard:') for x in load_environment_plan(self.scene).components))
