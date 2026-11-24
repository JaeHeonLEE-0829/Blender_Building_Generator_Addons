"""Occupied independent villages, actual road seams and atomic link lifecycle."""
from copy import deepcopy
from threading import Event
from unittest.mock import patch
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_intervillage_occupied_native import OccupiedInterVillageNative
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import proposal,connection_contacts
from building_creator.core.frames import point
from building_creator.core.values import new_id
from building_creator.core.parcels import root


class InterVillageRoadNative(GroundModesIntegrationTests):
    def test_occupied_cross_links_bundle_delete_and_restore(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from building_creator.application.commands.facilities import propose as facility
        from building_creator.blender.persistence.villages import read
        from building_creator.blender.ground_sources import target_objects
        from building_creator.operators.village import _drafts as village_drafts,cancel_all
        from building_creator.operators.roads import _drafts as road_drafts,clear as clear_road
        self.prepare_scene();env=load_environment(self.scene);vid=self.villages[0]
        # An unrelated pole is explicitly removed before saving, so the test
        # exercises the documented village delete flow without orphaning it.
        extra=next(fid for fid,f in env.data['facilities'].items() if f['owner_id']==vid and fid!=self.source)
        q=facility(env,load_city(self.scene),env.data['facilities'][extra]['region_id'],'REMOVE',facility_id=extra)
        self.assertFalse(q['blocked'],q['report']);self.publish(q)
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        original=load_environment(self.scene);original_city=load_city(self.scene);cid=q['report']['connection_id'];rid=q['report']['road_id']
        sid=next(k for k,v in original.data['utility_spans'].items() if self.source in (v['source_facility_id'],v['target_facility_id']))
        gid=next(k for k,g in original.data['grounds'].items() if g.get('owner_id')==vid);target=original.data['grounds'][gid]['target_ground_id']
        ground=target_objects(self.scene,original,target)[0];other=self.villages[1];other_facility=deepcopy(original.data['facilities'][self.target]);other_vegetation=deepcopy({k:v for k,v in original.data['vegetation'].items() if v['owner_id']==other})
        with TemporaryDirectory() as tmp,patch('building_creator.blender.thumbnail_jobs.village'):
            path=Path(tmp)/'occupied-cross.bcvillage.json'
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=vid,filepath=str(path),include_connections=True,include_cross_utility=True,include_cross_roads=True,include_linked_ground=True))
            saved,_=read(path);self.assertEqual('1.8.0',saved['version'])
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,remove_internal_utility=True,disconnect_cross_utility=True,retain_utility=True,disconnect_cross_roads=True))
            before=self.state();resources=inventory();self.scene.bc_environment.ground=ground
            try:
                import os,shutil
                checkpoint=os.environ.get('BC_OCCUPIED_RECOVERY_CHECKPOINT')
                if checkpoint:
                    checkpoint=Path(checkpoint);checkpoint.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(path,checkpoint/'saved.bcvillage.json')
                    bpy.ops.wm.save_as_mainfile(filepath=str(checkpoint/'deleted-copy.blend'),copy=True)
                from building_creator.application.commands.village_exact_recovery import prepare as prepare_recovery
                prepare_recovery(load_environment(self.scene),load_city(self.scene),saved,restore_link=True,restore_cross=True)
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True,recover_cross_utility=True))
                draft=village_drafts[self.scene.as_pointer()];self.assertEqual([sid],draft['recovery_cross_ids']);self.assertEqual([cid],draft['archived_road_ids'])
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True,recover_cross_utility=True))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                restored=load_environment(self.scene);self.assertEqual(original.data['utility_spans'][sid],restored.data['utility_spans'][sid]);self.assertEqual(other_facility,restored.data['facilities'][self.target])
                self.assertEqual(other_vegetation,{k:v for k,v in restored.data['vegetation'].items() if v['owner_id']==other})
                s=self.scene.bc_environment;s.road_action='RESTORE';s.road_retired_connection_id=cid
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_edit(action='PREVIEW'));self.assertFalse(road_drafts[self.scene.as_pointer()]['blocked'],road_drafts[self.scene.as_pointer()]['report'])
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_edit(action='APPLY'))
                actual=load_environment(self.scene);self.assertEqual(original.data['connections'][cid],actual.data['connections'][cid]);self.assertEqual(original.data['roads'][rid],actual.data['roads'][rid])
                self.assertEqual(set(original_city.data['placements']),set(load_city(self.scene).data['placements']))
            finally:cancel_all();clear_road(self.scene)

    def test_combined_cross_road_and_wire_bundle_save(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from building_creator.blender.persistence.villages import read
        self.prepare_scene();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        env=load_environment(self.scene);vid=env.data['roads'][self.road_a]['owner_id'];cid=q['report']['connection_id']
        spans={sid for sid,v in env.data['utility_spans'].items() if vid in [env.data['facilities'][v[k]]['owner_id'] for k in ('source_facility_id','target_facility_id')]}
        self.assertTrue(spans);before=self.state();ids=inventory()
        with TemporaryDirectory() as tmp,patch('building_creator.blender.thumbnail_jobs.village'):
            path=Path(tmp)/'road-and-wire.bcvillage.json'
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=vid,filepath=str(path),include_connections=True,include_cross_utility=True,include_cross_roads=True,include_linked_ground=True))
            bundle,_=read(path);self.assertEqual('1.8.0',bundle['version']);self.assertIn(cid,bundle['payload']['cross_road_backup']['connections']);self.assertEqual(spans,set(bundle['payload']['cross_utility_backup']['spans']))
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_archived_connection_restores_original_ids_and_checks_scene(self):
        from building_creator.operators.roads import _drafts,clear
        self.prepare_scene();joined=proposal(self.scene);self.assertFalse(joined['blocked'],joined['report']);self.publish(joined)
        cid=joined['report']['connection_id'];rid=joined['report']['road_id'];original=load_environment(self.scene)
        s=self.scene.bc_environment;s.road_action='UNJOIN';s.road_selection_id=rid
        removed=proposal(self.scene);self.assertFalse(removed['blocked'],removed['report']);self.publish(removed)
        raw=self.state();ids=inventory();s.road_action='RESTORE';s.road_retired_connection_id=cid
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_edit(action='PREVIEW'))
            q=_drafts[self.scene.as_pointer()];self.assertFalse(q['blocked'],q['report']);self.assertEqual(cid,q['report']['connection_id']);self.assertEqual(rid,q['report']['road_id'])
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_edit(action='CANCEL'));self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]
            def fault(stage):
                if stage=='PRECOMMIT':raise RuntimeError('restore failure')
            with self.assertRaisesRegex(Exception,'restore failure'):self.publish(q,fault=fault)
            self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.road_edit(action='APPLY'))
            actual=load_environment(self.scene);self.assertEqual(original.data['connections'][cid],actual.data['connections'][cid]);self.assertEqual(original.data['roads'][rid],actual.data['roads'][rid])
            connection_contacts(self.scene,actual,load_environment_plan(self.scene),q['report'])
        finally:clear(self.scene)

    def publish(self,p,**kwargs):
        if p.get('preparation') is not None:kwargs['prepared_environment']=p['preparation']
        return super().publish(p,**kwargs)

    def prepare_scene(self):
        OccupiedInterVillageNative.prepare_scene(self)
        from building_creator.blender.utility_runtime import proposal as wire_proposal
        wire=wire_proposal(self.scene);self.assertFalse(wire['blocked'],wire['report']);self.publish(wire)
        env,city=load_environment(self.scene),load_city(self.scene);owners=self.villages
        ra,rb=[next(rid for rid,r in env.data['roads'].items() if r['owner_id']==owner) for owner in owners]
        a,b=[env.data['roads'][rid] for rid in (ra,rb)];target=root(env.data,a['ground_id']);g=env.data['grounds'][target]
        start=point(env.data['frames'][a['frame_id']],a['points'][-1]);end=point(env.data['frames'][b['frame_id']],b['points'][0]);region=new_id('region')
        env=env.edited(lambda d:d['regions'].__setitem__(region,{'kind':'RESIDENTIAL','name':'Explicit scene road corridor','ground_id':target,'frame_id':g['frame_id'],'owner_id':env.building_id,'bounds':[start[0],-30,end[0],10],'extensions':{'future':{'keep':[1,2]}}}))
        self.publish({'environment':env,'city':city});s=self.scene.bc_environment
        s.road_action='JOIN';s.road_region_id=region;s.road_selection_id=ra;s.road_point_id=a['point_ids'][-1];s.road_connect_target_id=rb;s.road_connect_point_id=b['point_ids'][0]
        self.env,self.city,self.road_a,self.road_b=env,city,ra,rb
        return env,city

    def test_occupied_join_disconnect_keeps_sources_plants_and_original_geometry(self):
        env,city=self.prepare_scene();before=load_environment_plan(self.scene);raw_city=city.dumps()
        keep={o.as_pointer():(o.data.as_pointer() if o.data else None,facts(o)) for o in self.scene.objects if o.get('bc_environment_component') and before.by_id[o['bc_environment_component']].component['semantic'] not in ('road:'+self.road_a,'road:'+self.road_b)}
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        after=load_environment(self.scene);plan=load_environment_plan(self.scene);connection_contacts(self.scene,after,plan,q['report'])
        for o in self.scene.objects:
            if o.as_pointer() in keep:self.assertEqual(keep[o.as_pointer()],(o.data.as_pointer() if o.data else None,facts(o)))
        self.assertEqual(raw_city,load_city(self.scene).dumps());self.assertEqual(env.data['vegetation'],after.data['vegetation'])
        for rid in env.data['roads']:self.assertEqual(env.data['roads'][rid],after.data['roads'][rid])
        self.assertEqual(6,len(city.data['placements']));self.assertEqual(3,len(city.data['designs']))
        self.assertEqual(4,len([o for o in self.scene.objects if o.type=='CURVE']))
        self.scene.bc_environment.road_action='UNJOIN';self.scene.bc_environment.road_selection_id=q['report']['road_id']
        removed=proposal(self.scene);self.assertFalse(removed['blocked'],removed['report']);self.publish(removed)
        restored=load_environment_plan(self.scene)
        self.assertEqual({cid:e.payload['geometry'] for cid,e in before.by_id.items()},{cid:e.payload['geometry'] for cid,e in restored.by_id.items()})
        self.assertEqual(raw_city,load_city(self.scene).dumps());self.assertFalse(load_environment(self.scene).data['connections'])

    def test_road_link_cancel_and_staged_failures_restore_exact_resources(self):
        self.prepare_scene();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);raw=self.state();ids=inventory()
        for stage in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==stage:raise RuntimeError('Injected '+stage)
            with self.assertRaises(RuntimeError):self.publish(q,fault=fault)
            self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())
        stop=Event();original=EnvironmentAdapter.apply
        def apply(adapter,change,context):
            result=original(adapter,change,context)
            if (change.after or change.before).component['semantic'].startswith('road:'):stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',apply),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())
        original=EnvironmentAdapter.persist
        def persist(adapter,*args):original(adapter,*args);raise RuntimeError('Injected persist')
        with patch.object(EnvironmentAdapter,'persist',persist),self.assertRaises(Exception):self.publish(q)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())

    def test_native_lock_obstacle_and_user_reference_blocks(self):
        env,city=self.prepare_scene();before=load_environment_plan(self.scene);cid=next(e.component_id for e in before.components if e.component['semantic']=='road:'+self.road_a)
        road=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid);road['bc_locked']=True;raw=self.state()
        q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertEqual(raw,self.state());road['bc_locked']=False
        bpy.ops.mesh.primitive_cube_add(size=2,location=(267,-8,1));obstacle=bpy.context.object;mesh=obstacle.data;self.scene.view_layers[0].update()
        q=proposal(self.scene);self.assertTrue(q['blocked'],q['report']);self.assertTrue(any('사용자 자원' in r for r in q['report']['reasons']));self.assertEqual(raw,self.state())
        bpy.data.objects.remove(obstacle,do_unlink=True);bpy.data.meshes.remove(mesh);self.scene.view_layers[0].update()
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);rid=q['report']['road_id'];plan=load_environment_plan(self.scene)
        cid=next(e.component_id for e in plan.components if e.component['semantic']=='road:'+rid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid)
        self.scene.bc_environment.road_action='UNJOIN';self.scene.bc_environment.road_selection_id=rid;raw=self.state();self.scene['future_road_pointer']=obj
        blocked=proposal(self.scene);self.assertTrue(blocked['blocked'],blocked['report']);self.assertEqual(raw,self.state());self.assertEqual(obj,self.scene['future_road_pointer'])
        del self.scene['future_road_pointer'];obj['future_user_data']={'keep':[1,2]};blocked=proposal(self.scene);self.assertTrue(blocked['blocked']);self.assertEqual(raw,self.state())

