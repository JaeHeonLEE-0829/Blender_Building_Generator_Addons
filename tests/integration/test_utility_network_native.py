"""Production Environment.utility_spans; separate from Curve primitive fixtures."""
from copy import deepcopy
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_utility_connections import fixture
from test_utility_document import document
from building_creator.core.utility_connections import create
from building_creator.blender.adapters.environment import facts,load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.utility_contacts import contacts
from building_creator.validation.reconciliation import reconcile
from building_creator.application.services.transaction import TransactionFailure
from building_creator.generators.environment import EnvironmentGenerator
from mathutils import Vector
from threading import Event
from unittest.mock import patch

class UtilityNetworkNative(GroundModesIntegrationTests):
    def test_explicit_custom_pole_ports_and_existing_span_protection(self):
        from test_assets_sdk import asset_document
        from building_creator.assets.living import resolve
        from building_creator.assets.pole_contract import KEY as POLE_KEY
        from building_creator.assets.utility_poles import CHANNELS
        from building_creator.generators.utility_poles import geometry
        from building_creator.application.commands.material_resources import ASSET_KEY,CAPABILITY
        from building_creator.blender.material_resources import capture
        from building_creator.core.values import canonical_json
        from building_creator.operators.facilities import _drafts,cancel_all
        from building_creator.core.utility_connections import endpoint
        e,c,ids=self.setup_poles();fid=ids[0];f=e.data['facilities'][fid];original=resolve('POLE_KR');material=bpy.data.materials.new('Pole asset source');material.use_nodes=True;shader=capture(material)
        asset=asset_document('native-custom-pole');asset['semantic']='LIVING.POLE_KR';asset['anchors']=deepcopy(original['anchors']);asset['ports']=deepcopy(original['ports']);asset['clearance']=deepcopy(original['clearance']);asset['compatibility']['size_range']={'min':[.01,.01,.01],'max':[20,20,20]};asset['compatibility']['required_capabilities']=[CAPABILITY]
        asset['extensions'][POLE_KEY]={'version':'1.0.0','rule':'KR','ports':{v['channel']:v['port_id'] for v in original['utility_pole']['terminals']}}
        mesh=geometry('POLE_KR',exposed_terminals=True,clear_axis=True);mesh['material_resources']={role:shader['sha256'] for role in mesh['materials']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={shader['sha256']:shader}
        text=bpy.data.texts.new('Registered custom pole');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset));raw=text.as_string()
        settings=self.scene.bc_environment;settings.facility_action='REPLACE';settings.facility_selection_id=fid;self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'));self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version'];before=self.state()
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
            q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(before,self.state());self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
            changed=load_environment(self.scene);ports=endpoint(changed.data,fid)['ports'];self.assertEqual(list(CHANNELS),[v['channel'] for v in ports]);self.assertEqual([asset['extensions'][POLE_KEY]['ports'][k] for k in CHANNELS],[v['port_id'] for v in ports]);self.assertEqual(raw,text.as_string());self.assertEqual(shader,capture(material))
            span=create(changed.data,*ids);desired=changed.edited(lambda d:d.setdefault('utility_spans',{}).update({span['span_id']:span}));self.publish({'environment':desired,'city':c});contacts(self.scene,desired,load_environment_plan(self.scene));self.assertEqual(4,len([o for o in self.scene.objects if o.type=='CURVE' and o.get('bc_environment_id')==e.building_id]))
            settings.facility_action='REPLACE';settings.facility_selection_id=fid;self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'));prior=self.state()
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'));self.assertIn(span['span_id'],settings.message);self.assertEqual(prior,self.state())
        finally:cancel_all()
    def test_utility_render_visible_viewport_hidden_obstacle_and_procedural_guard(self):
        from building_creator.core.utility_connections import layout
        from building_creator.core.frames import point
        e,c,ids=self.setup_poles();v=create(e.data,*ids);desired=document(e,[v]);plan=EnvironmentGenerator().generate(desired);curve=layout(desired.data,v)[0];a,b=[Vector(point(curve['frame'],p)) for p in curve['points'][15:17]];mid=(a+b)/2;n=Vector((-(b-a).y,(b-a).x,0)).normalized();up=Vector((0,0,.4));mesh=bpy.data.meshes.new('Render only obstacle');obj=bpy.data.objects.new('Render only obstacle',mesh);self.scene.collection.objects.link(obj)
        try:
            mesh.from_pydata([list(mid+n*.4-up),list(mid-n*.4-up),list(mid+up)],[],[[0,1,2]]);mesh.update();obj.hide_viewport=True;obj.hide_render=False;self.scene.view_layers[0].update();before=self.state();native=self.physical();resources=inventory();raw=[tuple(p.co) for p in mesh.vertices]
            self.assertFalse(any(i.object.original==obj for i in self.scene.view_layers[0].depsgraph.object_instances))
            with self.assertRaisesRegex(ValueError,'충돌') as caught:contacts(self.scene,desired,plan,planned=True)
            self.assertIn(obj.name,str(caught.exception));self.assertIn(v['span_id'],str(caught.exception));self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory());self.assertEqual(raw,[tuple(p.co) for p in mesh.vertices])
            obj.location.x+=100;self.scene.view_layers[0].update();contacts(self.scene,desired,plan,planned=True)
            modifier=obj.modifiers.new('Render-only procedural result','SOLIDIFY');modifier.show_viewport=False;modifier.show_render=True
            with self.assertRaisesRegex(ValueError,'평가'):contacts(self.scene,desired,plan,planned=True)
            obj.hide_viewport=False;self.scene.view_layers[0].update()
            with self.assertRaisesRegex(ValueError,'렌더 전용 모디파이어'):contacts(self.scene,desired,plan,planned=True)
        finally:bpy.data.objects.remove(obj,do_unlink=True);bpy.data.meshes.remove(mesh)

    def test_utility_source_discard_never_purges_preexisting_owned_flag_orphans(self):
        from building_creator.blender.adapters.city import create_source,discard_source,source_collection
        from building_creator.core.values import stable_id
        from building_creator.blender.resource_ownership import ResourceOwner, created, scope
        foreign=bpy.data.meshes.new('Preexisting user orphan carrying old owned flag')
        foreign['bc_owned']=True;pointer=foreign.as_pointer();before=inventory()
        bid=stable_id('bld','exact-source-discard-fixture')
        with scope(ResourceOwner()):
            create_source(bid)
            mesh=bpy.data.meshes.new('Only unpublished source mesh');mesh['bc_owned']=True
            obj=created('objects',bpy.data.objects.new('Only unpublished source object',mesh))
            source_collection(bid).objects.link(obj)
            discard_source(bid)
        self.assertEqual(pointer,foreign.as_pointer());self.assertEqual(before,inventory())

    def test_utility_shared_job_interlock_blocks_other_public_operators(self):
        from building_creator.operators.utility_connections import _active
        from building_creator.operators.jobs import generation_running
        before=self.state();resources=inventory();token=object();_active.add(token)
        try:
            self.assertTrue(generation_running());self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'));self.assertEqual({'CANCELLED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'));self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        finally:_active.remove(token)
    def tearDown(self):
        from building_creator.operators.utility_connections import cancel_all
        cancel_all();super().tearDown()

    def setup_poles(self,kind='POLE_KR'):
        e,c,ids=fixture(kind);self.publish({'environment':e,'city':c});return e,c,ids

    def physical(self):return {o.as_pointer():(o.data.as_pointer(),facts(o)) for o in self.scene.objects if o.get('bc_environment_id')}

    def test_utility_legacy101_telecom_host_collision_is_explicit_and_atomic(self):
        from building_creator.assets.living import resolve
        e,c,ids=fixture();e=e.edited(lambda d:[d['facilities'][i].update(asset_binding=resolve(d['facilities'][i]['asset_kind'],{'asset_id':d['facilities'][i]['asset_binding']['asset_id'],'asset_version':'1.0.1','binding_mode':'EXACT'})['binding']) for i in ids]);self.publish({'environment':e,'city':c});v=create(e.data,*ids);desired=document(e,[v]);before=self.state();native=self.physical();resources=inventory()
        with self.assertRaisesRegex(TransactionFailure,'통과 여유 충돌') as caught:self.publish({'environment':desired,'city':c})
        self.assertIn(v['channels']['TELECOM']['wire_id'],str(caught.exception));self.assertTrue(any(i in str(caught.exception) for i in ids));self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory());self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(e.building_id)))

    def test_utility_102_real_curves_both_profiles_and_road_clearance_rejection(self):
        self.verify_profile('POLE_KR')

    def test_utility_102_japanese_real_curves_and_road_clearance_rejection(self):
        self.verify_profile('POLE_JP')

    def verify_profile(self,kind):
        if kind:
            e,c,ids=self.setup_poles(kind);v=create(e.data,*ids);desired=document(e,[v]);old={o.as_pointer():(o.data.as_pointer(),facts(o)) for o in self.scene.objects if o.get('bc_environment_id')==e.building_id};self.publish({'environment':desired,'city':c});plan=load_environment_plan(self.scene);contacts(self.scene,desired,plan);curves=[o for o in self.scene.objects if o.get('bc_environment_id')==e.building_id and o.type=='CURVE'];self.assertEqual(4,len(curves));self.assertTrue(all(len(o.data.splines[0].points)==33 for o in curves))
            for obj in self.scene.objects:
                if obj.as_pointer() in old:self.assertEqual(old[obj.as_pointer()],(obj.data.as_pointer(),facts(obj)))
            before=self.state();native=self.physical();resources=inventory();bad=desired.edited(lambda d:d['utility_spans'][v['span_id']].update(sag=2.))
            with self.assertRaisesRegex(TransactionFailure,'실제 도로/지면 위 전선 높이') as caught:self.publish({'environment':bad,'city':c})
            self.assertIn(v['span_id'],str(caught.exception));self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory())

    def test_utility_actual_obstacles_unnotified_mesh_edit_and_closed_volume(self):
        from building_creator.core.utility_connections import layout
        from building_creator.core.frames import point
        from building_creator.generators.geometry import box
        e,c,ids=self.setup_poles();v=create(e.data,*ids);desired=document(e,[v]);plan=EnvironmentGenerator().generate(desired);curve=layout(desired.data,v)[0];a,b=[point(curve['frame'],p) for p in curve['points'][9:11]];p=[(a[k]+b[k])/2 for k in range(3)];direction=Vector(b)-Vector(a);normal=Vector((-direction.y,direction.x,0)).normalized();up=Vector((0,0,.3));middle=Vector(p);target=[middle+normal*.3-up,middle-normal*.3-up,middle+up]
        for kind in ('unnotified','closed'):
            with self.subTest(kind=kind):
                mesh=bpy.data.meshes.new('Utility obstacle '+kind);obj=bpy.data.objects.new('Untouched user obstacle '+kind,mesh);self.scene.collection.objects.link(obj)
                if kind=='unnotified':
                    mesh.from_pydata([list(x+Vector((100,0,0))) for x in target],[],[[0,1,2]]);mesh.update();self.scene.view_layers[0].update()
                    for vertex,value in zip(mesh.vertices,target):vertex.co=value
                    # Do not tag/update: this must observe the exact raw edit,
                    # including dependency-only plant prototype instances.
                else:
                    vertices=[point(curve['frame'],p) for p in curve['points']];lo=[min(p[k] for p in vertices)-2 for k in range(3)];hi=[max(p[k] for p in vertices)+2 for k in range(3)];g=box(tuple(hi[k]-lo[k] for k in range(3)),tuple((hi[k]+lo[k])/2 for k in range(3)),'body');mesh.from_pydata(g['vertices'],[],g['faces']);mesh.update();self.scene.view_layers[0].update()
                before=self.state();native=self.physical();resources=inventory();raw=[tuple(p.co) for p in mesh.vertices]
                try:
                    with self.assertRaisesRegex(ValueError,'충돌'):contacts(self.scene,desired,plan,planned=True)
                    self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory());self.assertEqual(raw,[tuple(p.co) for p in mesh.vertices])
                finally:bpy.data.objects.remove(obj,do_unlink=True);bpy.data.meshes.remove(mesh)

    def authoring(self):
        from building_creator.blender.utility_runtime import proposal
        e,c,ids=self.setup_poles();s=self.scene.bc_environment;s.utility_action='CREATE';s.utility_source_id=ids[0];s.utility_target_id=ids[1];q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);return e,c,ids,q

    def test_utility_authoring_preview_cancel_stable_ids_apply_edit_and_late_guards(self):
        from building_creator.operators.utility_connections import _drafts
        from building_creator.blender.utility_runtime import proposal
        e,c,ids,q=self.authoring();before=self.state();resources=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'));self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='CANCEL'));self.assertFalse(_drafts);self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'));draft=_drafts[self.scene.as_pointer()]['proposal'];sid=draft['report']['span_id'];wire_ids=draft['report']['wire_ids'];self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='APPLY'));after=load_environment(self.scene);self.assertEqual(wire_ids,sorted(w['wire_id'] for w in after.data['utility_spans'][sid]['channels'].values()));self.assertFalse(_drafts);s=self.scene.bc_environment;s.utility_selection_id=sid;s.utility_action='EDIT';self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='LOAD'));s.utility_sag=.7;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.assertEqual(wire_ids,q['report']['wire_ids']);self.publish(q);contacts(self.scene,load_environment(self.scene),load_environment_plan(self.scene))
        s.utility_sag=.8;q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);pole=next(o for o in self.scene.objects if o.get('bc_environment_component') in {p.component_id for p in load_environment_plan(self.scene).components if p.component['semantic']=='facility:'+ids[0]});pole['bc_locked']=True;state=self.state();native=self.physical();resources=inventory()
        with self.assertRaisesRegex(ValueError,'잠금|달라'):q['validate']()
        self.assertEqual(state,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory());del pole['bc_locked'];q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);curve=next(o for o in self.scene.objects if o.type=='CURVE');curve.data.splines[0].points[4].co.z+=1e-6;state=self.state();native=self.physical();resources=inventory()
        with self.assertRaises(Exception):q['validate']()
        self.assertEqual(state,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory())

    def test_utility_authoring_stage_failure_write_cancel_and_corruption_restore_all_ids(self):
        e,c,ids,q=self.authoring();before=self.state();native=self.physical();resources=inventory()
        def unchanged():self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory())
        for stage in ('BEFORE','PRECOMMIT'):
            def fail(value):
                if value==stage:raise RuntimeError('Utility injected '+stage)
            with self.assertRaisesRegex(RuntimeError,stage):self.publish(q,fault=fail)
            unchanged()
        original=EnvironmentAdapter.apply;stop=Event()
        def cancel(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_CURVE':stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',cancel),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());unchanged()
        def corrupt(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_CURVE':next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id).data.bevel_depth*=2
            return result
        with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaisesRegex(TransactionFailure,'Curve|전선'):self.publish(q)
        unchanged();persist=EnvironmentAdapter.persist
        def fail_persist(adapter,*args):persist(adapter,*args);raise RuntimeError('Utility PERSIST')
        with patch.object(EnvironmentAdapter,'persist',fail_persist),self.assertRaisesRegex(TransactionFailure,'PERSIST'):self.publish(q)
        unchanged()

    def test_utility_rollback_preserves_foreign_new_orphan_mesh_and_material(self):
        e,c,ids,q=self.authoring();before=self.state();native=self.physical();resources=inventory();foreign={};original=EnvironmentAdapter.apply
        def injected(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_CURVE':
                next(o for o in adapter.scene.objects if o.get('bc_environment_component')==change.component_id).data.bevel_depth*=2
                if not foreign:
                    mesh=bpy.data.meshes.new('Unrelated new user orphan mesh');material=bpy.data.materials.new('Unrelated new user orphan material');foreign.update(meshes=mesh.as_pointer(),materials=material.as_pointer())
            return result
        with patch.object(EnvironmentAdapter,'apply',injected),self.assertRaises(TransactionFailure):self.publish(q)
        self.assertTrue(foreign);self.assertEqual(before,self.state());self.assertEqual(native,self.physical());expected=deepcopy(resources)
        for kind,pointer in foreign.items():expected[kind].add(pointer)
        self.assertEqual(expected,inventory(),'Rollback must remove only its own IDs; unrelated newly orphaned data belongs to the user')

    def test_utility_existing_wire_blocks_new_midspan_pole_in_facility_preview(self):
        from building_creator.blender.facility_runtime import proposal as facility_proposal
        e,c,ids,q=self.authoring();self.publish(q);e=load_environment(self.scene);f=e.data['facilities'][ids[0]];b=f['surface_binding'];s=self.scene.bc_environment;s.facility_action='CREATE';s.facility_kind='POLE_KR';s.facility_region_id=f['region_id'];s.facility_mount_mode='SIDEWALK';s.facility_road_id=b['road_id'];s.facility_segment_id=b['segment_id'];s.facility_surface_side=b['side'];s.facility_surface_station=38;s.facility_surface_inset=b['inset'];s.facility_surface_facing=b['facing'];before=self.state();native=self.physical();resources=inventory();candidate=facility_proposal(self.scene)
        with self.subTest(stage='preview_must_block'):
            self.assertTrue(candidate['blocked'],'An existing wire passes through this newly planned pole. Preview must show the affected IDs and reject it.')
            self.assertIn('전선',str(candidate['report']['reasons']))
        if not candidate['blocked']:
            with self.assertRaisesRegex(TransactionFailure,'전선.*충돌'):self.publish(candidate)
        self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory())
