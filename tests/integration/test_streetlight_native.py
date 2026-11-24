from copy import deepcopy
from threading import Event
from unittest.mock import patch
import bpy
from test_facilities_native import FacilitiesNative
from test_ground_modes import inventory
from test_parcel_movement_native import snapshots as ordinary_snapshots
from building_creator.blender.facility_runtime import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.environment_lights import verify

def snapshots(scene):
    return ordinary_snapshots(scene),{o.as_pointer():(o.data.as_pointer(),facts(o)) for o in scene.objects if o.type=='LIGHT' and o.get('bc_environment_id')}

class StreetlightNative(FacilitiesNative):
 def lamp(self):
    self.setup_facility();s=self.scene.bc_environment;s.facility_kind='STREETLIGHT';q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();fid=q['report']['facility_id'];s.facility_action='MOVE';s.facility_selection_id=fid
    def native():
      plan=load_environment_plan(self.scene);entry=next(e for e in plan.components if e.component['semantic']=='facility-light:'+fid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);verify(obj,entry.payload['geometry']);return entry,obj
    return fid,native
 def test_streetlight_real_light_settings_frame_reuse_and_silent_edit_detection(self):
    fid,native=self.lamp();entry,obj=native();self.assertEqual('LIGHT',obj.type);s=self.scene.bc_environment;body_id=next(e.component_id for e in load_environment_plan(self.scene).components if e.component['semantic']=='facility:'+fid);body=next(o for o in self.scene.objects if o.get('bc_environment_component')==body_id);body_data=body.data.as_pointer();obj['future_object']={'kept':[3]};s.facility_light_energy=225;s.facility_light_color=(.8,.9,1);q=proposal(self.scene);self.assertEqual([entry.component_id],q['report']['changed_components']);self.publish(q);self.health();entry,obj=native();self.assertEqual(225,obj.data.energy);self.assertEqual(body_data,body.data.as_pointer());self.assertEqual([3],list(obj['future_object']['kept']))
    s.facility_position=(18.37,8.21);s.facility_yaw=.2;q=proposal(self.scene);self.publish(q);self.health();entry,obj=native();data=obj.data.as_pointer();body_data=body.data.as_pointer();e=load_environment(self.scene);frame=e.data['facilities'][fid]['frame_id'];e=e.edited(lambda d:d['frames'][frame].update(origin=[123,17,2],yaw=.13));self.publish({'environment':e,'city':load_city(self.scene)});self.health();entry,obj=native();self.assertEqual(data,obj.data.as_pointer());self.assertEqual(body_data,body.data.as_pointer());self.assertGreater(obj.location.x,130);obj.data.energy+=.5
    with self.assertRaisesRegex(ValueError,'직접'):proposal(self.scene)
    self.assertEqual(225.5,obj.data.energy)
 def test_streetlight_copy_on_write_failure_cancel_and_corruption_restore_all_ids(self):
    fid,native=self.lamp();entry,obj=native();before=self.state();physical=snapshots(self.scene);resources=inventory();s=self.scene.bc_environment;s.facility_light_energy=320;q=proposal(self.scene)
    for phase in ('BEFORE','PRECOMMIT'):
      def failed(at):
        if at==phase:raise RuntimeError('Streetlight phase fault '+phase)
      with self.assertRaises(Exception):self.publish(q,fault=failed)
      self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory())
    apply=EnvironmentAdapter.apply;stop=Event()
    def cancelled(adapter,change,context):
      result=apply(adapter,change,context)
      if change.after and change.after.geometry_value('kind')=='ENV_LIGHT':stop.set()
      return result
    with patch.object(EnvironmentAdapter,'apply',cancelled),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
    self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory())
    def corrupted(adapter,change,context):
      result=apply(adapter,change,context)
      if change.after and change.after.geometry_value('kind')=='ENV_LIGHT':next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id).data.energy+=1
      return result
    with patch.object(EnvironmentAdapter,'apply',corrupted),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory());self.health()
 def test_streetlight_both_native_locks_unknown_data_and_late_energy_are_protected(self):
    fid,native=self.lamp();entry,obj=native();s=self.scene.bc_environment;s.facility_light_energy=180;obj['bc_locked']=True
    with self.assertRaises(ValueError):proposal(self.scene)
    del obj['bc_locked'];obj.data['future_data']={'kept':[1]}
    with self.assertRaises(ValueError):proposal(self.scene)
    self.assertEqual([1],list(obj.data['future_data']['kept']));del obj.data['future_data'];q=proposal(self.scene);obj.data.color[0]=.7
    with self.assertRaises(ValueError):q['validate']()
    self.assertAlmostEqual(.7,obj.data.color[0],places=6)

 def test_streetlight_default_nodes_supported_and_real_node_edit_blocks(self):
    fid,native=self.lamp();entry,obj=native();s=self.scene.bc_environment;s.facility_light_energy=180;q=proposal(self.scene);self.assertFalse(q['blocked']);node=next(n for n in obj.data.node_tree.nodes if n.type=='EMISSION');previous=node.inputs['Strength'].default_value;node.inputs['Strength'].default_value=previous+.125
    with self.assertRaises(ValueError):q['validate']()
    self.assertEqual(previous+.125,node.inputs['Strength'].default_value)

 def test_streetlight_addition_to_previous_ui_saved_four_props_preserves_all_previous_geometry(self):
    from pathlib import Path
    sample=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/ui-facilities-asset101/Untitled.blend'
    with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
    for text in dst.texts:
      if text:text.use_fake_user=True
    self.scene=next(s for s in dst.scenes if load_environment(s));bpy.context.window.scene=self.scene;self.scene.view_layers[0].update();before=load_environment(self.scene);self.assertEqual(4,len(before.data['facilities']));native={obj['bc_environment_component']:facts(obj) for obj in self.scene.objects if obj.get('bc_environment_component')};s=self.scene.bc_environment;s.facility_region_id=next(iter(before.data['facilities'].values()))['region_id'];s.facility_action='CREATE';s.facility_kind='STREETLIGHT';s.facility_position=(1118,31);s.facility_yaw=0;s.facility_light_energy=225;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(2,len(q['report']['changed_components']));self.publish(q);self.health();after=load_environment(self.scene);self.assertEqual(5,len(after.data['facilities']));self.assertTrue(all(after.data['facilities'][fid]==value for fid,value in before.data['facilities'].items()));self.assertTrue(all(facts(obj)==native[obj['bc_environment_component']] for obj in self.scene.objects if obj.get('bc_environment_component') in native))

 def test_streetlight_nested_payload_delete_is_guarded_and_ordinary_delete_removes_native_light(self):
    fid,native=self.lamp();entry,obj=native();e=load_environment(self.scene).edited(lambda d:d['facilities'][fid]['lighting'].update(future_control={'keep':[7,8]}));self.publish({'environment':e,'city':load_city(self.scene)});s=self.scene.bc_environment;s.facility_action='REMOVE';before=self.state();physical=snapshots(self.scene);resources=inventory()
    with self.assertRaisesRegex(ValueError,'미지'):proposal(self.scene)
    self.assertEqual(before,self.state());self.assertEqual(physical,snapshots(self.scene));self.assertEqual(resources,inventory());e=load_environment(self.scene).edited(lambda d:d['facilities'][fid]['lighting'].pop('future_control'));self.publish({'environment':e,'city':load_city(self.scene)});light_pointer=obj.data.as_pointer();q=proposal(self.scene);self.publish(q);self.health();self.assertNotIn(fid,load_environment(self.scene).data['facilities']);self.assertFalse(any(o.type=='LIGHT' and o.get('bc_environment_id') for o in self.scene.objects));self.assertNotIn(light_pointer,{v.as_pointer() for v in bpy.data.lights})
