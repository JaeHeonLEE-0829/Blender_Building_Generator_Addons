"""Installed native shared fence safety, exact recovery and compatibility."""
import unittest,bpy
from test_fences import FenceIntegrationTests
from test_ground_modes import GroundModesIntegrationTests,inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.fence_runtime import proposal
from building_creator.core.values import digest
class SharedFenceIntegrationTests(GroundModesIntegrationTests):
    def fixture(self):
        from building_creator.generators.environment import hillside
        from building_creator.core.city import CityDocument
        from building_creator.application.commands.village import group_existing
        from building_creator.application.commands.parcels import edit
        e=hillside(size=64,road=False);g=next(iter(e.data['grounds']));e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
        e,c,v=group_existing(e,CityDocument(),'Shared',pivot=[0,0,0]);r=next(iter(e.data['regions']));ids=[]
        for x in (-24,-8,8):
            e,c,rep=edit(e,c,r,None,'CREATE',points=[[x,-12],[x+16,-12],[x+16,12],[x,12]]);ids.append(rep[0]['parcel_id'])
        self.publish({'environment':e,'city':c});self.pids=ids
        s=self.scene.bc_environment;s.fence_shared=True;s.fence_parcel_id=ids[0];s.fence_edge=1;s.fence_shared_parcel_id=ids[1];s.fence_shared_edge=3;s.fence_gate='NONE'
    def publish(self,p,**kwargs):
        result=super().publish(p,**kwargs)
        if p.get('report',{}).get('shared') and p['report'].get('after'):self.scene.bc_environment.fence_shared_id=p['report']['fence_id']
        return result
    def health(self):FenceIntegrationTests.health(self)
    def test_shared_asset_retire_restore_joint_selection(self):
        import json
        from copy import deepcopy
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.application.commands.fence_asset_replace import propose as replace
        from building_creator.application.commands.village_assets import record
        from building_creator.application.commands.material_resources import ASSET_KEY
        from building_creator.blender.material_resources import capture
        from building_creator.core.fence_archive import KEY
        from building_creator.operators.fences import cancel_all
        self.fixture();s=self.scene.bc_environment;q=proposal(self.scene);self.assertFalse(q['blocked']);self.publish(q);fid=q['report']['fence_id']
        part=next(p for p in q['report']['parts'] if p['role']=='PANEL');value,_=asset_fixture(part['length']);asset=deepcopy(value['asset']);mesh=deepcopy(value['realization'])
        material=bpy.data.materials.new('shared retired material');material.use_nodes=True;shader=capture(material);mesh['material_resources']={'body':shader['sha256']};asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);value=record(asset,mesh)
        q=replace(load_environment(self.scene),load_city(self.scene),fid,part['part_id'],value,confirmed_parcels=self.pids[:2]);self.publish(q);old=deepcopy(load_environment(self.scene).data['fences'][fid]);s.fence_action='REMOVE';s.fence_shared_id=fid
        try:
            s.fence_shared_confirm_ids=json.dumps(self.pids[:1]);q=proposal(self.scene);self.assertTrue(q['blocked'])
            for pid in self.pids[:2]:
                if pid not in json.loads(s.fence_shared_confirm_ids):self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence_joint_confirm(parcel_id=pid))
            q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);env=load_environment(self.scene);self.assertEqual(old,env.data['villages'][old['owner_id']]['extensions'][KEY]['fences'][fid]);self.health()
            import tempfile
            from pathlib import Path
            from building_creator.application.commands.fence_asset_export import validate as validate_export
            s.fence_action='RESTORE';s.fence_retired_id=fid;before_export=self.state();before_ids=inventory()
            with tempfile.TemporaryDirectory() as tmp:
                target=Path(tmp)/'retired-shared.json';self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence_export_assets(filepath=str(target)))
                exported=validate_export(json.loads(target.read_text(encoding='utf8')));self.assertEqual(fid,exported['payload']['fence_id']);self.assertEqual(old['extensions']['org.buildingcreator.fence_panel_assets'],exported['payload']['binding'])
            self.assertEqual(before_export,self.state());self.assertEqual(before_ids,inventory())
            from building_creator.application.commands.village import capture as village_capture,merge
            bundle=village_capture(env,load_city(self.scene),old['owner_id'],{});combined,newcity,_,owner=merge(env,load_city(self.scene),bundle,[150,0,0]);self.publish({'environment':combined,'city':newcity});self.health()
            newfid,newf=next(iter(load_environment(self.scene).data['villages'][owner]['extensions'][KEY]['fences'].items()));members=[m['parcel_id'] for m in newf['shared']['members']];self.assertNotEqual(fid,newfid)
            from building_creator.application.commands.fences import restore as restore_fence
            recovered=restore_fence(load_environment(self.scene),load_city(self.scene),newf['parcel_id'],newfid,confirmed_parcels=members);self.assertFalse(recovered['blocked'],recovered['report']['reasons']);self.publish(recovered);self.health()
            s.fence_shared_id=fid
            s.fence_action='RESTORE';s.fence_retired_id=fid;s.fence_shared_confirm_ids='[]'
            for pid in self.pids[:2]:self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence_joint_confirm(parcel_id=pid))
            before=self.state();ids=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.assertEqual(old,load_environment(self.scene).data['fences'][fid]);self.health()
        finally:cancel_all()
    def test_shared_cancel_failures_exact_raw_resources(self):FenceIntegrationTests.test_fence_cancel_and_phase_failures_exact_raw_resources(self)
    def test_shared_actual_edit_locks_unknown_stale(self):FenceIntegrationTests.test_fence_actual_edit_locks_unknown_attachments_and_stale_preview(self)
    def test_shared_silent_partial_detected_rollback(self):FenceIntegrationTests.test_fence_silent_partial_result_detected_and_restored(self)
    def test_shared_two_seams_one_mesh_each_and_preserved_neighbor(self):
        self.fixture();s=self.scene.bc_environment;old={o.as_pointer():facts(o) for o in self.scene.objects};p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);f=p['report']['fence_id'];s.fence_shared_id='';s.fence_parcel_id=self.pids[1];s.fence_shared_parcel_id=self.pids[2]
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);e=load_environment(self.scene);self.assertEqual(2,len(e.data['fences']));self.health()
        for o in self.scene.objects:
            if o.as_pointer() in old:self.assertEqual(old[o.as_pointer()],facts(o))
        plan=load_environment_plan(self.scene);keys=[]
        for entry in plan.components:
            if entry.component['semantic'].startswith('fence:'):
                objects=[o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id];self.assertEqual(1,len(objects));o=objects[0];keys.append(digest([list(map(list,o.matrix_world)),[list(v.co) for v in o.data.vertices],[list(p.vertices) for p in o.data.polygons]]))
        self.assertEqual(len(keys),len(set(keys)))
        from building_creator.blender.shared_fence_runtime import load
        s.fence_shared_id=f;load(self.scene);s.fence_height=1.5;s.fence_kit='WOOD';q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.assertEqual(e.data['fences'][p2:=next(k for k in e.data['fences'] if k!=f)],load_environment(self.scene).data['fences'][p2]);self.health()
    def test_shared_other_side_native_lock_noop_and_late_attachment(self):
        self.fixture();s=self.scene.bc_environment;pid=self.pids[1];plan=load_environment_plan(self.scene);cid=next(e.component_id for e in plan.components if e.component['semantic']=='parcel:'+pid);o=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid)
        for flag in ('bc_locked','bc_detached'):
            o[flag]=True;p=proposal(self.scene);self.assertTrue(p['blocked'],p['report']);del o[flag]
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);s.fence_shared_id=p['report']['fence_id'];s.fence_action='EDIT'
        # Exact no-op still protects native attachments on target parts.
        cid=p['report']['changed_components'][0];o=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid)
        o['future_attachment']={'keep':[1]};self.assertTrue(proposal(self.scene)['blocked']);del o['future_attachment']
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);o['late']=[1,2]
        with self.assertRaises(ValueError):q['validate']()
        del o['late'];self.health()

    def test_shared_omit_restore_remove_actual_ids(self):
        self.fixture();p=proposal(self.scene);self.publish(p);fid=p['report']['fence_id'];s=self.scene.bc_environment;s.fence_action='EDIT';s.fence_omitted=True
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.assertFalse([e for e in load_environment_plan(self.scene).components if e.component['semantic'].startswith('fence:'+fid+':')]);self.health()
        s.fence_omitted=False;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.assertEqual(p['report']['changed_components'],q['report']['changed_components']);self.publish(q);self.health()
        s.fence_action='REMOVE';q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.assertNotIn(fid,load_environment(self.scene).data['fences']);self.health()
