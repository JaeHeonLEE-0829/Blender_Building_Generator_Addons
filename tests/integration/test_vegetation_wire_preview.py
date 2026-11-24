"""Focused native checks for wire clearance before a vegetation transaction."""
from mathutils import Matrix, Vector
from test_utility_network_native import UtilityNetworkNative
from test_ground_modes import inventory
from test_utility_document import document
from building_creator.core.utility_connections import create, layout
from building_creator.core.frames import point
from building_creator.blender.adapters.environment import load_environment_plan
from building_creator.blender.utility_contacts import contacts


class VegetationWirePreviewNative(UtilityNetworkNative):
    def test_recovered_real_tree_instance_intersects_wire_and_cleans(self):
        from building_creator.core.contracts.generation import PlannedComponent
        from building_creator.blender.vegetation_wire_preview import recovered_instances
        from building_creator.generators.environment import EnvironmentGenerator
        e,c,ids=self.setup_poles();span=create(e.data,*ids);desired=document(e,[span]);self.publish({'environment':desired,'city':c});self.scene.view_layers[0].update()
        curve=layout(desired.data,span)[0];middle=curve['points'][16]
        geometry={'kind':'ENV_SCATTER','expression':desired.data['expression'],'resource_version':4,'frame':curve['frame'],
                  'groups':{'TREE':[[middle[0],middle[1],middle[2]-1,1,0,0,'recovered-tree']]}}
        entry=PlannedComponent.create({'component_id':'recovered-scatter','semantic':'scatter:fixture','state':{}},geometry)
        before=self.state();resources=inventory();native=self.physical();plan=EnvironmentGenerator().generate(desired)
        with self.assertRaisesRegex(ValueError,'recovered-tree') as caught:
            with recovered_instances(self.scene,desired,[entry]) as plants:
                self.assertEqual(1,len(plants));contacts(self.scene,desired,plan,planned=True,planned_instances=plants)
        self.assertIn(span['span_id'],str(caught.exception));self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())

    def test_batch_uses_native_point_indices_for_more_than_256_candidates(self):
        import bpy
        from building_creator.blender.adapters.environment import make_scatter_group
        from building_creator.blender.vegetation_wire_preview import _evaluated_instances,PreviewUnavailable
        collection=bpy.data.collections.new('batch prototypes');protos=[]
        for index in range(2):
            mesh=bpy.data.meshes.new('batch prototype');mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)])
            obj=bpy.data.objects.new('batch-'+str(index),mesh);collection.objects.link(obj);protos.append(obj)
        group=make_scatter_group('batch-test',collection);candidates=[]
        for i in range(300):
            frame={'origin':[0,0,0] if i<150 else [1000,0,0],'yaw':0};index=i%2
            candidates.append({'id':'plant-'+str(i),'geometry':{'frame':frame},'row':[float(i),0,0,1,0,index,'plant-'+str(i)],
                'index':index,'group':group,'prototype':protos[index],'mesh':([[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]])})
        before=self.state();resources=inventory();dirty=bpy.data.is_dirty
        result=_evaluated_instances(candidates);self.assertEqual(300,len(result));actual={v['id']:v['matrix'].translation.x for v in result}
        for i in range(300):self.assertEqual(float(i)+(1000 if i>=150 else 0),actual['plant-'+str(i)])
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(dirty,bpy.data.is_dirty)
        invalid=[{**candidates[0],'prototype':protos[1]}]
        with self.assertRaises(PreviewUnavailable):_evaluated_instances(invalid)
        self.assertEqual(resources,inventory());self.assertEqual(dirty,bpy.data.is_dirty)

    def test_failed_native_prototype_builder_removes_only_owned_resources(self):
        from unittest.mock import patch
        from building_creator.blender import vegetation_runtime
        from building_creator.blender.adapters.environment import EnvironmentAdapter
        e,c,ids=self.setup_poles();span=create(e.data,*ids);desired=document(e,[span])
        self.publish({'environment':desired,'city':c})
        s=self.scene.bc_environment;s.veg_ground_id=next(iter(desired.data['grounds']));s.veg_action='ADD'
        s.veg_kind='GRASS';s.veg_family='0';s.veg_radius=2;s.veg_spacing=1;s.veg_density=1
        s.veg_scale=.1;s.veg_scale_jitter=0;s.veg_seed=771;s.veg_slope_max=90
        s.veg_height_min=-10000;s.veg_height_max=10000;s.veg_water_distance=0
        before=self.state();resources=inventory();native=self.physical();original=EnvironmentAdapter.scatter_group
        def fail(adapter,*args,**kwargs):
            original(adapter,*args,**kwargs)
            raise RuntimeError('injected native builder failure')
        with patch.object(EnvironmentAdapter,'scatter_group',fail),self.assertRaisesRegex(RuntimeError,'injected native builder failure'):
            vegetation_runtime.proposal(self.scene,[[45,45,0]])
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())

    def test_new_family_preview_preserves_existing_legacy_resources(self):
        from building_creator.blender import vegetation_runtime
        from building_creator.blender.adapters.environment import EnvironmentAdapter
        e,c,ids=self.setup_poles();span=create(e.data,*ids);desired=document(e,[span])
        self.publish({'environment':desired,'city':c})
        legacy=EnvironmentAdapter(self.scene).scatter_group(desired.data['expression'],4)
        s=self.scene.bc_environment;s.veg_ground_id=next(iter(desired.data['grounds']));s.veg_action='ADD'
        s.veg_kind='GRASS';s.veg_family='1';s.veg_radius=2;s.veg_spacing=1;s.veg_density=1
        s.veg_scale=.1;s.veg_scale_jitter=0;s.veg_seed=771;s.veg_slope_max=90
        s.veg_height_min=-10000;s.veg_height_max=10000;s.veg_water_distance=0
        before=self.state();resources=inventory();pointer=legacy.as_pointer()
        proposal=vegetation_runtime.proposal(self.scene,[[45,45,0]])
        self.assertTrue(proposal['report']['added']);self.assertNotIn('wire_preview_unavailable',proposal['report'])
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(pointer,legacy.as_pointer())
        self.publish(proposal);self.assertNotEqual(before,self.state());self.assertEqual(pointer,legacy.as_pointer())

    def test_brush_preview_detects_real_wire_with_edited_static_prototype(self):
        import bpy
        from building_creator.blender import vegetation_runtime
        from building_creator.blender.adapters.environment import EnvironmentAdapter
        from building_creator.core.vegetation import rows
        e,c,ids=self.setup_poles();span=create(e.data,*ids);desired=document(e,[span])
        self.publish({'environment':desired,'city':c})
        group=EnvironmentAdapter(self.scene).scatter_group(desired.data['expression'],4)
        info=next(n for n in group.nodes if n.bl_idname=='GeometryNodeCollectionInfo')
        proto=sorted(info.inputs['Collection'].default_value.objects,key=lambda o:o.name)[0]
        s=self.scene.bc_environment;s.veg_ground_id=next(iter(desired.data['grounds']));s.veg_action='ADD'
        s.veg_kind='GRASS';s.veg_family='0';s.veg_radius=2;s.veg_spacing=1;s.veg_density=1
        s.veg_scale=.1;s.veg_scale_jitter=0;s.veg_seed=771;s.veg_slope_max=90
        s.veg_random_variant=False;s.veg_variant=0;s.veg_yaw=0;s.veg_yaw_jitter=0
        s.veg_height_min=-10000;s.veg_height_max=10000;s.veg_water_distance=0
        first=vegetation_runtime.proposal(self.scene,[[45,45,0]])
        candidate=next(row for kind,row in rows(first['environment'].data['vegetation'][s.veg_ground_id]) if row[6] in first['report']['added'])
        wire=layout(desired.data,span)[0];a,b=(Vector(point(wire['frame'],p)) for p in wire['points'][15:17])
        middle=(a+b)/2;normal=Vector((-(b-a).y,(b-a).x,0)).normalized();up=Vector((0,0,.3))
        frame=desired.data['frames'][desired.data['grounds'][s.veg_ground_id]['frame_id']]
        self.assertEqual(0,frame['yaw']);origin=Vector(point(frame,candidate[:3]));scale=float(candidate[3])
        vertices=[list((p-origin)/scale) for p in (middle+normal*.3-up,middle-normal*.3-up,middle+up)]
        proto.data.clear_geometry();proto.data.from_pydata(vertices,[],[[0,1,2]]);proto.data.update()
        before=self.state();resources=inventory();native=self.physical();dirty=bpy.data.is_dirty
        with self.assertRaisesRegex(ValueError,candidate[6]) as caught:
            vegetation_runtime.proposal(self.scene,[[45,45,0]])
        self.assertIn(span['span_id'],str(caught.exception));self.assertEqual(before,self.state())
        self.assertEqual(resources,inventory());self.assertEqual(native,self.physical());self.assertEqual(dirty,bpy.data.is_dirty)

    def test_exact_instance_evaluation_and_failure_cleanup(self):
        import bpy
        from building_creator.blender.adapters.environment import make_scatter_group
        from building_creator.blender.vegetation_wire_preview import _evaluated_instances,PreviewUnavailable
        mesh=bpy.data.meshes.new('test prototype');mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)])
        proto=bpy.data.objects.new('test prototype',mesh);collection=bpy.data.collections.new('test prototypes');collection.objects.link(proto)
        group=make_scatter_group('test-preview',collection)
        geometry={'frame':{'origin':[14.234,20.51,4.562],'yaw':.372}}
        item={'id':'plant-test','geometry':geometry,'row':[2.173,-3.282,1.123,.893,.719,0,'plant-test'],
              'index':0,'group':group,'prototype':proto,'mesh':([[0,0,0],[1,0,0],[0,1,0]],[[0,1,2]])}
        before=self.state();resources=inventory();dirty=bpy.data.is_dirty
        actual=_evaluated_instances([item])
        self.assertEqual(1,len(actual));self.assertEqual(.4122074842453003,actual[0]['matrix'][0][0])
        self.assertEqual(.7921704649925232,actual[0]['matrix'][1][0])
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(dirty,bpy.data.is_dirty)
        with self.assertRaises(PreviewUnavailable):_evaluated_instances([{**item,'group':None}])
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(dirty,bpy.data.is_dirty)

    def test_missing_prototype_preview_cleanup_and_real_guard_still_runs(self):
        from building_creator.blender import vegetation_runtime
        e,c,ids=self.setup_poles();span=create(e.data,*ids);desired=document(e,[span])
        self.publish({'environment':desired,'city':c})
        s=self.scene.bc_environment;s.veg_ground_id=next(iter(desired.data['grounds']));s.veg_action='ADD'
        s.veg_kind='GRASS';s.veg_family='0';s.veg_radius=2;s.veg_spacing=1;s.veg_density=1
        s.veg_scale=.1;s.veg_scale_jitter=0;s.veg_seed=771;s.veg_slope_max=90
        s.veg_height_min=-10000;s.veg_height_max=10000;s.veg_water_distance=0
        before=self.state();resources=inventory();proposal=vegetation_runtime.proposal(self.scene,[[45,45,0]])
        self.assertTrue(proposal['report']['added']);self.assertNotIn('wire_preview_unavailable',proposal['report'])
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        self.publish(proposal)
        self.assertNotEqual(before,self.state())

    def test_brush_proposal_with_existing_wire_and_static_resource(self):
        from building_creator.blender import vegetation_runtime
        from building_creator.blender.adapters.environment import EnvironmentAdapter
        e,c,ids=self.setup_poles();span=create(e.data,*ids);desired=document(e,[span])
        self.publish({'environment':desired,'city':c})
        EnvironmentAdapter(self.scene).scatter_group(desired.data['expression'],4)
        s=self.scene.bc_environment;s.veg_ground_id=next(iter(desired.data['grounds']));s.veg_action='ADD'
        s.veg_kind='GRASS';s.veg_family='0';s.veg_radius=2;s.veg_spacing=1;s.veg_density=1
        s.veg_scale=.1;s.veg_scale_jitter=0;s.veg_seed=771;s.veg_slope_max=90
        s.veg_height_min=-10000;s.veg_height_max=10000;s.veg_water_distance=0
        before=self.state();resources=inventory();native=self.physical()
        proposal=vegetation_runtime.proposal(self.scene,[[45,45,0]])
        self.assertTrue(proposal['report']['added']);proposal['validate']()
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())

    def test_proposed_triangle_detects_actual_wire_without_mutation(self):
        e,c,ids=self.setup_poles();span=create(e.data,*ids);desired=document(e,[span])
        self.publish({'environment':desired,'city':c});plan=load_environment_plan(self.scene)
        wire=layout(desired.data,span)[0]
        a,b=(Vector(point(wire['frame'],p)) for p in wire['points'][15:17])
        middle=(a+b)/2;normal=Vector((-(b-a).y,(b-a).x,0)).normalized();up=Vector((0,0,.3))
        triangle=[list(middle+normal*.3-up),list(middle-normal*.3-up),list(middle+up)]
        candidate={'id':'test-plant','matrix':Matrix.Identity(4),'vertices':triangle,'faces':[[0,1,2]]}
        before=self.state();resources=inventory();native=self.physical()
        with self.assertRaisesRegex(ValueError,'test-plant') as caught:
            contacts(self.scene,desired,plan,planned_instances=[candidate],instances_only=True)
        self.assertIn(span['span_id'],str(caught.exception))
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
        candidate['matrix']=Matrix.Translation((0,0,50))
        contacts(self.scene,desired,plan,planned_instances=[candidate],instances_only=True)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,self.physical())
