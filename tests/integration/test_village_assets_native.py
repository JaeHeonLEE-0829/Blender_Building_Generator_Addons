"""Actual native user sources -> copied Blueprint dependencies -> village import."""
import bpy,hashlib,json
from unittest.mock import patch
from test_village_bundles_native import VillageBundlesNative
from building_creator.blender import runtime,thumbnail_jobs,village_assets
from building_creator.blender.adapters.assets import registry,source_snapshots
from building_creator.blender.adapters.city import create_source,source_scene,load_city
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
from building_creator.application.services.building import BuildingService
from building_creator.blender.adapters.environment import load_environment,EnvironmentAdapter
from building_creator.blender.village_runtime import inventory,verify_capture
from building_creator.blender.persistence import villages
from building_creator.core.values import canonical_json
from building_creator.application.commands.village import capture,merge
from building_creator.application.commands.village_assets import KEY

class VillageAssetsNative(VillageBundlesNative):
    def source(self):
        from test_village import VillageTests
        from test_assets_sdk import asset_document
        case=VillageTests();case.setUp();e,c,owner=case.group();bp=case.bp;cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic'])
        mesh=bpy.data.meshes.new('Owned original asset mesh');mesh.from_pydata([(0,0,0),(1,0,0),(1,0,1),(0,0,1)],[],[(0,1,2,3)]);obj=bpy.data.objects.new('Owned original user window',mesh)
        asset=asset_document('portable-native');asset['semantic']=bp.to_dict()['components'][cid]['semantic'];asset['source']={'kind':'OBJECT','locator':'object://'+obj.name};asset['extensions']['vendor']={'opaque':bp.building_id};text=bpy.data.texts.new('Owned user asset metadata');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset));binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        bp=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}));source=create_source(bp.building_id);assets=registry()
        with runtime.MutationGuard():bp,plan,_=BuildingService(BlenderExecutionAdapter(source),runtime.diagnostics(),assets=assets,asset_realizations=source_snapshots(assets)).generate(bp)
        self.publish(e,c);verify_capture(self.scene,e,c);return e,c,owner,bp,obj,text
    def test_assets_public_save_copy_and_import_need_no_original_source_or_global_registration(self):
        e,c,owner,bp,obj,text=self.source();original_bp=bp.dumps();mesh=[list(v.co) for v in obj.data.vertices];original_text=text.as_string();path=self.root/'user-assets.bcvillage.json';raw=self.raw()
        with patch.object(thumbnail_jobs,'village'):
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='SAVE',village_id=owner,filepath=str(path)));self.assertFalse(path.exists());self.assertEqual(raw,self.raw())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=owner,filepath=str(path),include_assets=True))
        preset,_=villages.read(path);self.assertEqual('1.3.0',preset['version']);copied=preset['payload']['blueprints'][bp.building_id];self.assertIn(KEY,copied['extensions']);self.assertEqual(original_bp,load_blueprint(bp.building_id).dumps());self.assertEqual(original_text,text.as_string());self.assertEqual(mesh,[list(v.co) for v in obj.data.vertices])
        name=obj.name;obj.name='Owned source unavailable by original locator'
        try:
            self.scene.cursor.location=(150,0,0);self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(path)))
            from building_creator.operators.village import _drafts
            env,city,blueprints,vid=_drafts[self.scene.as_pointer()]['result'];planned=[env.dumps(),city.dumps()]
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(planned,[load_environment(self.scene).dumps(),load_city(self.scene).dumps()]);self.assertEqual(2,len(city.data['placements']))
            for bid in blueprints:
                imported=load_blueprint(bid);self.assertEqual(copied['extensions'][KEY],imported.to_dict()['extensions'][KEY]);compiled,plan,_=BuildingService(None,runtime.diagnostics()).prepare(imported);self.assertEqual({p.component_id:p.hash for p in plan.components},{p.component_id:p.hash for p in load_plan(bid).components});self.assertIsNotNone(source_scene(bid))
            verify_capture(self.scene,env,city);self.assertEqual(original_text,text.as_string());self.assertEqual(mesh,[list(v.co) for v in obj.data.vertices])
        finally:obj.name=name
    def test_assets_changed_original_refuses_export_without_modifying_source_or_blueprint(self):
        e,c,owner,bp,obj,text=self.source();obj.data.vertices[0].co.x+=.125;raw=bp.dumps();before=inventory()
        with self.assertRaisesRegex(ValueError,'실제 계획'):village_assets.capture({bp.building_id:bp})
        self.assertEqual(before,inventory());self.assertEqual(raw,load_blueprint(bp.building_id).dumps());self.assertEqual(.125,obj.data.vertices[0].co.x)
    def test_assets_source_phase_native_apply_and_persist_failures_restore_exact(self):
        e,c,owner,bp,obj,text=self.source();copied=village_assets.capture({bp.building_id:bp});p=capture(e,c,owner,copied);p['version']='1.3.0';d,t,designs,_=merge(e,c,p,[150,0,0]);raw=self.raw();ids=inventory();source_text=text.as_string();source_mesh=[list(v.co) for v in obj.data.vertices]
        for phase in ('SOURCE','PRECOMMIT'):
            seen=[]
            def fail(at):
                seen.append(at)
                if at==phase:raise RuntimeError('Owned portable asset failure')
            with self.assertRaises(Exception):self.publish(d,t,blueprints=designs,fault=fail)
            self.assertIn(phase,seen);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        for method in ('apply','persist'):
            original=getattr(EnvironmentAdapter,method);seen=[]
            def fail(adapter,*args):seen.append(method);original(adapter,*args);raise RuntimeError('Owned native asset import failure')
            with patch.object(EnvironmentAdapter,method,fail),self.assertRaises(Exception):self.publish(d,t,blueprints=designs)
            self.assertIn(method,seen);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        self.assertEqual(source_text,text.as_string());self.assertEqual(source_mesh,[list(v.co) for v in obj.data.vertices]);verify_capture(self.scene,e,c)
    def test_assets_actual_assignment_operator_copies_new_version_and_keeps_previous_snapshot(self):
        from building_creator.blender.adapters.city import root_for
        e,c,owner,bp,obj,text=self.source();copied=village_assets.capture({bp.building_id:bp});p=capture(e,c,owner,copied);p['version']='1.3.0';d,t,designs,_=merge(e,c,p,[150,0,0]);self.publish(d,t,blueprints=designs);bid=next(iter(designs));before=load_blueprint(bid);old_records=before.to_dict()['extensions'][KEY]['records'];cid=next(iter(before.to_dict()['asset_bindings']));doc=json.loads(text.as_string());doc['version']='1.0.1';doc['adapter_transform']['position']=[-.5,-.12,-.5];new_text=bpy.data.texts.new('Owned new immutable Asset version');new_text['bc_role']='asset';new_text.write(canonical_json(doc));part=next(o for o in source_scene(bid).objects if o.get('bc_component_id')==cid);pid=next(k for k,v in t.data['placements'].items() if v['design_id']==bid);root=root_for(self.scene,pid)
        for o in self.scene.objects:o.select_set(False)
        root.select_set(True);self.scene.view_layers[0].objects.active=root;settings=self.scene.bc_settings;settings.asset_target=part;settings.asset_choice=doc['asset_id']+'@'+doc['version'];settings.building_id=bid
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_edit(scope='ALL'))
        raw=self.raw();original=text.as_string();self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'))
        from types import SimpleNamespace
        from building_creator.operators.jobs import _active
        import time
        deadline=time.monotonic()+60
        while _active:
            op=next(iter(_active));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>deadline:raise TimeoutError('Existing scoped Asset assignment did not finish')
        after=load_blueprint(bid);self.assertEqual(old_records,after.to_dict()['extensions'][KEY]['records'][:len(old_records)]);self.assertEqual(2,len(after.to_dict()['extensions'][KEY]['records']));self.assertEqual('1.0.1',after.to_dict()['asset_bindings'][cid]['asset_version']);self.assertEqual(raw,self.raw());self.assertEqual(original,text.as_string());_,plan,_=BuildingService(None,runtime.diagnostics()).prepare(after);self.assertEqual({p.component_id:p.hash for p in plan.components},{p.component_id:p.hash for p in load_plan(bid).components});verify_capture(self.scene,d,t)
