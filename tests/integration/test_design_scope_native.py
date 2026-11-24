from types import SimpleNamespace
from unittest.mock import patch
import json,time,bpy
from test_parcel_layout import LayoutIntegrationTests
from building_creator.blender import runtime,thumbnail_jobs
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.adapters.city import load_city,root_for,source_scene
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.village_runtime import inventory
from building_creator.blender.design_edit_scope import require
from building_creator.core.values import canonical_json

class DesignScopeNative(LayoutIntegrationTests):
    def setUp(self):
        super().setUp();self.thumbs=patch.object(thumbnail_jobs,'design');self.thumbs.start()
    def tearDown(self):
        from building_creator.operators.jobs import cancel_all
        cancel_all();self.thumbs.stop();super().tearDown()
    def fixture(self):
        self.setup_layout();self.auto_publish(self.auto_proposal());c=load_city(self.scene);self.pid=next(iter(c.data['placements']));self.bid=c.data['placements'][self.pid]['design_id'];self.assertEqual(2,sum(p['design_id']==self.bid for p in c.data['placements'].values()));self.select(self.pid);synchronize(self.scene.bc_settings,load_blueprint(self.bid));self.scene.bc_city.editing_placement='';return c
    def select(self,pid):
        for o in self.scene.objects:o.select_set(False)
        obj=root_for(self.scene,pid);obj.select_set(True);self.scene.view_layers[0].objects.active=obj
    def exact(self):
        c=load_city(self.scene)
        return self.state(),{bid:(load_blueprint(bid).dumps(),load_plan(bid).hash) for bid in c.data['designs']}
    def finish(self,city=False):
        from building_creator.operators.jobs import _active
        from building_creator.operators.city_jobs import _active as city_active
        active=city_active if city else _active;deadline=time.monotonic()+60
        while active:
            op=next(iter(active));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>deadline:raise TimeoutError('Scoped edit did not finish')
    def blocked(self,operator,**kwargs):
        try:result=operator(**kwargs)
        except RuntimeError as exc:self.assertRegex(str(exc),'범위|공유|분리');result={'CANCELLED'}
        self.assertEqual({'CANCELLED'},result)
    def asset(self,bid):
        from test_assets_sdk import asset_document
        bp=load_blueprint(bid);cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic']);part=next(o for o in source_scene(bid).objects if o.get('bc_component_id')==cid);doc=asset_document('scope-window');doc['semantic']=bp.to_dict()['components'][cid]['semantic'];g=load_plan(bid).by_id[cid].payload['geometry'];doc['extensions']['org.buildingcreator.geometry']=g;text=bpy.data.texts.new('Owned scoped window asset');text['bc_role']='asset';text.write(canonical_json(doc));s=self.scene.bc_settings;s.asset_target=part;s.asset_choice=doc['asset_id']+'@'+doc['version'];return cid,doc
    def test_scope_unselected_expert_json_stage_and_asset_are_blocked_without_native_changes(self):
        self.fixture();self.asset(self.bid);before=self.exact();native=inventory()
        self.blocked(bpy.ops.building_creator.action,action='LOCK');self.blocked(bpy.ops.building_creator.action,action='ASSIGN_ASSET');self.blocked(bpy.ops.building_creator.edit_json,target='PARAMETERS',building_id=self.bid,payload=json.dumps({'material.roughness':.42}));self.assertEqual(before,self.exact());self.assertEqual(native,inventory());self.auto_health()
    def test_scope_shared_asset_assignment_uses_existing_modal_and_keeps_both_references(self):
        c=self.fixture();self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_edit(scope='ALL'));cid,asset=self.asset(self.bid);before=self.state();self.assertEqual('ALL',require(bpy.context,self.bid)['scope']);self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'));self.finish();after=load_blueprint(self.bid);self.assertEqual(asset['asset_id'],after.to_dict()['asset_bindings'][cid]['asset_id']);self.assertEqual(c.dumps(),load_city(self.scene).dumps());self.assertEqual(before,self.state());self.auto_health()
    def test_scope_one_toggle_cannot_edit_shared_source_then_existing_fork_is_independent(self):
        c=self.fixture();self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_edit(scope='ALL'));self.scene.bc_city.edit_scope='ONE';before=self.exact();self.blocked(bpy.ops.building_creator.action,action='LOCK');self.blocked(bpy.ops.building_creator.generate,new_building=False);self.assertEqual(before,self.exact());self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.city_edit(scope='ONE'));self.finish(city=True);fresh=load_city(self.scene).data['placements'][self.pid]['design_id'];self.assertNotEqual(self.bid,fresh);self.assertEqual('ONE',require(bpy.context,fresh)['scope']);old=load_blueprint(self.bid).dumps();cid,asset=self.asset(fresh);self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'));self.finish();self.assertEqual(asset['asset_id'],load_blueprint(fresh).to_dict()['asset_bindings'][cid]['asset_id']);self.assertEqual(old,load_blueprint(self.bid).dumps());self.assertEqual(c.data['placements'][next(p for p in c.data['placements'] if p!=self.pid)],load_city(self.scene).data['placements'][next(p for p in c.data['placements'] if p!=self.pid)]);self.auto_health()
    def test_scope_changed_selection_before_commit_preserves_exact_documents_and_resources(self):
        c=self.fixture();bpy.ops.building_creator.city_edit(scope='ALL');before=self.exact();native=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.edit_json(target='PARAMETERS',building_id=self.bid,payload=json.dumps({'material.roughness':.42})));self.select(next(p for p in c.data['placements'] if p!=self.pid));self.finish();self.assertEqual(before,self.exact());self.assertEqual(native,inventory());self.auto_health()
    def test_scope_expert_resize_updates_both_sites_and_failure_cancel_conflict_restore_exact(self):
        self.fixture();bpy.ops.building_creator.city_edit(scope='ALL');e=load_environment(self.scene);old_sites=e.data['sites'];width=load_blueprint(self.bid).parameters['site.width']
        originals=[t for t in bpy.data.texts if t.get('bc_building_id')==self.bid]
        for text in originals:text['vendor_preserve']={'nested':[1,2,3]};text.use_fake_user=True
        before=self.exact();native=inventory()
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter
        from building_creator.operators.jobs import _active
        original=BlenderExecutionAdapter.apply
        for mode in ('FAIL','CANCEL'):
            seen=[]
            def mutate(adapter,*args):
                original(adapter,*args);seen.append(mode)
                if mode=='FAIL':raise RuntimeError('Owned scoped native failure')
                next(iter(_active))._task.request_cancel()
            with patch.object(BlenderExecutionAdapter,'apply',mutate):
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.edit_json(target='PARAMETERS',building_id=self.bid,payload=json.dumps({'site.width':width+.5})));self.finish()
            self.assertTrue(seen,mode);self.assertEqual(before,self.exact());self.assertEqual(native,inventory())
        persist=BlenderExecutionAdapter.persist_steps;seen=[]
        def failed_persist(adapter,*args):
            for row in persist(adapter,*args):
                seen.append(row);yield row;raise RuntimeError('Owned source Text publication failure')
        with patch.object(BlenderExecutionAdapter,'persist_steps',failed_persist):
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.edit_json(target='PARAMETERS',building_id=self.bid,payload=json.dumps({'site.width':width+.5})));self.finish()
        self.assertTrue(seen);self.assertEqual(before,self.exact());self.assertEqual(native,inventory());self.assertTrue(all(t.use_fake_user and list(t['vendor_preserve']['nested'])==[1,2,3] for t in originals))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.edit_json(target='PARAMETERS',building_id=self.bid,payload=json.dumps({'site.width':width+.5})));self.finish();self.assertEqual(width+.5,load_blueprint(self.bid).parameters['site.width']);current=load_environment(self.scene).data['sites'];self.assertEqual(set(old_sites),set(current));self.assertTrue(all(current[k]['height']==v['height'] and current[k]['polygon']!=v['polygon'] for k,v in old_sites.items()));self.auto_health();before=self.exact();native=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.edit_json(target='PARAMETERS',building_id=self.bid,payload=json.dumps({'site.width':95})));self.finish();self.assertEqual(before,self.exact());self.assertEqual(native,inventory());self.auto_health()
    def test_scope_auto_layout_keeps_after_apply_validation_and_blocks_mid_apply_source_change(self):
        from building_creator.blender.adapters.environment import EnvironmentAdapter
        self.setup_layout();p=self.auto_proposal();before=self.state();native=inventory();path=self.paths[0];source=path.read_bytes();seen=[];original=EnvironmentAdapter.apply
        def changed(adapter,*args):
            original(adapter,*args)
            if not seen:path.write_bytes(source+b'\n ');seen.append(True)
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaisesRegex(Exception,'프리셋 파일'):self.auto_publish(p)
        self.assertTrue(seen);self.assertEqual(source+b'\n ',path.read_bytes());self.assertEqual(before,self.state());self.assertEqual(native,inventory());self.health()
    def test_scope_noop_manual_snapshot_restore_keeps_original_Text_IDs_and_properties(self):
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter
        self.fixture();adapter=BlenderExecutionAdapter(source_scene(self.bid));texts=[t for t in bpy.data.texts if t.get('bc_building_id')==self.bid]
        for t in texts:t['vendor']={'nested':{'values':[1,2],'keep':True}};t.use_fake_user=True
        before=self.exact();native=inventory();snapshot=adapter.snapshot(self.bid);adapter.restore(snapshot,runtime.diagnostics().operation(self.bid));self.assertEqual(before,self.exact());self.assertEqual(native,inventory());self.assertTrue(all(t.use_fake_user and t['vendor']['nested']['keep'] for t in texts));self.auto_health()

    def test_scope_main_panel_blocks_ONE_shared_toggle_with_same_target_ids(self):
        from building_creator.ui.panels.building import BC_PT_building
        self.fixture();bpy.ops.building_creator.city_edit(scope='ALL');self.scene.bc_city.edit_scope='ONE';before=self.exact();native=inventory()
        class Layout:
            def __init__(self):self.labels=[];self.operators=[];self.fields=[]
            def row(self,**kwargs):return self
            def label(self,**kwargs):self.labels.append(kwargs.get('text',''))
            def prop(self,settings,field,**kwargs):self.fields.append(field)
            def operator(self,name,**kwargs):
                button=SimpleNamespace();self.operators.append((name,button));return button
        layout=Layout()
        with patch('building_creator.ui.panels.tasks.draw_summary'):
            BC_PT_building.draw(SimpleNamespace(layout=layout),bpy.context)
        labels=''.join(layout.labels);self.assertIn('분리',labels)
        for row in require_references(self.scene,self.bid):self.assertIn(row,labels)
        self.assertEqual(['language','new_profile'],layout.fields)
        self.assertTrue(all(getattr(button,'new_building',False) for name,button in layout.operators if name=='building_creator.generate'))
        self.assertEqual(before,self.exact());self.assertEqual(native,inventory())
    def test_scope_explicit_source_scene_wins_over_earlier_city_scene_matching_settings(self):
        from building_creator.operators.building import authoring_scene
        self.fixture();self.scene.name='A earlier City scene';source=source_scene(self.bid)
        context=SimpleNamespace(scene=source,active_object=None)
        self.assertEqual('ALL',require(context,self.bid)['scope']);self.assertIs(source,authoring_scene(context,self.bid));self.auto_health()

def require_references(scene,bid):
    return [pid for pid,p in load_city(scene).data['placements'].items() if p['design_id']==bid]
