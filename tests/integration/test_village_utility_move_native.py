"""Native transaction for a village with internal scene-owned wires."""
from unittest.mock import patch
from test_utility_network_native import UtilityNetworkNative
from test_utility_document import document
from test_ground_modes import inventory
from building_creator.core.utility_connections import create
from building_creator.application.commands.village import transform,remove
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.utility_contacts import contacts
from building_creator.application.services.transaction import TransactionFailure


class VillageUtilityMoveNative(UtilityNetworkNative):
    def test_recover_village_with_building_and_internal_wires(self):
        import bpy,tempfile
        from pathlib import Path
        from building_creator.core.city import placement,footprint
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.application.commands.environment import connect_placement
        from building_creator.application.commands.village import capture
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.persistence import villages
        from building_creator.operators.village import _drafts,cancel_all
        e,c,ids=self.setup_poles();span=create(e.data,*ids);env=document(e,[span]);vid=next(iter(env.data['villages']));gid=next(iter(env.data['grounds']));frame=env.data['grounds'][gid]['frame_id']
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5});p=placement(bp.building_id,(45,45,0));p.update(owner_id=vid,frame_id=frame,environment_id=env.building_id)
        c=c.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Recovery house','owner_id':vid}),d['placements'].__setitem__(p['placement_id'],p)))
        env,c=connect_placement(env,c,p['placement_id'],footprint(bp.parameters),gid,margin=1);self.publish({'environment':env,'city':c},blueprints={bp.building_id:bp})
        bp=load_blueprint(bp.building_id);bundle=capture(env,c,vid,{bp.building_id:bp},include_connections=True)
        from building_creator.core.values import digest
        bundle['future_header']={'opaque_id':vid};bundle['extensions']={'vendor':{'keep':[7,vid]}};bundle['payload']['future_payload']={'unchanged':[vid,8]};bundle['payload']['blueprints']['opaque_vendor']=['unknown',vid];bundle['sha256']=digest(bundle['payload'])
        deleted,town,_=remove(env,c,vid,True,remove_internal_utility=True);self.publish({'environment':deleted,'city':town});self.scene.view_layers[0].update();before=self.state();resources=inventory();native=self.physical()
        with tempfile.TemporaryDirectory() as tmp:
            path=villages.write(Path(tmp)/'house-wires.bcvillage.json',bundle)
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                draft=_drafts[self.scene.as_pointer()];self.assertEqual('PARTIAL_PLANTS_BUILDINGS',draft['wire_precheck']);self.assertFalse(draft['wire_precheck_reasons']);self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'));actual=load_environment(self.scene)
                self.assertEqual(env.data['utility_spans'],actual.data['utility_spans']);restored=__import__('building_creator.blender.adapters.city',fromlist=['load_city']).load_city(self.scene)
                self.assertEqual(c.data['placements'],restored.data['placements']);self.assertEqual(c.data['designs'],restored.data['designs'])
                self.assertIsNotNone(load_blueprint(bp.building_id))
                saved=capture(actual,restored,vid,{bp.building_id:load_blueprint(bp.building_id)},include_connections=True)
                self.assertEqual(bundle['future_header'],saved['future_header']);self.assertEqual(bundle['extensions'],saved['extensions']);self.assertEqual(bundle['payload']['future_payload'],saved['payload']['future_payload'])
                self.assertEqual(bundle['payload']['blueprints']['opaque_vendor'],saved['payload']['blueprints']['opaque_vendor'])
                from building_creator.blender import thumbnail_jobs
                output=Path(tmp)/'resaved.bcvillage.json'
                with patch.object(thumbnail_jobs,'village'):
                    self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',filepath=str(output),village_id=vid,include_connections=True))
                reread,_=villages.read(output);self.assertEqual(bundle['payload']['blueprints']['opaque_vendor'],reread['payload']['blueprints']['opaque_vendor'])
            finally:cancel_all()

    def test_recovered_building_actual_mesh_blocks_wire_and_cleans(self):
        from building_creator.blender import building_wire_preview as preview
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.core.utility_connections import layout
        from building_creator.core.frames import point
        from mathutils import Vector
        e,c,ids=self.setup_poles();span=create(e.data,*ids);env=document(e,[span]);self.publish({'environment':env,'city':c});self.scene.view_layers[0].update()
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        prepared=preview.prepare({bp.building_id:bp});p={'fixture-placement':{'design_id':bp.building_id,'position':[0,0,0],'yaw':0}}
        before=self.state();resources=inventory();native=self.physical()
        with preview.recovered_instances(self.scene,prepared,p) as items:
            item=next(x for x in items if x['faces']);face=item['faces'][0];center=sum((item['matrix']@Vector(item['vertices'][i]) for i in face),Vector())/3
        curve=layout(env.data,span)[0];mid=Vector(point(curve['frame'],curve['points'][16]));p['fixture-placement']['position']=list(mid-center)
        with self.assertRaisesRegex(ValueError,'fixture-placement') as caught:
            with preview.recovered_instances(self.scene,prepared,p) as items:
                contacts(self.scene,env,EnvironmentGenerator().generate(env),planned=True,planned_instances=items)
        self.assertIn(span['span_id'],str(caught.exception));self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())

    def test_recovered_building_preview_isolated_transaction_and_cleanup(self):
        from building_creator.blender import building_wire_preview as preview
        from building_creator.profiles.authoring import create_blueprint
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        prepared=preview.prepare({bp.building_id:bp});placements={'fixture-placement':{'design_id':bp.building_id,'position':[3,4,0],'yaw':.2}}
        before=self.state();resources=inventory();native=self.physical()
        with preview.recovered_instances(self.scene,prepared,placements) as items:
            self.assertTrue(items);self.assertTrue(all(x['id'].startswith('fixture-placement/') and x['faces'] for x in items))
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
        with patch.object(preview._ScratchAdapter,'apply',side_effect=RuntimeError('injected preview failure')):
            with self.assertRaisesRegex(Exception,'injected preview failure'):
                with preview.recovered_instances(self.scene,prepared,placements):pass
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())

    def test_recovery_vegetation_preview_checks_and_cleans(self):
        import bpy,tempfile
        from pathlib import Path
        from mathutils import Matrix,Vector
        from building_creator.core.utility_connections import layout
        from building_creator.core.frames import point
        from building_creator.application.commands.village import capture
        from building_creator.blender import vegetation_runtime,vegetation_wire_preview
        from building_creator.blender.persistence import villages
        from building_creator.operators.village import _drafts,cancel_all
        e,c,ids=self.setup_poles();span=create(e.data,*ids);env=document(e,[span]);self.publish({'environment':env,'city':c})
        s=self.scene.bc_environment;s.veg_ground_id=next(iter(env.data['grounds']));s.veg_action='ADD';s.veg_kind='GRASS';s.veg_family='0';s.veg_radius=2;s.veg_spacing=1;s.veg_density=1;s.veg_scale=.1;s.veg_scale_jitter=0;s.veg_seed=771;s.veg_slope_max=90;s.veg_height_min=-10000;s.veg_height_max=10000;s.veg_water_distance=0
        self.publish(vegetation_runtime.proposal(self.scene,[[45,45,0]]));env=load_environment(self.scene)
        vid=next(iter(env.data['villages']));bundle=capture(env,c,vid,{},include_connections=True)
        deleted,town,_=remove(env,c,vid,True,remove_internal_utility=True);self.publish({'environment':deleted,'city':town});self.scene.view_layers[0].update()
        before=self.state();resources=inventory();native=self.physical()
        with tempfile.TemporaryDirectory() as tmp:
            path=villages.write(Path(tmp)/'plants.bcvillage.json',bundle)
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual('PARTIAL_PLANTS_BUILDINGS',_drafts[self.scene.as_pointer()]['wire_precheck'])
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
                self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
                curve=layout(env.data,span)[0];a,b=(Vector(point(curve['frame'],p)) for p in curve['points'][15:17]);middle=(a+b)/2;n=Vector((-(b-a).y,(b-a).x,0)).normalized();up=Vector((0,0,.4))
                collision={'id':'synthetic-plant-check','matrix':Matrix.Identity(4),'vertices':[list(middle+n*.4-up),list(middle-n*.4-up),list(middle+up)],'faces':[[0,1,2]]}
                with patch.object(vegetation_wire_preview,'_evaluated_instances',return_value=[collision]):
                    self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertIn('synthetic-plant-check',s.message);self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
                with patch.object(vegetation_wire_preview,'_evaluated_instances',side_effect=vegetation_wire_preview.PreviewUnavailable('fixture')):
                    self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual('PARTIAL_BUILDINGS',_drafts[self.scene.as_pointer()]['wire_precheck']);self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
                self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
            finally:cancel_all()

    def test_recovery_planned_road_clearance_is_observational(self):
        from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent
        from building_creator.core.utility_connections import layout
        from building_creator.core.frames import point
        from building_creator.application.commands.village import capture
        from building_creator.application.commands.village_exact_recovery import prepare
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.blender.utility_contacts import transform as geometry_transform
        from mathutils import Vector
        e,c,ids=self.setup_poles();span=create(e.data,*ids);initial=document(e,[span]);self.publish({'environment':initial,'city':c})
        vid=next(iter(initial.data['villages']));bundle=capture(initial,c,vid,{},include_connections=True)
        deleted,town,_=remove(initial,c,vid,True,remove_internal_utility=True);self.publish({'environment':deleted,'city':town});self.scene.view_layers[0].update()
        proposal=prepare(deleted,town,bundle);env=proposal['environment'];plan=EnvironmentGenerator().generate(env)
        planned=[entry for entry in plan.components if entry.component['semantic'].startswith(('facility:','road:','junction:')) and entry.geometry_value('kind')=='ENV_MESH']
        road=next(entry for entry in planned if entry.component['semantic'].startswith('road:'))
        before=self.state();resources=inventory();native=self.physical();snapshot=(env.dumps(),plan.hash)
        contacts(self.scene,env,plan,planned=True,planned_components=[entry.component_id for entry in planned],planned_ground_ids=set(env.data['grounds'])-set(deleted.data['grounds']))
        curve=layout(env.data,span)[0];mid=Vector(point(curve['frame'],curve['points'][16]));g=road.payload['geometry'];local=geometry_transform(g).inverted()@mid
        g['vertices']=[[local.x-2,local.y-2,local.z-1],[local.x+2,local.y-2,local.z-1],[local.x+2,local.y+2,local.z-1],[local.x-2,local.y+2,local.z-1]];g['faces']=[[0,1,2,3]]
        elevated=PlannedComponent.create(road.component,g);altered=GenerationPlan(plan.building_id,plan.input_hash,tuple(elevated if x.component_id==road.component_id else x for x in plan.components))
        with self.assertRaisesRegex(ValueError,'도로/지면 위 전선 높이') as caught:
            contacts(self.scene,env,altered,planned=True,planned_components=[entry.component_id for entry in planned],planned_ground_ids=set(env.data['grounds'])-set(deleted.data['grounds']))
        self.assertIn(road.component['semantic'],str(caught.exception));self.assertIn(span['span_id'],str(caught.exception))
        self.assertEqual(snapshot,(env.dumps(),plan.hash));self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())

    def test_exact_recovery_of_internal_wires_and_failure_rollback(self):
        import bpy,tempfile
        from pathlib import Path
        from building_creator.application.commands.village import capture
        from building_creator.application.commands.village_exact_recovery import prepare
        from building_creator.blender.persistence import villages
        from building_creator.operators.village import cancel_all
        e,c,ids=self.setup_poles();span=create(e.data,*ids);initial=document(e,[span]);self.publish({'environment':initial,'city':c})
        vid=next(iter(initial.data['villages']));bundle=capture(initial,c,vid,{},include_connections=True)
        deleted,town,_=remove(initial,c,vid,True,remove_internal_utility=True);self.publish({'environment':deleted,'city':town})
        q=prepare(deleted,town,bundle);before=self.state();resources=inventory();native=self.physical();persist=EnvironmentAdapter.persist
        def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('injected internal wire recovery persist')
        with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(TransactionFailure,'injected internal wire recovery persist'):
            self.publish({'environment':q['environment'],'city':q['city']})
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
        with tempfile.TemporaryDirectory() as tmp:
            path=villages.write(Path(tmp)/'wires.bcvillage.json',bundle)
            try:
                from building_creator.core.utility_connections import layout
                from building_creator.core.frames import point
                curve=layout(initial.data,span)[0];middle=point(curve['frame'],curve['points'][len(curve['points'])//2])
                bpy.ops.mesh.primitive_cube_add(size=1,location=middle);obstacle=bpy.context.object;obstacle['user_marker']='keep'
                obstructed=self.state();obstructed_ids=inventory()
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual(obstructed,self.state());self.assertEqual(obstructed_ids,inventory());self.assertEqual('keep',obstacle['user_marker'])
                obstacle_mesh=obstacle.data;bpy.data.objects.remove(obstacle,do_unlink=True);bpy.data.meshes.remove(obstacle_mesh)
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                from building_creator.operators.village import _drafts
                self.assertEqual('PARTIAL_PLANTS_BUILDINGS',_drafts[self.scene.as_pointer()]['wire_precheck'])
                bpy.ops.mesh.primitive_cube_add(size=1,location=middle);late=bpy.context.object;late['user_marker']='late'
                late_state=self.state();late_ids=inventory()
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='APPLY'))
                self.assertEqual(late_state,self.state());self.assertEqual(late_ids,inventory());self.assertEqual('late',late['user_marker'])
                late_mesh=late.data;bpy.data.objects.remove(late,do_unlink=True);bpy.data.meshes.remove(late_mesh)
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                actual=load_environment(self.scene);self.assertEqual(initial.data['utility_spans'],actual.data['utility_spans']);self.assertEqual(initial.data['facilities'],actual.data['facilities'])
                self.assertEqual(4,len([o for o in self.scene.objects if o.type=='CURVE' and o.get('bc_environment_id')==actual.building_id]))
            finally:cancel_all()
    def test_explicit_internal_utility_delete_rolls_back_then_operator_succeeds(self):
        import bpy
        e,c,ids=self.setup_poles();span=create(e.data,*ids);initial=document(e,[span]);self.publish({'environment':initial,'city':c})
        vid=next(iter(initial.data['villages']));desired,town,_=remove(initial,c,vid,True,remove_internal_utility=True)
        before=self.state();resources=inventory();native=self.physical();persist=EnvironmentAdapter.persist
        def fail(adapter,*args):
            persist(adapter,*args)
            raise RuntimeError('injected village removal persist')
        with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(TransactionFailure,'injected village removal persist'):
            self.publish({'environment':desired,'city':town})
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
        outcome=bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,remove_internal_utility=True)
        self.assertEqual({'FINISHED'},outcome);actual=load_environment(self.scene)
        self.assertNotIn(vid,actual.data['villages']);self.assertFalse(actual.data['utility_spans']);self.assertFalse(actual.data['facilities'])
        self.assertFalse(any(o.type=='CURVE' and o.get('bc_environment_id')==actual.building_id for o in self.scene.objects))

    def test_local_wires_move_and_failed_persist_restores_native_ids(self):
        e,c,ids=self.setup_poles();span=create(e.data,*ids);initial=document(e,[span]);self.publish({'environment':initial,'city':c})
        vid=next(iter(initial.data['villages']));moved=transform(initial,vid,[10,15,2],.15)
        before=self.state();resources=inventory();native=self.physical();persist=EnvironmentAdapter.persist
        def fail(adapter,*args):
            persist(adapter,*args)
            raise RuntimeError('injected village wire persist')
        with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(TransactionFailure,'injected village wire persist'):
            self.publish({'environment':moved,'city':c})
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
        self.publish({'environment':moved,'city':c});actual=load_environment(self.scene)
        self.assertEqual(moved.dumps(),actual.dumps());self.assertEqual(span['channels'],actual.data['utility_spans'][span['span_id']]['channels'])
        contacts(self.scene,actual,load_environment_plan(self.scene))
