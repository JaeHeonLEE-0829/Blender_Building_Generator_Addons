"""Real parcel topology through existing transactions and routed fence identities."""
from copy import deepcopy
from threading import Event
from unittest.mock import patch
import bpy
from test_fences import FenceIntegrationTests
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.parcel_runtime import proposal
from building_creator.core.fence_topology import semantic

class FenceTopologyNative(FenceIntegrationTests):
    def test_paired_user_end_asset_clips_uv_and_preserves_atomic_recovery(self):
        from building_creator.core.fence_seams import joins
        from building_creator.core.fences import layout
        from building_creator.core.fence_asset_seams import pair
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.application.commands.material_resources import ASSET_KEY
        from building_creator.blender.material_resources import capture
        from building_creator.core.values import canonical_json
        from building_creator.operators.fences import _drafts,cancel_all
        self.prepare();self.publish(proposal(self.scene));env=load_environment(self.scene)
        fence=next(f for f in env.data['fences'].values() if joins(f));part=next(p for p in layout(env.data,fence) if p.get('seam_point_id'))
        value,_=asset_fixture(part['length'],'END');asset=deepcopy(value['asset']);mesh=deepcopy(value['realization'])
        material=bpy.data.materials.new('Paired seam asset original');material.use_nodes=True;shader=capture(material)
        mesh['material_resources']={'body':shader['sha256']};mesh['uv_maps']={'OriginalUV':[[[float(j),float(i)] for j in range(len(face))] for i,face in enumerate(mesh['faces'])]};mesh['uv_active']='OriginalUV';mesh['uv_render']='OriginalUV'
        mesh['edges']=[list(e) for e in sorted({tuple(sorted((a,b))) for face in mesh['faces'] for a,b in zip(face,face[1:]+face[:1])})]
        mesh['attributes']=[{'name':'author_weight','type':'FLOAT','domain':'POINT','field':'value','values':[v[0] for v in mesh['vertices']]}]
        asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh)
        text=bpy.data.texts.new('Paired seam registered asset');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset));source=text.as_string()
        s=self.scene.bc_environment;s.fence_parcel_id=fence['parcel_id'];s.fence_asset_panel_id=part['part_id'];s.fence_seam_asset_pair=True;s.fence_shared=False;s.fence_shared_confirm_ids='[]'
        self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version'];members=pair(env.data,fence['fence_id'],part['part_id'])
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_INSPECT'))
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
            for f,p in members:self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence_joint_confirm(parcel_id=f['parcel_id']))
            before=self.state();ids=inventory()
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'));q=_drafts[self.scene.as_pointer()];self.assertFalse(q['blocked'],q['report'])
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'));q=_drafts[self.scene.as_pointer()]
            persist=EnvironmentAdapter.persist
            def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('paired seam asset rollback')
            with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(Exception,'paired seam asset rollback'):self.publish(q)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'));self.health()
            from building_creator.core.fence_assets import KEY
            after=load_environment(self.scene)
            for f,p in members:
                saved=after.data['fences'][f['fence_id']]['extensions'][KEY];self.assertEqual('1.9.0',saved['version']);self.assertIn(p['part_id'],saved['panels'])
                entry=next(v for v in load_environment_plan(self.scene).components if v.geometry_value('fence_part')==p['part_id']);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
                self.assertIsNotNone(obj.data.uv_layers.get('OriginalUV'));self.assertIsNotNone(obj.data.attributes.get('author_weight'))
            self.assertEqual(source,text.as_string());self.assertEqual(shader,capture(material))
            import os,json
            from pathlib import Path
            sample=os.environ.get('BC_TEST_PAIRED_SEAM_SAMPLE')
            if sample:
                path=Path(sample);path.parent.mkdir(parents=True,exist_ok=True)
                path.with_suffix('.json').write_text(json.dumps({'scene':self.scene.name,'raw':self.state(),'parts':[(f['fence_id'],p['part_id']) for f,p in members]},ensure_ascii=False),encoding='utf8')
                bpy.ops.wm.save_as_mainfile(filepath=str(path),copy=True,check_existing=False)
        finally:cancel_all()

    def test_joint_cut_fence_edit_real_preview_cancel_and_commit(self):
        import json
        from building_creator.core.fence_seams import joins
        from building_creator.core.fences import ordered_edges,layout
        from building_creator.blender.fence_runtime import proposal as fence_proposal
        from building_creator.operators.fences import cancel_all
        self.prepare();self.publish(proposal(self.scene));env=load_environment(self.scene)
        fence=next(f for f in env.data['fences'].values() if joins(f));join=next(iter(joins(fence).values()))
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.application.commands.fence_asset_replace import propose as replace_asset
        from building_creator.application.commands.village_assets import record
        from building_creator.application.commands.material_resources import ASSET_KEY
        from building_creator.blender.material_resources import capture
        part=next(v for v in layout(env.data,fence) if v['role']=='PANEL' and v['edge_id']!=join['edge_id'] and v.get('boundary_clips'))
        value,_=asset_fixture(part['length']);asset=deepcopy(value['asset']);mesh=deepcopy(value['realization'])
        material=bpy.data.materials.new('Joint edit original material');material.use_nodes=True;shader=capture(material)
        mesh['material_resources']={'body':shader['sha256']};asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh)
        copied=record(asset,mesh);q=replace_asset(env,load_city(self.scene),fence['fence_id'],part['part_id'],copied);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        env=load_environment(self.scene);fence=env.data['fences'][fence['fence_id']]
        s=self.scene.bc_environment;s.fence_parcel_id=fence['parcel_id'];s.fence_shared=False;s.fence_seam_joint=True
        s.fence_action='EDIT';s.fence_gate='KEEP';s.fence_omitted=False;s.fence_height=1.5
        s.fence_edge=next(i for i,(eid,_) in enumerate(ordered_edges(env.data['parcels'][fence['parcel_id']],fence)) if eid==join['edge_id'])
        ids=sorted({fence['parcel_id'],env.data['fences'][join['other_fence_id']]['parcel_id']});s.fence_shared_confirm_ids='[]'
        before=self.state();resources=inventory()
        with self.assertRaisesRegex(ValueError,'모든 접합'):fence_proposal(self.scene)
        for pid in ids:self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence_joint_confirm(parcel_id=pid))
        self.assertEqual(ids,json.loads(s.fence_shared_confirm_ids))
        try:
            candidate=fence_proposal(self.scene);self.assertFalse(candidate['blocked'],candidate['report'])
            persist=EnvironmentAdapter.persist
            def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('joint seam persistence failure')
            with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(Exception,'joint seam persistence failure'):self.publish(candidate)
            self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'))
            self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            after=load_environment(self.scene)
            self.assertEqual(set(env.data['fences']),set(after.data['fences']))
            self.assertEqual(1.5,after.data['fences'][fence['fence_id']]['edges'][join['edge_id']]['height'])
            self.assertEqual(1.5,after.data['fences'][join['other_fence_id']]['edges'][join['other_edge_id']]['height'])
            from building_creator.core.fence_assets import KEY
            self.assertEqual(copied,after.data['fences'][fence['fence_id']]['extensions'][KEY]['panels'][part['part_id']]);self.assertEqual(shader,capture(material))
            self.health()
        finally:cancel_all()

    def test_merge_real_independent_fences_keeps_one_realization_and_source_namespace(self):
        from test_shared_fences_native import SharedFenceIntegrationTests
        from building_creator.blender.fence_runtime import proposal as fence
        SharedFenceIntegrationTests.fixture(self);s=self.scene.bc_environment;s.fence_shared=False;s.fence_gate='NONE'
        for pid,active in ((self.pids[0],(0,2,3)),(self.pids[1],(0,2))):
            s.fence_parcel_id=pid;s.fence_action='CREATE';s.fence_gate='NONE';s.fence_omitted=True;q=fence(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q)
            s.fence_action='EDIT';s.fence_scope='EDGE';s.fence_gate='KEEP';s.fence_omitted=False
            for edge in active:
                s.fence_edge=edge;q=fence(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        e=load_environment(self.scene);before=deepcopy(e.data['fences']);s.parcel_selection_id=self.pids[0];s.parcel_merge_selection_id=self.pids[1];s.region_selection_id=e.data['parcels'][self.pids[0]]['region_id'];s.parcel_operation='MERGE'
        p=proposal(self.scene);self.publish(p);self.health();e=load_environment(self.scene);self.assertEqual(1,len(e.data['fences']))
        f=next(iter(e.data['fences'].values()));parts=__import__('building_creator.core.fences',fromlist=['layout']).layout(e.data,f)
        for part in parts:
            entry=next(x for x in load_environment_plan(self.scene).components if x.component['semantic']==semantic(f,part))
            self.assertEqual(1,sum(o.get('bc_environment_component')==entry.component_id for o in self.scene.objects))
        self.assertEqual(set(before),set(e.data['extensions']['org.buildingcreator.fence_topology']['namespaces']))

    def prepare(self):
        pid,sid=self.fixture();from building_creator.blender.fence_runtime import proposal as fence
        p=fence(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p)
        e=load_environment(self.scene);s=self.scene.bc_environment;s.region_selection_id=e.data['parcels'][pid]['region_id'];s.parcel_selection_id=pid;s.parcel_operation='SPLIT'
        s.parcel_cut_edge_a=2;s.parcel_cut_edge_b=4;s.parcel_cut_t_a=.78125;s.parcel_cut_t_b=.21875
        return pid,sid

    def test_split_gate_reference_and_unchanged_mesh_IDs_then_routed_edit_remove(self):
        pid,sid=self.prepare();e=load_environment(self.scene);original=deepcopy(e.data['sites'][sid]);old=load_environment_plan(self.scene)
        pointers={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component')}
        p=proposal(self.scene);change=p['report'][0]['attachment_changes'];self.publish(p);self.health();d=load_environment(self.scene)
        self.assertEqual(original,d.data['sites'][sid]);self.assertEqual(2,len(d.data['fences']))
        self.assertTrue(any(v['retained_exact_geometry'] for v in change['parts']))
        for row in change['parts']:
            if not row['retained_exact_geometry']:continue
            entry=next(e for e in old.components if e.component['semantic']==row['semantic']);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
            self.assertEqual(pointers[entry.component_id],obj.data.as_pointer())
        child=next(f for f in d.data['fences'].values() if f['parcel_id']!=pid);s=self.scene.bc_environment;s.fence_parcel_id=child['parcel_id'];s.fence_shared=False;s.fence_action='EDIT';s.fence_scope='EDGE';s.fence_edge=0;s.fence_gate='KEEP';s.fence_height=1.4
        from building_creator.blender.fence_runtime import proposal as fence
        q=fence(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health()
        s.fence_action='REMOVE';q=fence(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health()

    def test_topology_fault_cancel_and_persist_restore_exact_raw_and_all_resources(self):
        self.prepare();p=proposal(self.scene);before=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects}
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Topology attachment fault '+phase)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        apply=EnvironmentAdapter.apply;stop=Event()
        def changed(adapter,change,context):
            result=apply(adapter,change,context);stop.set();return result
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        persist=EnvironmentAdapter.persist
        def broken(adapter,*args):persist(adapter,*args);raise RuntimeError('After attachment persistence')
        with patch.object(EnvironmentAdapter,'persist',broken),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()

    def test_real_fence_locks_children_unknown_mesh_edits_and_stale_inputs_block(self):
        self.prepare();e=load_environment(self.scene);obj=next(o for o in self.scene.objects if o.get('bc_environment_component') and any(x.component_id==o['bc_environment_component'] and x.component['semantic'].startswith('fence:') for x in load_environment_plan(self.scene).components))
        raw=self.state()
        for flag in ('bc_locked','bc_detached','user_attachment'):
            obj[flag]=True
            with self.assertRaises(ValueError):proposal(self.scene)
            del obj[flag];self.assertEqual(raw,self.state())
        child=bpy.data.objects.new('Explicit protected fence child',None);self.scene.collection.objects.link(child);child.parent=obj
        with self.assertRaises(ValueError):proposal(self.scene)
        bpy.data.objects.remove(child)
        old=obj.data.vertices[0].co.x;obj.data.vertices[0].co.x+=.0001
        with self.assertRaises(ValueError):proposal(self.scene)
        obj.data.vertices[0].co.x=old
        p=proposal(self.scene);self.scene.bc_environment.parcel_cut_t_a=.7
        with self.assertRaisesRegex(ValueError,'미리보기'):p['validate']()
