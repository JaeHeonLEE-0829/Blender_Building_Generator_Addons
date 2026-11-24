from copy import deepcopy
from threading import Event
from unittest.mock import patch
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_parcel_movement_native import snapshots
from region_authoring_fixture import fixture
from building_creator.blender.region_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.validation.reconciliation import reconcile

class RegionAuthoringNative(GroundModesIntegrationTests):
 def setup_region_authoring(self):
    e,c,g,r,v=fixture();self.publish({'environment':e,'city':c});return g,r,v
 def create(self,g,points=None):return proposal(self.scene,'','CREATE',0,None,None,.5,False,ground_id=g,points=points or [[0,-32],[32,-32],[32,32],[0,32]],name='Authored east')
 def share(self,g,r):
    p=self.create(g);self.publish(p);east=p['report'][0]['region_id'];p=proposal(self.scene,r,'SNAP',1,None,east,.5,True);self.publish(p);e=load_environment(self.scene);jid=next(k for k,j in e.data['region_junctions'].items() if any(m[0]==r for m in j['members']));return east,jid
 def health(self):
    e,c=load_environment(self.scene),load_city(self.scene);self.assertFalse(reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(e.building_id)));self.assertFalse(reconcile(c.plan(e.data['frames']),CityAdapter(self.scene).bindings(c.building_id)))
 def test_created_region_actual_parcel_and_building_reference_not_annotation_only(self):
    from building_creator.application.commands.parcels import edit as parcel
    from building_creator.application.commands.environment import connect_placement
    from building_creator.core.city import footprint,placement
    from building_creator.profiles.authoring import create_blueprint
    g,r,v=self.setup_region_authoring();e=load_environment(self.scene);before={o.as_pointer():facts(o) for o in self.scene.objects};q=self.create(g);rid=q['report'][0]['region_id'];self.publish(q);self.health()
    self.assertEqual(before,{o.as_pointer():facts(o) for o in self.scene.objects if not o.get('bc_region_boundary')});self.assertEqual(e.data['regions'][r],load_environment(self.scene).data['regions'][r]);d,c,report=parcel(load_environment(self.scene),load_city(self.scene),rid,'','CREATE',points=[[6,-9],[24,-9],[24,9],[6,9]]);pid=report[0]['parcel_id'];self.publish({'environment':d,'city':c})
    bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'site.width':6,'site.depth':5,'vegetation.count':0});pose=placement(bp.building_id,[15,0,0]);pose.update(frame_id=d.data['regions'][rid]['frame_id'],owner_id=v,environment_id=d.building_id);plc=pose['placement_id'];c=c.edited(lambda x:(x['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'owner_id':v,'name':'Authored parcel house'}),x['placements'].__setitem__(plc,pose)))
    d,c=connect_placement(d,c,plc,footprint(bp.parameters),g,margin=1,parcel_id=pid);self.publish({'environment':d,'city':c},blueprints={bp.building_id:bp});self.health();sid=c.data['placements'][plc]['site_id'];self.assertEqual(pid,d.data['sites'][sid]['parcel_id']);self.assertEqual(rid,d.data['parcels'][pid]['region_id'])
 def test_create_explicit_copy_surface_rejects_holes_preserves_original(self):
    from mathutils import Vector
    from building_creator.blender.ground_sources import source_evidence
    self.setup_region_authoring();source=self.source(x=0,hole=True);original=source_evidence(self.scene,source);copied,target=self.copy(source,offset=(0,0,0));gid=copied['ground_id']
    world=lambda p:list((source.matrix_world@Vector([*p,0]))[:2])
    valid=[world(p) for p in [[12,12],[24,12],[24,24],[12,24]]];p=self.create(gid,valid);self.publish(p);self.health();before=self.state();resources=inventory();native=snapshots(self.scene)
    with self.assertRaisesRegex(ValueError,'빈 공간'):self.create(gid,[world(p) for p in [[-6,-6],[2,-6],[2,2],[-6,2]]])
    self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene));self.assertEqual(original,source_evidence(self.scene,source))
 def test_create_real_write_cancel_and_phase_failures_restore_exact_raw_and_resources(self):
    g,r,v=self.setup_region_authoring();p=self.create(g);before=self.state();resources=inventory();native=snapshots(self.scene)
    s=self.scene.bc_environment;s.region_operation='CREATE';s.region_create_ground_id=g;s.region_create_center=(16,0);s.region_create_width=32;s.region_create_depth=64
    bpy.ops.building_creator.region_boundary(action='PREVIEW');from building_creator.operators.regions import _drafts
    preview_id=_drafts[self.scene.as_pointer()]['proposal']['report'][0]['region_id'];self.assertNotIn(preview_id,load_environment(self.scene).data['regions']);bpy.ops.building_creator.region_boundary(action='CANCEL');self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
    p=self.create(g)
    for phase in ('BEFORE','PRECOMMIT'):
      def fault(at):
        if at==phase:raise RuntimeError('Region create fault '+phase)
      with self.assertRaises(Exception):self.publish(p,fault=fault)
      self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene))
    apply=EnvironmentAdapter.apply;stop=Event()
    def changed(adapter,change,context):
      result=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('region:'):stop.set()
      return result
    with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
    self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene))
    persist=EnvironmentAdapter.persist
    def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Region persisted fault')
    with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(p)
    self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene));self.health()
 def test_unlink_preserves_geometry_and_blocks_actual_lock_late_edit_and_silent_partial(self):
    g,r,v=self.setup_region_authoring();east,jid=self.share(g,r);e=load_environment(self.scene);old=load_environment_plan(self.scene);before={o.as_pointer():facts(o) for o in self.scene.objects};obj=next(o for o in self.scene.objects if o.get('bc_region_boundary'))
    obj['bc_locked']=True
    with self.assertRaises(ValueError):proposal(self.scene,r,'UNLINK',1,None,None,.5,True,junction_id=jid)
    del obj['bc_locked'];p=proposal(self.scene,r,'UNLINK',1,None,None,.5,True,junction_id=jid);obj['late_attachment']={'data':[1]}
    with self.assertRaises(ValueError):p['validate']()
    del obj['late_attachment'];p=proposal(self.scene,r,'UNLINK',1,None,None,.5,True,junction_id=jid);self.publish(p);self.health();self.assertEqual(e.data['regions'],load_environment(self.scene).data['regions']);self.assertEqual(before,{o.as_pointer():facts(o) for o in self.scene.objects});self.assertEqual(old.hash,load_environment_plan(self.scene).hash)
    # A later valid boundary edit must reject silent native corruption, even
    # when the adapter would publish the corrupted mesh's observation hash.
    p=proposal(self.scene,east,'ADD',0,[16,-32],None,.5,False);raw=self.state();resources=inventory();physical=snapshots(self.scene);apply=EnvironmentAdapter.apply
    def wrong(adapter,change,context):
      result=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('region:'):
        o=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);o.data.vertices[0].co.z+=.02
      return result
    with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaises(Exception):self.publish(p)
    self.assertEqual(raw,self.state());self.assertEqual(resources,inventory());self.assertEqual(physical,snapshots(self.scene))
