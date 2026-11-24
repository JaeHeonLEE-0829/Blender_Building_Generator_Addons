from copy import deepcopy
from threading import Event
from unittest.mock import patch
import bpy
from test_facilities_native import FacilitiesNative
from test_ground_modes import inventory
from test_streetlight_native import snapshots
from building_creator.blender.facility_runtime import proposal,contacts
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.core.values import new_id
from building_creator.core.roads import promote


class FacilitySurfaceNative(FacilitiesNative):
 def setup_sidewalk(self):
    self.setup_facility();e=load_environment(self.scene);s=self.scene.bc_environment;r=s.facility_region_id;region=e.data['regions'][r];rid=new_id('road');road={k:region[k] for k in ('ground_id','owner_id','frame_id')};road.update(points=[[-28,-18,0],[28,-18,0]],width=4,sidewalk=4,blend=1);promote(road,rid,r)
    e=e.edited(lambda d:(d.update(version='1.17.0'),d['roads'].__setitem__(rid,road)));self.publish({'environment':e,'city':load_city(self.scene)});s.facility_mount_mode='SIDEWALK';s.facility_road_id=rid;s.facility_segment_id=road['segment_ids'][0];s.facility_surface_side='LEFT';s.facility_surface_station=10;s.facility_surface_inset=2;s.facility_surface_facing='TOWARD_ROAD';return rid

 def test_surface_actual_sidewalk_top_four_fixed_assets_and_native_light(self):
    rid=self.setup_sidewalk();e=load_environment(self.scene);plan=load_environment_plan(self.scene);old={o.as_pointer():facts(o) for o in EnvironmentAdapter(self.scene).objects(e.building_id)};before=e.to_dict();ids=[];s=self.scene.bc_environment
    for index,kind in enumerate(('VENDING_DRINK','VENDING_CUP','BENCH','BIN','STREETLIGHT')):
      s.facility_kind=kind;s.facility_surface_station=6+index*9;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);fid=q['report']['facility_id'];ids.append(fid);self.assertEqual([rid],q['report']['surface_hosts']);self.publish(q);self.health();v=load_environment(self.scene).data['facilities'][fid];self.assertAlmostEqual(.18,v['position'][2],places=6);self.assertEqual(rid,v['surface_binding']['road_id'])
    self.assertTrue(all(facts(o)==old[o.as_pointer()] for o in self.scene.objects if o.as_pointer() in old));after=load_environment(self.scene).to_dict()
    for category in ('roads','sites','parcels','vegetation','grounds'):self.assertEqual(before[category],after[category])
    self.assertEqual(5,len(ids));self.assertEqual(1,len([o for o in self.scene.objects if o.type=='LIGHT' and o.get('bc_environment_id')]))

 def test_surface_host_lock_direct_edits_snapshot_changes_and_unknown_data_are_guarded(self):
    rid=self.setup_sidewalk();s=self.scene.bc_environment;s.facility_kind='BIN';q=proposal(self.scene);self.publish(q);fid=q['report']['facility_id'];e=load_environment(self.scene);s.facility_action='MOVE';s.facility_selection_id=fid;s.facility_surface_station=11;cid=next(e.component_id for e in load_environment_plan(self.scene).components if e.component['semantic']=='road:'+rid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid);obj['bc_locked']=True;q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('잠금',str(q['report']['reasons']));del obj['bc_locked'];q=proposal(self.scene);obj.data.vertices[0].co.z+=.01
    with self.assertRaisesRegex(ValueError,'직접'):q['validate']()
    obj.data.vertices[0].co.z-=.01;self.scene.view_layers[0].update()
    # Publish a clean exact plan only as fixture repair; do not erase a user's edit.
    obj.data.vertices[0].co.z=load_environment_plan(self.scene).by_id[cid].payload['geometry']['vertices'][0][2]
    from building_creator.application.commands.roads import propose as edit_road
    e=load_environment(self.scene);q=edit_road(e,load_city(self.scene),rid,s.facility_region_id,'DIMENSIONS',width=4.2,sidewalk=4);self.assertTrue(q['blocked']);self.assertIn(fid,str(q['report']['reasons']));self.assertIn(rid,str(q['report']['reasons']))
    e=e.edited(lambda d:d['facilities'][fid]['surface_binding'].update(opaque={'keep':[7]}));self.publish({'environment':e,'city':load_city(self.scene)});s.facility_action='REMOVE'
    with self.assertRaisesRegex(ValueError,'미지'):proposal(self.scene)
    s.facility_action='MOVE';s.facility_mount_mode='GROUND';s.facility_position=(18,8);q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('미지',str(q['report']['reasons']))

 def test_surface_cancel_faults_real_write_and_corruption_restore_raw_and_all_ids(self):
    rid=self.setup_sidewalk();s=self.scene.bc_environment;s.facility_kind='STREETLIGHT';before=self.state();physical=snapshots(self.scene);resources=inventory();bpy.ops.building_creator.facility_edit(action='PREVIEW');bpy.ops.building_creator.facility_edit(action='CANCEL');self.assertEqual(before,self.state());self.assertEqual(resources,inventory());q=proposal(self.scene)
    for phase in ('BEFORE','PRECOMMIT'):
      def fault(at):
        if at==phase:raise RuntimeError('Sidewalk phase '+phase)
      with self.assertRaises(Exception):self.publish(q,fault=fault)
      self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory())
    original=EnvironmentAdapter.apply;stop=Event()
    def wrote(adapter,change,context):
      result=original(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('facility:'):stop.set()
      return result
    with patch.object(EnvironmentAdapter,'apply',wrote),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
    self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory())
    def corrupt(adapter,change,context):
      result=original(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('facility:'):next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id).data.vertices[0].co.z+=.01
      return result
    with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory());self.health()

 def test_surface_invalid_station_narrow_sidewalk_stale_refs_and_explicit_ground_detach(self):
    rid=self.setup_sidewalk();s=self.scene.bc_environment;s.facility_surface_station=100;q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('범위 밖',str(q['report']['reasons']));s.facility_surface_station=10;s.facility_surface_inset=.1;q=proposal(self.scene);self.assertTrue(q['blocked']);s.facility_surface_inset=2;s.facility_segment_id='rdseg_missing';q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('rdseg_missing',str(q['report']['reasons']));s.facility_segment_id=load_environment(self.scene).data['roads'][rid]['segment_ids'][0];q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);fid=q['report']['facility_id'];s.facility_action='MOVE';s.facility_selection_id=fid;s.facility_mount_mode='GROUND';s.facility_position=(18,8);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();v=load_environment(self.scene).data['facilities'][fid];self.assertNotIn('surface_binding',v);self.assertAlmostEqual(.03,v['position'][2],places=6)

 def test_surface_graded_multisegment_miter_and_rigid_frame_preserve_meshes(self):
    rid=self.setup_sidewalk();e=load_environment(self.scene)
    def prepare(d):
      road=d['roads'][rid];road['points']=[[-28,-18,0],[0,-18,.05],[24,-10,.1]];road['point_ids'].append(new_id('rdpt'));road['segment_ids'].append(new_id('rdseg'))
    e=e.edited(prepare);self.publish({'environment':e,'city':load_city(self.scene)});s=self.scene.bc_environment;s.facility_kind='BENCH';s.facility_surface_station=15.37;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();first=q['report']['facility_id'];s.facility_kind='BIN';s.facility_segment_id=e.data['roads'][rid]['segment_ids'][1];s.facility_surface_station=10.13;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();second=q['report']['facility_id'];e=load_environment(self.scene);self.assertGreater(e.data['facilities'][first]['position'][2],.20);self.assertGreater(e.data['facilities'][second]['yaw'],.3)
    old={o['bc_environment_component']:o.data.as_pointer() for o in EnvironmentAdapter(self.scene).objects(e.building_id) if o.data};bindings={fid:deepcopy(e.data['facilities'][fid]['surface_binding']) for fid in (first,second)};frame=e.data['facilities'][first]['frame_id'];e=e.edited(lambda d:d['frames'][frame].update(origin=[123,17,2],yaw=.13));self.publish({'environment':e,'city':load_city(self.scene)});self.health()
    for fid in (first,second):self.assertEqual(bindings[fid],load_environment(self.scene).data['facilities'][fid]['surface_binding'])
    for o in EnvironmentAdapter(self.scene).objects(e.building_id):
      if o.get('bc_environment_component') in old:self.assertEqual(old[o['bc_environment_component']],o.data.as_pointer())

 def test_surface_junction_cutout_and_later_grade_change_block_before_writes(self):
    from pathlib import Path
    import runpy
    fixture=runpy.run_path(str(Path(__file__).resolve().parents[1]/'unit/test_road_junctions.py'))['fixture']
    from building_creator.application.commands.road_junctions import propose as junction
    from building_creator.blender.road_junction_runtime import proposal as junction_proposal
    e,c,a=fixture('CROSS');q=junction(e,c,**a,width_a=4,walk_a=4,width_b=4,walk_b=4);self.assertFalse(q['blocked'],q['report']);e=q['environment'];self.publish(q);s=self.scene.bc_environment;s.facility_action='CREATE';s.facility_kind='BIN';s.facility_region_id=a['region_id'];s.facility_mount_mode='SIDEWALK';s.facility_road_id=a['road_a'];s.facility_segment_id=a['segment_a'];s.facility_surface_side='LEFT';s.facility_surface_station=24;s.facility_surface_inset=2;s.facility_surface_facing='TOWARD_ROAD';before=self.state();blocked=proposal(self.scene);self.assertTrue(blocked['blocked']);self.assertEqual(before,self.state());self.assertIn(a['road_a'],str(blocked['report']))
    s.facility_surface_station=8;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();fid=q['report']['facility_id'];s.junction_id=next(iter(e.data['road_junctions']));s.junction_height=.25;s.junction_width_a=4;s.junction_walk_a=4;s.junction_width_b=4;s.junction_walk_b=4;before=self.state();physical=snapshots(self.scene);resources=inventory();q=junction_proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn(fid,str(q['report']['reasons']));self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory())
