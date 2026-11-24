from pathlib import Path
from threading import Event
from unittest.mock import patch
import runpy
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_streetlight_native import snapshots
from building_creator.blender.road_crossing_runtime import proposal,contacts
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.validation.reconciliation import reconcile

class RoadCrossingsNative(GroundModesIntegrationTests):
 def setup_crossing(self,kind='CROSS'):
    fixture=runpy.run_path(str(Path(__file__).resolve().parents[1]/'unit/test_road_crossings.py'))['fixture']
    e,c,jid,a=fixture(kind);self.publish({'environment':e,'city':c});s=self.scene.bc_environment;s.crossing_junction_id=jid;s.crossing_road_id=a['road_a'];s.crossing_leg='1';s.crossing_action='CREATE';s.crossing_offset=3;s.crossing_band=2;s.crossing_ramp=1.8;s.crossing_rule='KR';return jid,a
 def health(self):
    e=load_environment(self.scene);plan=load_environment_plan(self.scene);self.assertEqual([],reconcile(plan,EnvironmentAdapter(self.scene).bindings(e.building_id)));contacts(self.scene,e,plan)
 def test_crossing_real_ramp_paint_scope_and_stable_edit_remove(self):
    jid,a=self.setup_crossing();e=load_environment(self.scene);old={o.as_pointer():facts(o) for o in EnvironmentAdapter(self.scene).objects(e.building_id)};before=e.to_dict();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);cid=q['report']['crossing_id'];q['validate']();self.publish(q);self.health();plan=load_environment_plan(self.scene);paint=next(o for o in self.scene.objects if o.get('bc_environment_component')==next(x.component_id for x in plan.components if x.component['semantic']=='crossing:'+jid+':'+cid));self.assertEqual(24,len(paint.data.polygons));self.assertTrue(all(p.material_index==0 for p in paint.data.polygons));self.assertEqual('crosswalk_white',next(x for x in plan.components if x.component['semantic']=='crossing:'+jid+':'+cid).payload['geometry']['materials'][0])
    for obj in EnvironmentAdapter(self.scene).objects(e.building_id):
      if obj.as_pointer() in old and not obj.get('bc_environment_component') in q['report']['changed_components']:self.assertEqual(old[obj.as_pointer()],facts(obj))
    after=load_environment(self.scene).to_dict()
    for category in ('grounds','regions','roads','sites','parcels','vegetation'):self.assertEqual(before[category],after[category])
    s=self.scene.bc_environment;s.crossing_selection_id=cid;s.crossing_action='EDIT';s.crossing_offset=2.7;s.crossing_band=1.6;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(cid,q['report']['after']['crossing_id']);self.publish(q);self.health();s.crossing_action='REMOVE';q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();self.assertNotIn('crossings',load_environment(self.scene).data['road_junctions'][jid])
 def test_crossing_preview_cancel_phase_faults_write_cancel_and_corruption_restore_all(self):
    jid,a=self.setup_crossing();before=self.state();physical=snapshots(self.scene);resources=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_crossing_edit(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_crossing_edit(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(resources,inventory());q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons'])
    for phase in ('BEFORE','PRECOMMIT'):
      def fault(at):
        if at==phase:raise RuntimeError('Crossing phase '+phase)
      with self.assertRaises(Exception):self.publish(q,fault=fault)
      self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory())
    original=EnvironmentAdapter.apply;stop=Event()
    def wrote(adapter,change,context):
      result=original(adapter,change,context)
      if change.after and change.after.component['semantic']=='junction:'+jid:stop.set()
      return result
    with patch.object(EnvironmentAdapter,'apply',wrote),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
    self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory())
    def corrupt(adapter,change,context):
      result=original(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('crossing:'):next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id).data.vertices[0].co.z+=.01
      return result
    with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory());self.health()
 def test_crossing_native_locks_late_user_data_collision_and_duplicate_are_blocked(self):
    jid,a=self.setup_crossing();e=load_environment(self.scene);parent=next(o for o in self.scene.objects if o.get('bc_environment_component')==next(x.component_id for x in load_environment_plan(self.scene).components if x.component['semantic']=='junction:'+jid));parent['bc_locked']=True;q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('잠금',str(q['report']['reasons']));del parent['bc_locked'];q=proposal(self.scene);parent['user_note']={'future':[1,2]}
    with self.assertRaisesRegex(ValueError,'사용자'):q['validate']()
    del parent['user_note'];q=proposal(self.scene);self.publish(q);self.health();cid=q['report']['crossing_id'];q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn(cid,str(q['report']['reasons']))
    s=self.scene.bc_environment;s.crossing_action='EDIT';s.crossing_selection_id=cid;s.crossing_offset=2.7
    mesh=bpy.data.meshes.new('User obstacle mesh');mesh.from_pydata([[4,0,0],[5,0,0],[5,1,0],[4,1,0],[4,0,1],[5,0,1],[5,1,1],[4,1,1]],[],[[0,1,2,3],[4,5,6,7]]);obj=bpy.data.objects.new('Unmanaged user obstacle',mesh);self.scene.collection.objects.link(obj);self.scene.view_layers[0].update();q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('사용자 자원',str(q['report']['reasons']));self.assertIn(cid,str(q['report']['reasons']))
 def test_crossing_t_leg_two_connections_and_public_operator_path(self):
    jid,a=self.setup_crossing('T');s=self.scene.bc_environment;s.crossing_road_id=a['road_b'];s.crossing_leg='-1';before=self.state();q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertEqual(before,self.state());s.crossing_leg='1';s.crossing_rule='JP';self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_crossing_edit(action='PREVIEW'));from building_creator.operators.road_crossings import _drafts
    first=_drafts[self.scene.as_pointer()]['proposal']['report']['crossing_id'];self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_crossing_edit(action='APPLY'));self.health();s.crossing_selection_id=first;s.crossing_action='EDIT';self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_crossing_edit(action='LOAD'));self.assertEqual(a['road_b'],s.crossing_road_id);s.crossing_action='CREATE';s.crossing_road_id=a['road_a'];q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();self.assertEqual(2,len(load_environment(self.scene).data['road_junctions'][jid]['crossings']))
 def test_crossing_opaque_native_properties_and_rigid_frame_mesh_reuse(self):
    jid,a=self.setup_crossing();q=proposal(self.scene);self.publish(q);cid=q['report']['crossing_id'];s=self.scene.bc_environment;s.crossing_action='EDIT';s.crossing_selection_id=cid;s.crossing_offset=2.71
    plan=load_environment_plan(self.scene);entry=next(e for e in plan.components if e.component['semantic']=='crossing:'+jid+':'+cid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);obj['artist_note']={'preserve':[7,8]};q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();self.assertEqual([7,8],list(obj['artist_note']['preserve']))
    s.crossing_action='REMOVE';q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertIn('사용자 속성',str(q['report']['reasons']));s.crossing_action='EDIT';s.crossing_offset=2.73
    e=load_environment(self.scene);e=e.edited(lambda d:d['road_junctions'][jid]['crossings'][cid]['junction_binding'].update(provider_opaque={'source':cid}));self.publish({'environment':e,'city':load_city(self.scene)});q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();self.assertEqual({'source':cid},load_environment(self.scene).data['road_junctions'][jid]['crossings'][cid]['junction_binding']['provider_opaque']);s.crossing_action='REMOVE'
    with self.assertRaisesRegex(ValueError,'미지'):proposal(self.scene)
    e=load_environment(self.scene);pointers={o['bc_environment_component']:o.data.as_pointer() for o in EnvironmentAdapter(self.scene).objects(e.building_id) if o.data};frame=e.data['road_junctions'][jid]['frame_id'];e=e.edited(lambda d:d['frames'][frame].update(origin=[123.17,-17.37,2.3],yaw=.17));self.publish({'environment':e,'city':load_city(self.scene)});self.health()
    for o in EnvironmentAdapter(self.scene).objects(e.building_id):
      if o.get('bc_environment_component') in pointers:self.assertEqual(pointers[o['bc_environment_component']],o.data.as_pointer())
 def test_crossing_representable_submicron_transform_is_not_overwritten(self):
    jid,a=self.setup_crossing();plan=load_environment_plan(self.scene);entry=next(e for e in plan.components if e.component['semantic']=='junction:'+jid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);before=self.state();obj.location.x+=1e-7;self.scene.view_layers[0].update();matrix=tuple(map(tuple,obj.matrix_world));self.assertNotEqual(0,matrix[0][3]);q=proposal(self.scene);self.assertTrue(q['blocked'],'A representable direct transform must not be reset by replacement geometry');self.assertEqual(before,self.state());self.assertEqual(matrix,tuple(map(tuple,obj.matrix_world)))
