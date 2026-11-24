"""Native fence attachments, full reconciliation and exact failure recovery."""
import bpy,unittest,math
from threading import Event
from unittest.mock import patch
from test_ground_modes import GroundModesIntegrationTests,inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.fence_runtime import proposal
from building_creator.validation.reconciliation import reconcile
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.application.commands.village import group_existing
from building_creator.core.city import CityDocument
from building_creator.core.values import new_id
from building_creator.generators.environment import hillside

class FenceIntegrationTests(GroundModesIntegrationTests):
    def test_village_delete_retains_fence_archive_and_recovers_same_id(self):
        import tempfile
        from pathlib import Path
        from copy import deepcopy
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.application.commands.fence_asset_replace import propose as replace_asset
        from building_creator.application.commands.village_assets import record
        from building_creator.application.commands.material_resources import ASSET_KEY
        from building_creator.blender.material_resources import capture as capture_material
        from building_creator.application.commands.village import capture,remove
        from building_creator.blender.persistence import villages
        from building_creator.core.fence_archive import KEY
        from building_creator.application.commands.village_retired_history import KEY as HISTORY
        from building_creator.operators.village import cancel_all as cancel_village
        from building_creator.operators.fences import cancel_all as cancel_fences
        self.fixture();q=proposal(self.scene);self.assertFalse(q['blocked']);self.publish(q);fid=q['report']['fence_id']
        part=next(x for x in q['report']['parts'] if x['role']=='PANEL');value,_=asset_fixture(part['length']);asset=deepcopy(value['asset']);mesh=deepcopy(value['realization'])
        material=bpy.data.materials.new('retained village fence material');material.use_nodes=True;shader=capture_material(material)
        mesh['material_resources']={'body':shader['sha256']};asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh)
        q=replace_asset(load_environment(self.scene),load_city(self.scene),fid,part['part_id'],record(asset,mesh));self.assertFalse(q['blocked']);self.publish(q)
        old=deepcopy(load_environment(self.scene).data['fences'][fid]);vid=old['owner_id'];self.scene.bc_environment.fence_action='REMOVE'
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);env=load_environment(self.scene);city=load_city(self.scene)
        bundle=capture(env,city,vid,{});before=self.state();ids=inventory()
        with tempfile.TemporaryDirectory() as tmp,patch('building_creator.blender.thumbnail_jobs.village'):
            path=villages.write(Path(tmp)/'retired-fence.bcvillage.json',bundle)
            try:
                with self.assertRaises(ValueError):remove(env,city,vid,True)
                desired,town,_=remove(env,city,vid,True,retain_retired=True)
                persist=EnvironmentAdapter.persist
                def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('retained village persist failure')
                with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(Exception,'retained village persist failure'):self.publish({'environment':desired,'city':town})
                self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,retain_retired=True))
                deleted=load_environment(self.scene);self.assertIn(vid,deleted.data['extensions'][HISTORY]['villages'])
                deleted_raw=self.state();deleted_ids=inventory()
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(deleted_raw,self.state());self.assertEqual(deleted_ids,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)));self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                env=load_environment(self.scene);self.assertEqual(old,env.data['villages'][vid]['extensions'][KEY]['fences'][fid])
                self.scene.bc_environment.fence_action='RESTORE';self.scene.bc_environment.fence_retired_id=fid
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
                self.assertEqual(old,load_environment(self.scene).data['fences'][fid])
            finally:cancel_village();cancel_fences()

    def test_village_backup_review_is_observational(self):
        import tempfile
        from pathlib import Path
        from building_creator.application.commands.village import capture
        from building_creator.core.values import canonical_json
        from building_creator.operators.village import _backup_reviews,cancel_all
        self.fixture();env=load_environment(self.scene);city=load_city(self.scene);vid=env.data['parcels'][self.scene.bc_environment.fence_parcel_id]['owner_id'];before=self.state();ids=inventory()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'village.bcvillage.json';path.write_text(canonical_json(capture(env,city,vid,{})),encoding='utf8')
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village_backup_review(filepath=str(path),village_id=vid))
                r=_backup_reviews[self.scene.as_pointer()]['result'];self.assertTrue(r['documents_equal']);self.assertFalse(r['deletion_authorized'])
                self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            finally:cancel_all()
    def test_fence_retirement_preserves_exact_snapshot_and_cancel(self):
        from copy import deepcopy
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.application.commands.village_assets import record
        from building_creator.application.commands.material_resources import ASSET_KEY
        from building_creator.blender.material_resources import capture
        from building_creator.core.fence_archive import KEY
        from building_creator.operators.fences import cancel_all
        self.fixture();q=proposal(self.scene);self.assertFalse(q['blocked']);self.publish(q);fid=q['report']['fence_id']
        part=next(x for x in q['report']['parts'] if x['role']=='PANEL');value,_=asset_fixture(part['length'])
        asset=deepcopy(value['asset']);mesh=deepcopy(value['realization']);material=bpy.data.materials.new('retired fence material');material.use_nodes=True;shader=capture(material)
        mesh['material_resources']={'body':shader['sha256']};asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);value=record(asset,mesh)
        q=propose(load_environment(self.scene),load_city(self.scene),fid,part['part_id'],value);self.publish(q)
        old=deepcopy(load_environment(self.scene).data['fences'][fid]);self.scene.bc_environment.fence_action='REMOVE';before=self.state();ids=inventory()
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);env=load_environment(self.scene)
            self.assertNotIn(fid,env.data['fences']);self.assertEqual(old,env.data['villages'][old['owner_id']]['extensions'][KEY]['fences'][fid]);self.health()
            from building_creator.application.commands.village import capture as village_capture,merge
            bundle=village_capture(env,load_city(self.scene),old['owner_id'],{});combined,newcity,_,owner=merge(env,load_city(self.scene),bundle,[150,0,0]);self.publish({'environment':combined,'city':newcity});self.health()
            copied=load_environment(self.scene).data['villages'][owner]['extensions'][KEY]['fences'];newfid,newf=next(iter(copied.items()));self.assertNotEqual(fid,newfid)
            self.assertEqual(value,next(iter(newf['extensions']['org.buildingcreator.fence_panel_assets']['panels'].values())))
            from building_creator.application.commands.fences import restore as restore_fence
            recovered=restore_fence(load_environment(self.scene),load_city(self.scene),newf['parcel_id'],newfid);self.assertFalse(recovered['blocked'],recovered['report']['reasons']);self.publish(recovered);self.health()
            self.scene.bc_environment.fence_action='RESTORE';self.scene.bc_environment.fence_retired_id=fid;before=self.state();ids=inventory()
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);env=load_environment(self.scene)
            self.assertEqual(old,env.data['fences'][fid]);self.assertNotIn(KEY,env.data['villages'][old['owner_id']]['extensions']);self.health()
        finally:cancel_all()
    def test_fence_archive_restore_preview_and_stale_file(self):
        import tempfile
        from pathlib import Path
        from copy import deepcopy
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.application.commands.village_assets import record
        from building_creator.application.commands.material_resources import ASSET_KEY
        from building_creator.blender.material_resources import capture
        from building_creator.operators.fences import _drafts,cancel_all
        from building_creator.core.fence_assets import KEY
        self.fixture();q=proposal(self.scene);self.assertFalse(q['blocked']);self.publish(q);fid=q['report']['fence_id']
        part=next(x for x in q['report']['parts'] if x['role']=='PANEL');value,_=asset_fixture(part['length'])
        asset=deepcopy(value['asset']);mesh=deepcopy(value['realization']);material=bpy.data.materials.new('archive restore material');material.use_nodes=True;shader=capture(material)
        mesh['material_resources']={'body':shader['sha256']};asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);value=record(asset,mesh)
        q=propose(load_environment(self.scene),load_city(self.scene),fid,part['part_id'],value);self.publish(q)
        s=self.scene.bc_environment;s.fence_asset_panel_id=part['part_id']
        try:
            with tempfile.TemporaryDirectory() as tmp:
                target=Path(tmp)/'restore.json';self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence_export_assets(filepath=str(target)));data=target.read_bytes()
                q=propose(load_environment(self.scene),load_city(self.scene),fid,part['part_id'],None);self.publish(q)
                before=self.state();ids=inventory();s.fence_archive_path=str(target)
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_INSPECT'))
                s.fence_archive_asset_id=asset['asset_id']+'@'+asset['version']
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_PREVIEW'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_PREVIEW'));draft=_drafts[self.scene.as_pointer()]
                target.write_bytes(data+b' ')
                with self.assertRaisesRegex(ValueError,'변경'):draft['validate']()
                self.assertEqual(before,self.state());target.write_bytes(data)
                self.publish(draft);cancel_all()
                self.assertEqual(value,load_environment(self.scene).data['fences'][fid]['extensions'][KEY]['panels'][part['part_id']]);self.health()
        finally:cancel_all()
    def test_fence_asset_export_preserves_source_and_existing_file(self):
        import json,tempfile
        from pathlib import Path
        from test_fence_asset_candidates import fixture as asset_fixture
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.application.commands.fence_asset_export import validate
        self.fixture();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q)
        from copy import deepcopy
        from building_creator.blender.material_resources import capture
        from building_creator.application.commands.material_resources import ASSET_KEY
        from building_creator.application.commands.village_assets import record
        part=next(x for x in q['report']['parts'] if x['role']=='PANEL');value,_=asset_fixture(part['length'])
        asset=deepcopy(value['asset']);mesh=deepcopy(value['realization']);material=bpy.data.materials.new('archive actual material');material.use_nodes=True;shader=capture(material)
        mesh['material_resources']={'body':shader['sha256']};asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);value=record(asset,mesh)
        q=propose(load_environment(self.scene),load_city(self.scene),q['report']['fence_id'],part['part_id'],value)
        self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q)
        before=self.state();ids=inventory()
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'fence-assets.json'
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence_export_assets(filepath=str(target)))
            data=target.read_bytes();archive=validate(json.loads(data));self.assertEqual(part['part_id'],next(iter(archive['payload']['binding']['panels'])))
            try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.fence_export_assets(filepath=str(target)))
            except RuntimeError as exc:self.assertIn('덮어쓰지',str(exc))
            self.assertEqual(data,target.read_bytes())
            s=self.scene.bc_environment;other=next(x for x in q['report']['parts'] if x['role']=='PANEL' and x['part_id']!=part['part_id'] and abs(x['length']-part['length'])<1e-6)
            s.fence_asset_panel_id=other['part_id'];s.fence_archive_path=str(target);s.fence_archive_other=True
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_LIST'))
            s.fence_archive_source_part=part['part_id']
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_INSPECT'))
            s.fence_archive_asset_id=asset['asset_id']+'@'+asset['version']
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            from building_creator.core.fence_assets import KEY
            self.assertEqual(value,load_environment(self.scene).data['fences'][q['report']['fence_id']]['extensions'][KEY]['panels'][other['part_id']])
            self.health()
            self.assertEqual(data,target.read_bytes())
            # Import a second independent village and use the original file on
            # its different fence and different source/target part IDs.
            from building_creator.application.commands.village import capture as capture_village,merge
            from building_creator.core.fences import layout
            env=load_environment(self.scene);owner=env.data['fences'][q['report']['fence_id']]['owner_id']
            bundle=capture_village(env,load_city(self.scene),owner,{})
            combined,city,_,other_owner=merge(env,load_city(self.scene),bundle,[150,0,0])
            self.publish({'environment':combined,'city':city});self.health()
            env=load_environment(self.scene);newfid=next(k for k,v in env.data['fences'].items() if v['owner_id']==other_owner)
            newf=env.data['fences'][newfid];newpart=next(x for x in layout(env.data,newf) if x['role']=='PANEL' and abs(x['length']-part['length'])<1e-6)
            reset=propose(env,load_city(self.scene),newfid,newpart['part_id'],None)
            self.assertFalse(reset['blocked'],reset['report']['reasons']);self.publish(reset)
            s.fence_parcel_id=newf['parcel_id'];s.fence_asset_panel_id=newpart['part_id'];s.fence_archive_other=False
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.fence(action='ARCHIVE_INSPECT'))
            s.fence_archive_other=True;s.fence_archive_source_part=part['part_id']
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_INSPECT'))
            from building_creator.operators.fences import _archive_candidates
            observed=_archive_candidates[self.scene.as_pointer()]
            self.assertTrue(observed['allow_other']);self.assertEqual(part['part_id'],observed['source_part_id']);self.assertEqual(newfid,observed['target']['fence_id'])
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ARCHIVE_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            self.assertEqual(value,load_environment(self.scene).data['fences'][newfid]['extensions'][KEY]['panels'][newpart['part_id']])
            self.assertEqual(data,target.read_bytes());self.health()
    def test_user_oblique_corner_asset_transaction(self):
        from copy import deepcopy
        import importlib.util
        spec=importlib.util.spec_from_file_location('parcel_unit_fixture',str(__import__('pathlib').Path(__file__).resolve().parents[1]/'unit'/'test_parcels.py'));module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        scene_fixture,create=module.fixture,module.create
        from test_assets_sdk import asset_document
        from building_creator.assets.spatial import template
        from building_creator.generators.geometry import box,combine
        from building_creator.core.values import canonical_json
        from building_creator.core.fence_assets import KEY,corner_context
        from building_creator.blender.material_resources import capture
        from building_creator.application.commands.material_resources import ASSET_KEY,CAPABILITY
        from building_creator.operators.fences import cancel_all
        e,c,r,g,v=scene_fixture();e,c,pid=create(e,c,r,[[-16,-12],[4,-12],[8,12],[-16,12]],'POLYGON')
        self.publish({'environment':e,'city':c});s=self.scene.bc_environment;s.fence_parcel_id=pid;s.fence_gate='NONE'
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q)
        parts=q['report']['parts'];part=next(p for p in parts if p['role']=='CORNER' and abs(corner_context(p,parts)['incoming_direction'][0])>.01);ctx=corner_context(part,parts)
        length=part['length'];height=part['height'];asset=asset_document('oblique-corner');asset['semantic']='BOUNDARY.CORNER';shape=template(asset['asset_id'],asset['semantic'],[length,.16,height])
        asset.update(anchors=shape['anchors'],ports=shape['ports'],clearance=shape['clearance']);asset['compatibility']['size_range']=shape['size_range'];asset['compatibility']['required_capabilities']=[CAPABILITY]
        asset['ports'][0]['transform']['position']=ctx['incoming_position'];asset['ports'][0]['direction']=ctx['incoming_direction']
        material=bpy.data.materials.new('oblique corner source');material.use_nodes=True;shader=capture(material)
        mesh=combine([box((length,.16,height),(length/2,0,height/2),'body')]);mesh['kind']='MESH';mesh['material_resources']={'body':shader['sha256']}
        asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={shader['sha256']:shader}
        text=bpy.data.texts.new('oblique corner asset');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset));raw=text.as_string()
        s.fence_asset_panel_id=part['part_id'];self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version'];before=self.state()
        from building_creator.operators.fences import _corner_info
        ids=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CORNER_INFO'));info=_corner_info[self.scene.as_pointer()]
        self.assertEqual(ctx['incoming_position'],info['incoming_position']);self.assertEqual(ctx['incoming_direction'],info['incoming_direction']);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_INSPECT'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
            from building_creator.operators.fences import _drafts
            self.publish(_drafts[self.scene.as_pointer()]);cancel_all()
            fence=load_environment(self.scene).data['fences'][q['report']['fence_id']]
            self.assertEqual('1.6.0',fence['extensions'][KEY]['version']);self.assertIn(part['part_id'],fence['extensions'][KEY]['panels'])
            self.assertEqual(raw,text.as_string());self.assertEqual(shader,capture(material));self.health()
        finally:cancel_all()
    def test_user_gate_asset_actual_open_and_closed(self):
        from test_gate_asset_motion import fixture as gate_asset
        from building_creator.core.values import canonical_json
        from building_creator.operators.fences import cancel_all
        from building_creator.core.fence_assets import KEY
        from building_creator.blender.material_resources import capture
        from building_creator.application.commands.material_resources import ASSET_KEY
        from building_creator.application.commands.village_assets import record
        from copy import deepcopy
        for index,kind in enumerate(('SWING','SLIDE')):
            if index:self.tearDown();self.setUp()
            self.fixture(gate=kind);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q)
            part=next(v for v in q['report']['parts'] if v['role']==kind);value=gate_asset(kind);asset=deepcopy(value['asset']);mesh=deepcopy(value['realization']);material=bpy.data.materials.new('Gate material '+kind);material.use_nodes=True;shader=capture(material);mesh['material_resources']={'body':shader['sha256']};asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);value=record(asset,mesh);text=bpy.data.texts.new('User '+kind+' gate');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset));raw=text.as_string()
            s=self.scene.bc_environment;s.fence_asset_panel_id=part['part_id'];self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version']
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_INSPECT'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
                f=load_environment(self.scene).data['fences'][q['report']['fence_id']];self.assertEqual(value,f['extensions'][KEY]['panels'][part['part_id']]);self.health()
                opened=next(e for e in load_environment_plan(self.scene).components if e.geometry_value('fence_part')==part['part_id']).payload['geometry']['vertices']
                s.fence_action='EDIT';s.fence_gate=kind;s.fence_opened=False
                closed=proposal(self.scene);self.assertFalse(closed['blocked'],closed['report']['reasons']);self.publish(closed);self.health()
                closed_vertices=next(e for e in load_environment_plan(self.scene).components if e.geometry_value('fence_part')==part['part_id']).payload['geometry']['vertices']
                self.assertNotEqual(opened,closed_vertices);self.assertEqual(raw,text.as_string())
            finally:cancel_all()
    def test_user_panel_inspection_is_observational(self):
        from copy import deepcopy
        from test_assets_sdk import asset_document
        from building_creator.assets.spatial import template
        from building_creator.generators.geometry import box,combine
        from building_creator.core.values import canonical_json
        from building_creator.blender.material_resources import capture
        from building_creator.application.commands.material_resources import ASSET_KEY,CAPABILITY
        from building_creator.operators.fences import _asset_candidates,cancel_all
        self.fixture();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p)
        part=next(v for v in p['report']['parts'] if v['role']=='PANEL');length=part['length'];height=part['height']
        asset=asset_document('panel-source');asset['semantic']='BOUNDARY.PANEL';shape=template(asset['asset_id'],asset['semantic'],[length,.16,height])
        asset.update(anchors=shape['anchors'],ports=shape['ports'],clearance=shape['clearance']);asset['compatibility']['size_range']=shape['size_range'];asset['compatibility']['required_capabilities']=[CAPABILITY]
        material=bpy.data.materials.new('panel source');material.use_nodes=True;shader=capture(material)
        mesh=combine([box((length,.16,height),(length/2,0,height/2),'body')]);mesh['kind']='MESH';mesh['material_resources']={'body':shader['sha256']}
        asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={shader['sha256']:shader}
        text=bpy.data.texts.new('panel asset');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset));raw=text.as_string()
        s=self.scene.bc_environment;s.fence_asset_panel_id=part['part_id'];self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version'];before=self.state();objects={o.as_pointer():facts(o) for o in self.scene.objects}
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_INSPECT'))
            candidate=_asset_candidates[self.scene.as_pointer()];self.assertEqual(part['part_id'],candidate['result']['part_id'])
            self.assertEqual(before,self.state());self.assertEqual(objects,{o.as_pointer():facts(o) for o in self.scene.objects});self.assertEqual(raw,text.as_string());self.assertEqual(shader,capture(material))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
            from building_creator.operators.fences import _drafts
            draft=_drafts[self.scene.as_pointer()];self.assertFalse(draft['blocked'],draft['report']['reasons']);self.assertEqual(before,self.state())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
            draft=_drafts[self.scene.as_pointer()];ids=inventory();persist=EnvironmentAdapter.persist
            def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('injected panel replacement failure')
            with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(Exception,'injected panel replacement failure'):self.publish(draft)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            from building_creator.core.fence_assets import KEY
            env=load_environment(self.scene);self.assertEqual(candidate['result']['record'],env.data['fences'][p['report']['fence_id']]['extensions'][KEY]['panels'][part['part_id']])
            entry=next(e for e in load_environment_plan(self.scene).components if e.geometry_value('fence_part')==part['part_id']);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
            self.assertTrue(obj.get('bc_boundary_asset_copy'));self.assertEqual(raw,text.as_string());self.assertEqual(shader,capture(material));self.health()
            x=obj.data.vertices[0].co.x;obj.data.vertices[0].co.x+=.05;s.fence_action='EDIT';self.assertTrue(proposal(self.scene)['blocked']);obj.data.vertices[0].co.x=x
            from building_creator.application.commands.village import capture as capture_village,merge
            owner=env.data['fences'][p['report']['fence_id']]['owner_id'];city=load_city(self.scene)
            bundle=capture_village(env,city,owner,{})
            combined,new_city,_,new_owner=merge(env,city,bundle,[150,0,0]);self.publish({'environment':combined,'city':new_city});self.health()
            copied=next(f for f in load_environment(self.scene).data['fences'].values() if f['owner_id']==new_owner)
            mapped_id,mapped_record=next(iter(copied['extensions'][KEY]['panels'].items()))
            self.assertNotEqual(part['part_id'],mapped_id);self.assertEqual(candidate['result']['record'],mapped_record)
            mapped=next(e for e in load_environment_plan(self.scene).components if e.geometry_value('fence_part')==mapped_id)
            self.assertTrue(next(o for o in self.scene.objects if o.get('bc_environment_component')==mapped.component_id).get('bc_boundary_asset_copy'))
            second=deepcopy(asset);second['asset_id']=new_id('ast');second['extensions']['vendor-note']={'preserve':True}
            text2=bpy.data.texts.new('second panel asset');text2['bc_role']='asset';text2['bc_asset_id']=second['asset_id'];text2.write(canonical_json(second))
            self.scene.bc_settings.asset_choice=second['asset_id']+'@'+second['version']
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_INSPECT'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            current=load_environment(self.scene).data['fences'][p['report']['fence_id']]['extensions'][KEY]
            self.assertEqual([candidate['result']['record']],current['history'][part['part_id']])
            before=self.state();self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_RESET_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_RESET_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            current=load_environment(self.scene).data['fences'][p['report']['fence_id']]['extensions'][KEY]
            self.assertNotIn(part['part_id'],current['panels']);self.assertEqual(2,len(current['history'][part['part_id']]));self.assertEqual(raw,text.as_string());self.health()
            s.fence_asset_history_id=asset['asset_id']+'@'+asset['version'];before=self.state()
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_HISTORY_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='CANCEL'));self.assertEqual(before,self.state())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_HISTORY_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            current=load_environment(self.scene).data['fences'][p['report']['fence_id']]['extensions'][KEY]
            self.assertEqual(candidate['result']['record'],current['panels'][part['part_id']]);self.assertEqual(2,len(current['history'][part['part_id']]));self.health()
            from building_creator.core.fences import layout
            for role in ('POST',):
                live=load_environment(self.scene);fence=live.data['fences'][p['report']['fence_id']]
                piece=next(x for x in layout(live.data,fence) if x['role']==role and max(fence['samples'][x['part_id']])-min(fence['samples'][x['part_id']])<=1e-4);length=piece['length'];height=piece['height']
                doc=asset_document('custom-'+role);doc['semantic']='BOUNDARY.'+role;shape=template(doc['asset_id'],doc['semantic'],[length,.16,height])
                doc.update(anchors=shape['anchors'],ports=shape['ports'],clearance=shape['clearance']);doc['compatibility']['size_range']=shape['size_range'];doc['compatibility']['required_capabilities']=[CAPABILITY]
                shape_mesh=combine([box((length,.16,height),(length/2,0,height/2),'body')]);shape_mesh['kind']='MESH';shape_mesh['material_resources']={'body':shader['sha256']}
                doc['extensions']['org.buildingcreator.geometry']=deepcopy(shape_mesh);doc['extensions'][ASSET_KEY]={shader['sha256']:shader}
                source=bpy.data.texts.new('user '+role);source['bc_role']='asset';source['bc_asset_id']=doc['asset_id'];source.write(canonical_json(doc))
                s.fence_asset_panel_id=piece['part_id'];self.scene.bc_settings.asset_choice=doc['asset_id']+'@'+doc['version']
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_INSPECT'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
                entry=next(x for x in load_environment_plan(self.scene).components if x.geometry_value('fence_part')==piece['part_id'])
                self.assertEqual(role,entry.geometry_value('boundary_role'));self.assertTrue(next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id).get('bc_boundary_asset_copy'))
            self.health()
            live=load_environment(self.scene);fence=live.data['fences'][p['report']['fence_id']]
            sloped=next(x for x in layout(live.data,fence) if x['role']=='PANEL' and max(fence['samples'][x['part_id']])-min(fence['samples'][x['part_id']])>1e-4 and x['part_id'] not in fence['extensions'][KEY]['panels'])
            length=sloped['length'];height=sloped['height'];doc=asset_document('slope-panel');doc['semantic']='BOUNDARY.PANEL';shape=template(doc['asset_id'],doc['semantic'],[length,.16,height])
            doc.update(anchors=shape['anchors'],ports=shape['ports'],clearance=shape['clearance']);doc['compatibility']['size_range']=shape['size_range'];doc['compatibility']['required_capabilities']=[CAPABILITY]
            mesh=combine([box((length,.16,height),(length/2,0,height/2),'body')]);mesh['kind']='MESH';mesh['material_resources']={'body':shader['sha256']};doc['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);doc['extensions'][ASSET_KEY]={shader['sha256']:shader}
            slope_text=bpy.data.texts.new('user slope panel');slope_text['bc_role']='asset';slope_text['bc_asset_id']=doc['asset_id'];slope_text.write(canonical_json(doc))
            s.fence_asset_panel_id=sloped['part_id'];self.scene.bc_settings.asset_choice=doc['asset_id']+'@'+doc['version']
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_INSPECT'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            value=load_environment(self.scene).data['fences'][p['report']['fence_id']]['extensions'][KEY]
            self.assertEqual('1.3.0',value['version']);self.assertEqual(sloped['mode'],value['modes'][sloped['part_id']]);self.health()
            from building_creator.core.fence_assets import corner_context
            live=load_environment(self.scene);fence=live.data['fences'][p['report']['fence_id']];parts=layout(live.data,fence)
            corner=next(x for x in parts if x['role']=='CORNER' and max(fence['samples'][x['part_id']])-min(fence['samples'][x['part_id']])<=1e-4)
            length,height=corner['length'],corner['height'];context=corner_context(corner,parts);doc=asset_document('corner-asset');doc['semantic']='BOUNDARY.CORNER';shape=template(doc['asset_id'],doc['semantic'],[length,.16,height])
            doc.update(anchors=shape['anchors'],ports=shape['ports'],clearance=shape['clearance']);doc['ports'][0]['transform']['position']=context['incoming_position'];doc['ports'][0]['direction']=context['incoming_direction'];doc['compatibility']['size_range']=shape['size_range'];doc['compatibility']['required_capabilities']=[CAPABILITY]
            mesh=combine([box((length,.16,height),(length/2,0,height/2),'body')]);mesh['kind']='MESH';mesh['material_resources']={'body':shader['sha256']};doc['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);doc['extensions'][ASSET_KEY]={shader['sha256']:shader}
            corner_text=bpy.data.texts.new('user corner');corner_text['bc_role']='asset';corner_text['bc_asset_id']=doc['asset_id'];corner_text.write(canonical_json(doc));s.fence_asset_panel_id=corner['part_id'];self.scene.bc_settings.asset_choice=doc['asset_id']+'@'+doc['version']
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_INSPECT'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='ASSET_PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
            entry=next(x for x in load_environment_plan(self.scene).components if x.geometry_value('fence_part')==corner['part_id']);self.assertEqual('CORNER',entry.geometry_value('boundary_role'));self.health()
        finally:cancel_all()
    def test_fence_legacy_unfrozen_real_scatter_collision_is_blocked(self):
        self.fixture();e=load_environment(self.scene);c=load_city(self.scene);pid=self.scene.bc_environment.fence_parcel_id;p=e.data['parcels'][pid];gid=p['ground_id']
        settings={'owner_id':p['owner_id'],'frame_id':p['frame_id'],'seed':41,'density':.45,'layout_version':2,'resource_version':4,'mix':[1,0,0,0],'exclusions':[]}
        e=e.edited(lambda d:d['vegetation'].__setitem__(gid,settings));self.publish({'environment':e,'city':c});self.assertNotIn('frozen_points',settings)
        raw=self.state();p=proposal(self.scene);self.assertTrue(p['blocked'],p['report']);self.assertTrue(any('실제 기존 식생' in v for v in p['report']['reasons']),p['report']);self.assertEqual(raw,self.state());self.health()
    def fixture(self,kit='CONCRETE',gate='SWING'):
        e=hillside(size=64,road=False);gid=next(iter(e.data['grounds']));e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][gid].update(slope=[0,0],amplitude=0)))
        e,c,v=group_existing(e,CityDocument(),'Fence A',pivot=[0,0,0]);r=next(iter(e.data['regions']));road=new_id('road');fid=e.data['grounds'][gid]['frame_id']
        e=e.edited(lambda d:d['roads'].__setitem__(road,{'ground_id':gid,'owner_id':v,'frame_id':fid,'points':[[-28,0,0],[28,0,0]],'width':4,'sidewalk':1,'blend':1}))
        e,c,rep=frontage(e,c,r,road,offset=8,width=16,depth=16,setback=2);self.assertFalse(rep[0]['reasons']);pid=rep[0]['parcel_id'];p=e.data['parcels'][pid];center=[sum(q[i] for q in p['polygon'])/4 for i in (0,1)];sid=new_id('site');front=p['extensions']['org.buildingcreator.road_frontage']['entry']
        site={k:p[k] for k in ('ground_id','owner_id','frame_id')};site.update(parcel_id=pid,polygon=[[center[0]+x,center[1]+y] for x,y in ((-3,-2),(3,-2),(3,2),(-3,2))],height=0,blend=1,access=[[*front['road_edge'],.15],[*center,0]])
        e=e.edited(lambda d:d['sites'].__setitem__(sid,site));self.publish({'environment':e,'city':c})
        s=self.scene.bc_environment;s.fence_parcel_id=pid;s.fence_site_id=sid;s.fence_gate=gate;s.fence_kit=kit
        return pid,sid
    def health(self):
        e=load_environment(self.scene);self.assertFalse(reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(e.building_id)))
    def test_fence_three_kits_actual_assets_and_edit_remove(self):
        for i,kit in enumerate(('CONCRETE','METAL','WOOD')):
            if i:self.tearDown();self.setUp()
            self.fixture(kit,'SLIDE' if i==1 else 'SWING');before=self.state();native={o.as_pointer():facts(o) for o in self.scene.objects};p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.health()
            for o in self.scene.objects:
                if o.as_pointer() in native:self.assertEqual(native[o.as_pointer()],facts(o))
            self.scene.bc_environment.fence_action='EDIT';self.scene.bc_environment.fence_height=1.4
            q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.assertEqual(p['report']['fence_id'],q['report']['fence_id']);self.publish(q);self.health()
            self.scene.bc_environment.fence_action='REMOVE';q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health();self.assertFalse(load_environment(self.scene).data['fences'])
    def test_fence_cancel_and_phase_failures_exact_raw_resources(self):
        self.fixture();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);before=self.state();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects}
        bpy.ops.building_creator.fence(action='PREVIEW');bpy.ops.building_creator.fence(action='CANCEL');self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Fence fault '+phase)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        apply=EnvironmentAdapter.apply
        for stop_at in (1,5,15):
            stop=Event();writes=[]
            def changed(adapter,change,context):
                result=apply(adapter,change,context);writes.append(change.component_id)
                if len(writes)==stop_at:stop.set()
                return result
            with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        persist=EnvironmentAdapter.persist
        def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Fence persistence fault')
        with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
    def test_fence_actual_edit_locks_unknown_attachments_and_stale_preview(self):
        self.fixture();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);s=self.scene.bc_environment;s.fence_action='EDIT';s.fence_height=1.4
        cid=p['report']['changed_components'][0];obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid)
        for k in ('bc_locked','bc_detached','future_attachment'):
            obj[k]=True;self.assertTrue(proposal(self.scene)['blocked']);del obj[k]
        x=obj.data.vertices[0].co.x;obj.data.vertices[0].co.x+=.05;self.assertTrue(proposal(self.scene)['blocked']);obj.data.vertices[0].co.x=x
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);s.fence_height=1.5
        with self.assertRaisesRegex(ValueError,'입력'):p['validate']()
        s.fence_height=1.4;p=proposal(self.scene);self.assertFalse(p['blocked'],p['report'])
        original=obj.matrix_world.copy();obj.matrix_world.translation.x+=1e-8
        with self.assertRaises(ValueError):p['validate']()
        obj.matrix_world=original
        obj['late_attachment']={'keep':[1]}
        with self.assertRaisesRegex(ValueError,'부착물'):p['validate']()
        del obj['late_attachment']
    def test_fence_silent_partial_result_detected_and_restored(self):
        self.fixture();p=proposal(self.scene);before=self.state();ids=inventory();apply=EnvironmentAdapter.apply
        def wrong(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('fence:'):
                o=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);o.data.vertices[0].co.z+=.1
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
