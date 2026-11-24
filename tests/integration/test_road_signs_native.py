from pathlib import Path
from threading import Event
from unittest.mock import patch
import runpy
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_streetlight_native import snapshots
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.facility_runtime import proposal,contacts
from building_creator.validation.reconciliation import reconcile

class RoadSignsNative(GroundModesIntegrationTests):
    def test_explicit_user_speed_sign_keeps_road_binding_and_blocks_art_mismatch(self):
        from copy import deepcopy
        from test_assets_sdk import asset_document
        from building_creator.assets.living import resolve
        from building_creator.assets.sign_contract import KEY
        from building_creator.generators.living import geometry
        from building_creator.application.commands.material_resources import ASSET_KEY,CAPABILITY
        from building_creator.blender.material_resources import capture
        from building_creator.core.values import canonical_json
        from building_creator.operators.facilities import _drafts
        self.setup_sign();s=self.scene.bc_environment;s.facility_kind='SIGN_SPEED';q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);fid=q['report']['facility_id'];old=load_environment(self.scene).data['facilities'][fid]
        material=bpy.data.materials.new('Sign source material');material.use_nodes=True;shader=capture(material);asset=asset_document('custom-speed-sign');asset['semantic']='LIVING.SIGN_SPEED';base=resolve('SIGN_SPEED')
        asset['anchors']=deepcopy(base['anchors']);asset['ports']=deepcopy(base['ports']);asset['clearance']=deepcopy(base['clearance']);asset['compatibility']['size_range']={'min':[.001,.001,.001],'max':[20,20,20]};asset['compatibility']['required_capabilities']=[CAPABILITY]
        asset['extensions'][KEY]={'version':'1.0.0','rule':'KR','speed':30,'arrow':None};mesh=geometry('SIGN_SPEED',old['asset_binding'],old['road_sign']);mesh['kind']='MESH';mesh['material_resources']={role:shader['sha256'] for role in mesh['materials']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={shader['sha256']:shader}
        text=bpy.data.texts.new('User speed sign');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset));raw=text.as_string()
        s.facility_action='REPLACE';s.facility_selection_id=fid;self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'));self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version'];before=self.state()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'));s.facility_sign_speed=40
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'));draft=_drafts[self.scene.as_pointer()]['proposal'];self.assertTrue(draft['blocked']);self.assertIn('표기',str(draft['report']['reasons']));self.assertEqual(before,self.state())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='CANCEL'));s.facility_sign_speed=30
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'));draft=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(draft['blocked'],draft['report']['reasons']);self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
        new=load_environment(self.scene).data['facilities'][fid];self.assertEqual(old['road_sign'],new['road_sign']);self.assertEqual(old['surface_binding'],new['surface_binding']);self.assertEqual(raw,text.as_string());self.assertEqual(shader,capture(material));self.health()
        s.facility_action='MOVE';self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'));s.facility_sign_speed=40;before=self.state();blocked=proposal(self.scene)
        self.assertTrue(blocked['blocked']);self.assertIn('표기',str(blocked['report']['reasons']));self.assertEqual(before,self.state())
    def setup_sign(self):
        fixture=runpy.run_path(str(Path(__file__).resolve().parents[1]/'unit/test_road_signs.py'))['fixture'];e,c,region,roads,js,cs=fixture();self.publish({'environment':e,'city':c});s=self.scene.bc_environment
        s.facility_action='CREATE';s.facility_kind='SIGN_STOP';s.facility_region_id=region;s.facility_mount_mode='SIDEWALK';s.facility_road_id=roads[0];s.facility_segment_id=e.data['roads'][roads[0]]['segment_ids'][0];s.facility_surface_side='RIGHT';s.facility_surface_facing='OPPOSITE';s.facility_surface_inset=2;s.facility_surface_station=35;s.facility_sign_rule='KR';s.facility_sign_travel='FORWARD';s.facility_sign_junction_id=js[0];s.facility_sign_crossing_id=cs[0];s.facility_sign_exit_road_id=roads[0];s.facility_sign_speed=30;s.facility_sign_arrow='STRAIGHT'
        return e,c,region,roads,js,cs

    def health(self):
        e=load_environment(self.scene);p=load_environment_plan(self.scene);self.assertEqual([],reconcile(p,EnvironmentAdapter(self.scene).bindings(e.building_id)));contacts(self.scene,e,p)

    def tearDown(self):
        from building_creator.operators.facilities import cancel_all
        cancel_all();super().tearDown()

    def test_signs_four_native_shapes_scope_country_edit_and_stable_ids(self):
        e,c,region,roads,js,cs=self.setup_sign();s=self.scene.bc_environment;old={o.as_pointer():facts(o) for o in EnvironmentAdapter(self.scene).objects(e.building_id)};original=set(load_environment_plan(self.scene).by_id);ids=[]
        for i,kind in enumerate(('SIGN_STOP','SIGN_DIRECTION','SIGN_CROSSING','SIGN_SPEED')):
            s.facility_kind=kind;s.facility_surface_station=35+i*3;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);ids.append(q['report']['facility_id']);self.assertEqual(1,len(q['report']['changed_components']));q['validate']();self.publish(q);self.health()
        for obj in EnvironmentAdapter(self.scene).objects(e.building_id):
            if obj.get('bc_environment_component') in original:self.assertEqual(old[obj.as_pointer()],facts(obj))
        after=load_environment(self.scene)
        for key in ('grounds','roads','road_junctions','regions','sites','parcels','vegetation','fences'):self.assertEqual(e.data.get(key),after.data.get(key))
        self.assertEqual(c.dumps(),load_city(self.scene).dumps());s.facility_action='MOVE';s.facility_selection_id=ids[0];self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'));s.facility_sign_rule='JP';s.facility_surface_side='LEFT';s.facility_surface_station=35;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(ids[0],q['report']['after']['facility_id']);self.publish(q);self.health();self.assertEqual('JP',load_environment(self.scene).data['facilities'][ids[0]]['road_sign']['rule'])

    def test_signs_target_locks_late_edit_protection_and_unsafe_remove(self):
        e,c,region,roads,js,cs=self.setup_sign();s=self.scene.bc_environment;s.facility_sign_rule='JP';old=self.state();q=proposal(self.scene);self.assertTrue(q['blocked']);self.assertEqual(old,self.state());s.facility_sign_rule='KR';q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);fid=q['report']['facility_id'];s.facility_action='MOVE';s.facility_selection_id=fid;bpy.ops.building_creator.facility_edit(action='LOAD');s.facility_surface_station=36;obj=next(o for o in self.scene.objects if o.get('bc_environment_component') in q['report']['changed_components'])
        obj['bc_locked']=True
        with self.assertRaisesRegex(ValueError,'잠금'):proposal(self.scene)
        del obj['bc_locked'];q=proposal(self.scene);obj['artist_note']={'keep':[2]}
        with self.assertRaisesRegex(ValueError,'사용자'):q['validate']()
        q=proposal(self.scene);self.publish(q);self.assertEqual([2],list(obj['artist_note']['keep']));self.health();s.facility_action='REMOVE'
        with self.assertRaisesRegex(ValueError,'사용자 속성'):proposal(self.scene)

    def test_signs_preview_phase_cancel_corrupt_mesh_and_persist_exact_restore(self):
        self.setup_sign();before=self.state();native=snapshots(self.scene);ids=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory());q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons'])
        def unchanged():self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(ids,inventory());self.health()
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Sign phase '+phase)
            with self.assertRaises(Exception):self.publish(q,fault=fault)
            unchanged()
        original=EnvironmentAdapter.apply;stop=Event()
        def wrote(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('facility:'):stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',wrote),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());unchanged()
        def corrupt(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('facility:'):next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id).data.vertices[0].co.z+=.01
            return result
        with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception):self.publish(q)
        unchanged()
        original_persist=EnvironmentAdapter.persist
        def failed(adapter,*args):original_persist(adapter,*args);raise RuntimeError('Sign persist')
        with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(q)
        unchanged()

    def test_signs_exact_tiny_transform_early_and_late_edit_guards(self):
        self.setup_sign();q=proposal(self.scene);self.publish(q);fid=q['report']['facility_id'];s=self.scene.bc_environment;s.facility_action='MOVE';s.facility_selection_id=fid;bpy.ops.building_creator.facility_edit(action='LOAD');s.facility_surface_station=36
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component') in q['report']['changed_components']);original=obj.matrix_world.copy();before=self.state()
        for phase in ('EARLY','LATE'):
            with self.subTest(phase=phase):
                obj.matrix_world=original;self.scene.view_layers[0].update()
                draft=proposal(self.scene) if phase=='LATE' else None
                obj.location.x+=1e-7;self.scene.view_layers[0].update();edited=tuple(map(tuple,obj.matrix_world));self.assertNotEqual(tuple(map(tuple,original)),edited)
                with self.assertRaisesRegex(ValueError,'직접|변환|실제'):
                    draft['validate']() if draft else proposal(self.scene)
                self.assertEqual(edited,tuple(map(tuple,obj.matrix_world)));self.assertEqual(before,self.state())
        obj.matrix_world=original;self.scene.view_layers[0].update()

    def test_signs_corrupt_native_face_material_index_rolls_back_all_resources(self):
        self.setup_sign();q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);before=self.state();native=snapshots(self.scene);ids=inventory();original=EnvironmentAdapter.apply;corrupted=[]
        def wrong_material(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.component['semantic'].startswith('facility:'):
                obj=next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id);face=obj.data.polygons[0];face.material_index=(face.material_index+1)%len(obj.data.materials);corrupted.append(True)
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong_material),self.assertRaises(Exception):self.publish(q)
        self.assertTrue(corrupted);self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(ids,inventory());self.health()

    def test_signs_explicit_mount_upgrade_keeps_ids_properties_and_exact_failure_restore(self):
        from building_creator.assets.living import resolve
        from building_creator.core.values import stable_id
        from building_creator.core.environment import EnvironmentDocument
        e,c,_,_,_,_=self.setup_sign();q=proposal(self.scene);fid=q['report']['facility_id'];d=q['environment'].to_dict();d['facilities'][fid]['asset_binding']=resolve('SIGN_STOP',{'asset_id':stable_id('ast','living-prop-v1','SIGN_STOP'),'asset_version':'1.0.0','binding_mode':'EXACT'})['binding'];d['facilities'][fid]['asset_binding']['provider']={'keep':[9]};self.publish({'environment':EnvironmentDocument(d),'city':c})
        s=self.scene.bc_environment;s.facility_action='MOVE';s.facility_selection_id=fid;s.facility_upgrade_asset=True;bpy.ops.building_creator.facility_edit(action='LOAD');self.assertFalse(s.facility_upgrade_asset)
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component') and load_environment_plan(self.scene).by_id[o['bc_environment_component']].component['semantic']=='facility:'+fid);obj['artist_note']={'keep':[5]};self.assertTrue(proposal(self.scene)['blocked']);s.facility_upgrade_asset=True;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual('1.0.0',q['report']['before']['asset_binding']['asset_version']);self.assertEqual('1.0.1',q['report']['after']['asset_binding']['asset_version']);before=self.state();native=snapshots(self.scene);ids=inventory()
        s.facility_upgrade_asset=False
        with self.assertRaisesRegex(ValueError,'입력'):q['validate']()
        s.facility_upgrade_asset=True
        def fault(phase):
            if phase=='PRECOMMIT':raise RuntimeError('Mount upgrade commit fault')
        with self.assertRaises(Exception):self.publish(q,fault=fault)
        self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(ids,inventory());self.publish(q);self.health();after=load_environment(self.scene).data['facilities'][fid];self.assertEqual({'keep':[9]},after['asset_binding']['provider']);self.assertEqual([5],list(obj['artist_note']['keep']));self.assertEqual(fid,after['facility_id'])
