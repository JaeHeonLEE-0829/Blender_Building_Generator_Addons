from copy import deepcopy
from unittest.mock import patch
import unittest,bpy

from test_asset_sources import _ids
from building_creator.blender import material_resources as native


class MaterialResourceNative(unittest.TestCase):
    def setUp(self):self.before=_ids()
    def tearDown(self):
        values=[v for pointer,v in _ids().items() if pointer not in self.before]
        if values:bpy.data.batch_remove(values)
    def material(self):
        material=bpy.data.materials.new('Owned static shader original');material.use_nodes=True
        material['vendor']={'nested':{'keep':[1,2,3]}}
        return material
    def image(self,material):
        image=bpy.data.images.new('Owned original static pixels',width=4,height=4,alpha=True,float_buffer=True)
        image.pixels[:]=[.1,.2,3.25,.8]*16;image.colorspace_settings.name='Non-Color'
        node=material.node_tree.nodes.new('ShaderNodeTexImage');node.image=image
        shader=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        material.node_tree.links.new(node.outputs['Color'],shader.inputs['Base Color'])
        return image
    def assert_roundtrip(self,material):
        before=set(_ids());record=native.capture(material);self.assertEqual(before,set(_ids()))
        original=deepcopy(record);copied=native.realize(record)
        self.assertIsNot(material,copied);self.assertEqual(original,record)
        self.assertEqual(original,native.capture(material));self.assertEqual(original,native.capture(copied))
        return copied
    def test_static_image_ramp_and_multiple_output_flags_roundtrip_without_source_changes(self):
        material=self.material();image=self.image(material);tree=material.node_tree
        original=next(n for n in tree.nodes if n.type=='OUTPUT_MATERIAL')
        extra=tree.nodes.new('ShaderNodeOutputMaterial');original.is_active_output=True
        ramp=tree.nodes.new('ShaderNodeValToRGB');ramp.color_ramp.elements.new(.37).color=(.14,.28,.92,.4)
        noise=tree.nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=3.7
        tree.links.new(noise.outputs['Fac'],ramp.inputs['Fac'])
        copied=self.assert_roundtrip(material)
        self.assertTrue(original.is_active_output);self.assertFalse(extra.is_active_output)
        self.assertIsNot(image,next(n.image for n in copied.node_tree.nodes if n.type=='TEX_IMAGE'))
        image.pixels[0]=.9;self.assertNotEqual(native.capture(material),native.capture(copied))
    def test_nested_shared_groups_and_curves_keep_one_independent_group_reference(self):
        material=self.material();group=bpy.data.node_groups.new('Owned source shader group','ShaderNodeTree')
        group.interface.new_socket(name='Color',in_out='INPUT',socket_type='NodeSocketColor')
        group.interface.new_socket(name='Color',in_out='OUTPUT',socket_type='NodeSocketColor')
        first=group.nodes.new('NodeGroupInput');last=group.nodes.new('NodeGroupOutput')
        curve=group.nodes.new('ShaderNodeRGBCurve');curve.mapping.curves[0].points.new(.4,.7);curve.mapping.update()
        group.links.new(first.outputs[0],curve.inputs['Color']);group.links.new(curve.outputs['Color'],last.inputs[0])
        for _ in range(2):material.node_tree.nodes.new('ShaderNodeGroup').node_tree=group
        copied=self.assert_roundtrip(material);groups=[n.node_tree for n in copied.node_tree.nodes if n.type=='GROUP']
        self.assertEqual(2,len(groups));self.assertIs(groups[0],groups[1]);self.assertIsNot(group,groups[0])
    def test_native_partial_failure_removes_only_exact_new_resources(self):
        material=self.material();self.image(material);record=native.capture(material);before=set(_ids());original=native._assign;calls=[]
        def fail(target,settings):
            original(target,settings);calls.append(True)
            if len(calls)==3:raise RuntimeError('Owned native shader restore failure')
        with patch.object(native,'_assign',fail),self.assertRaisesRegex(RuntimeError,'Owned native'):native.realize(record)
        self.assertEqual(before,set(_ids()));self.assertEqual(record,native.capture(material))
    def test_non_node_material_static_settings_roundtrip(self):
        material=bpy.data.materials.new('Owned legacy static material');material.diffuse_color=(.13,.27,.61,.7);material.roughness=.23
        actual=material.use_nodes;self.assertEqual(actual,self.assert_roundtrip(material).use_nodes)

    def bound_fixture(self):
        import sys
        from pathlib import Path
        sys.path.append(str(Path(__file__).resolve().parents[1]/'unit'))
        from test_assets_sdk import asset_document
        from building_creator.application.commands import material_resources as data
        from building_creator.application.services.building import BuildingService
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter
        from building_creator.blender import runtime
        from building_creator.assets import AssetRegistry
        from building_creator.profiles.authoring import create_blueprint
        material=self.material();self.image(material);record=native.capture(material)
        adapter=BlenderExecutionAdapter(bpy.context.scene);service=BuildingService(adapter,runtime.diagnostics())
        bp,plan,_=service.generate(create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
        cid=next(c.component_id for c in plan.components if 'WINDOW' in c.payload['component']['semantic'])
        geometry=deepcopy(plan.by_id[cid].payload['geometry']);geometry['material_resources']={role:record['sha256'] for role in geometry['materials']}
        asset=asset_document('static-native-pipeline');asset['semantic']=plan.by_id[cid].payload['component']['semantic'];asset['compatibility']['required_capabilities']=[data.CAPABILITY]
        asset['extensions']['org.buildingcreator.geometry']=geometry;asset['extensions'][data.ASSET_KEY]={record['sha256']:record}
        registry=AssetRegistry();registry.register(asset)
        binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        candidate=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}))
        return service,BuildingService(adapter,runtime.diagnostics(),assets=registry),bp,plan,candidate,cid,material,record

    def test_existing_building_transaction_freezes_resource_and_preserves_layout_edits(self):
        from building_creator.application.services.building import BuildingService
        from building_creator.blender.adapters.execution import load_blueprint,load_plan
        old,service,bp,plan,candidate,cid,original,record=self.bound_fixture()
        compiled,result,_=service.generate(candidate,plan)
        self.assertEqual(4,compiled.to_dict()['generator']['generator_api_version']);self.assertEqual([],service.health(compiled,result))
        obj=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid);material=obj.data.materials[0]
        self.assertIsNot(original,material);self.assertEqual(record,native.capture(material))
        node=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED');node.location.x+=123;node.select=not node.select
        self.assertEqual([],service.health(compiled,result),'Editor layout must not become a physical user edit')
        follow=compiled.edited(lambda d:d['components'][cid]['parameters'].update(native_layout_probe=1))
        compiled,result,_=service.generate(follow,result);obj=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid)
        self.assertIs(material,obj.data.materials[0]);self.assertEqual([],service.health(compiled,result))
        self.assertEqual(record,native.capture(original));self.assertEqual(compiled.hash,load_blueprint(compiled.building_id).hash);self.assertEqual(result.hash,load_plan(compiled.building_id).hash)
        _,fresh,_=BuildingService(None,None).prepare(compiled);self.assertEqual({p.component_id:p.hash for p in result.components},{p.component_id:p.hash for p in fresh.components})
        node.inputs['Roughness'].default_value+=.1;self.assertTrue(service.health(compiled,result),'Actual shader changes must still be detected')

    def test_existing_transaction_static_resource_failure_restores_raw_Text_IDs_and_all_native_IDs(self):
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
        _,service,bp,plan,candidate,cid,original,record=self.bound_fixture();before=set(_ids());raw=load_blueprint(bp.building_id).dumps();saved_plan=load_plan(bp.building_id).hash
        persist=BlenderExecutionAdapter.persist_steps;seen=[]
        def failure(adapter,*args):
            for row in persist(adapter,*args):seen.append(row);yield row;raise RuntimeError('Owned static material publication failure')
        with patch.object(BlenderExecutionAdapter,'persist_steps',failure),self.assertRaises(Exception):service.generate(candidate,plan)
        self.assertTrue(seen);self.assertEqual(before,set(_ids()));self.assertEqual(raw,load_blueprint(bp.building_id).dumps());self.assertEqual(saved_plan,load_plan(bp.building_id).hash);self.assertEqual(record,native.capture(original));self.assertEqual([],service.health(bp,plan))

    def test_copied_image_interpretation_edits_are_detected_by_existing_reconciliation(self):
        _,service,bp,plan,candidate,cid,original,record=self.bound_fixture();compiled,result,_=service.generate(candidate,plan)
        obj=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid);image=next(n.image for n in obj.data.materials[0].node_tree.nodes if n.type=='TEX_IMAGE')
        choices={v.identifier for v in image.bl_rna.properties['alpha_mode'].enum_items};alternative=next(v for v in choices if v!=image.alpha_mode);image.alpha_mode=alternative
        self.assertTrue(service.health(compiled,result),'Alpha interpretation changes affect rendering and must be observed')
        self.assertEqual(record,native.capture(original))

    def test_actual_asset_registration_copies_named_UV_attributes_shader_and_freezes_existing_transaction(self):
        from building_creator.application.services.building import BuildingService
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter
        from building_creator.blender.adapters.assets import capture_asset,registry
        from building_creator.blender.mesh_layers import snapshot
        from building_creator.blender import runtime
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.application.commands.material_resources import ASSET_KEY,CAPABILITY
        service=BuildingService(BlenderExecutionAdapter(bpy.context.scene),runtime.diagnostics())
        bp,plan,_=service.generate(create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
        cid=next(c.component_id for c in plan.components if 'WINDOW' in c.payload['component']['semantic'])
        part=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid)
        source=bpy.data.objects.new('Owned textured registration source',part.data.copy());bpy.context.scene.collection.objects.link(source)
        mesh=source.data
        for uv in list(mesh.uv_layers):mesh.uv_layers.remove(uv)
        for name,shift in [('Texture render UV',.17),('User auxiliary UV',2.25)]:
            uv=mesh.uv_layers.new(name=name)
            for i,v in enumerate(uv.data):v.uv=(shift+i*.01,shift+i*.02)
        mesh.uv_layers.active_index=1;mesh.uv_layers[0].active_render=True
        for name,kind,domain,field in [('User point','FLOAT','POINT','value'),('User edge','INT','EDGE','value'),('User corner','FLOAT_VECTOR','CORNER','vector'),('User face','BOOLEAN','FACE','value')]:
            attr=mesh.attributes.new(name,kind,domain)
            for i,v in enumerate(attr.data):setattr(v,field,[i*.1,.25,.75] if field=='vector' else bool(i%2) if kind=='BOOLEAN' else i)
        material=self.material();self.image(material);coords=material.node_tree.nodes.new('ShaderNodeUVMap');coords.uv_map='Texture render UV'
        texture=next(n for n in material.node_tree.nodes if n.type=='TEX_IMAGE');material.node_tree.links.new(coords.outputs['UV'],texture.inputs['Vector'])
        mesh.materials.clear();mesh.materials.append(material)
        for face in mesh.polygons:face.material_index=0
        mesh.normals_split_custom_set([list(face.normal) for face in mesh.polygons for _ in face.loop_indices])
        bpy.context.view_layer.update();source_layers=snapshot(mesh);source_shader=native.capture(material);before=set(_ids())
        asset=capture_asset(source,plan.by_id[cid].payload['component']['semantic'],include_materials=True).to_dict()
        self.assertEqual(1,len(set(_ids())-before),'Registration owns only its immutable Asset Text')
        geometry=asset['extensions']['org.buildingcreator.geometry'];self.assertEqual(source_layers,{k:geometry[k] for k in source_layers})
        self.assertIn(CAPABILITY,asset['compatibility']['required_capabilities']);self.assertEqual({source_shader['sha256']:source_shader},asset['extensions'][ASSET_KEY])
        binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        candidate=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}))
        service=BuildingService(service.adapter,runtime.diagnostics(),assets=registry());compiled,result,_=service.generate(candidate,plan)
        realized=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid);actual=snapshot(realized.data)
        self.assertEqual(geometry['uv_maps'],actual['uv_maps']);self.assertEqual(geometry['uv_active'],actual['uv_active']);self.assertEqual(geometry['uv_render'],actual['uv_render'])
        self.assertTrue(realized.data.has_custom_normals)
        for face,values in zip(realized.data.polygons,geometry['corner_normals']):
            for i,value in zip(face.loop_indices,values):self.assertLess(sum((a-b)**2 for a,b in zip(realized.data.corner_normals[i].vector,value)),1e-8)
        for expected in geometry['attributes']:
            observed=next(a for a in actual['attributes'] if a['name']==expected['name'])
            if expected['domain']=='EDGE':
                values=lambda g,a:{tuple(sorted(edge)):value for edge,value in zip(g['edges'],a['values'])}
                self.assertEqual(values(geometry,expected),values(actual,observed))
            else:self.assertEqual(expected,observed)
        self.assertEqual(source_shader,native.capture(realized.data.materials[0]));self.assertIsNot(material,realized.data.materials[0])
        self.assertEqual([],service.health(compiled,result));self.assertEqual(source_layers,snapshot(source.data));self.assertEqual(source_shader,native.capture(material))
        realized.data.uv_layers[1].active_render=True
        self.assertTrue(service.health(compiled,result),'Changing actual render UV selection must be detected')
        _,fresh,_=BuildingService(None,None).prepare(compiled);self.assertEqual(result.hash,fresh.hash)

    def test_native_material_asset_uses_copied_shader_in_existing_generated_mesh(self):
        import sys
        from pathlib import Path
        sys.path.append(str(Path(__file__).resolve().parents[1]/'unit'))
        from test_assets_sdk import asset_document
        from building_creator.blender.adapters.asset_sources import geometry_from_source
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter
        from building_creator.application.services.building import BuildingService
        from building_creator.application.commands.material_resources import CAPABILITY
        from building_creator.assets import AssetRegistry
        from building_creator.blender import runtime
        from building_creator.profiles.authoring import create_blueprint
        material=self.material();self.image(material);record=native.capture(material)
        service=BuildingService(BlenderExecutionAdapter(bpy.context.scene),runtime.diagnostics());bp,plan,_=service.generate(create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
        cid=next(c.component_id for c in plan.components if 'WINDOW' in c.payload['component']['semantic'])
        asset=asset_document('native-static-material');asset['semantic']=plan.by_id[cid].payload['component']['semantic'];asset['compatibility']['required_capabilities']=[CAPABILITY];asset['source']={'kind':'MATERIAL','locator':material.name}
        source=geometry_from_source(asset,include_materials=True);registry=AssetRegistry();registry.register(asset)
        candidate=bp.edited(lambda d:d['asset_bindings'].update({cid:{'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}}))
        service=BuildingService(service.adapter,runtime.diagnostics(),assets=registry,asset_realizations={(asset['asset_id'],asset['version']):source});compiled,result,_=service.generate(candidate,plan)
        obj=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid)
        self.assertTrue(obj.data.materials);self.assertTrue(all(native.capture(m)==record for m in obj.data.materials));self.assertEqual([],service.health(compiled,result))
        self.assertEqual(plan.by_id[cid].geometry_value('vertices'),result.by_id[cid].geometry_value('vertices'))

    def test_explicit_empty_source_UV_contract_does_not_invent_a_projection(self):
        from building_creator.application.services.building import BuildingService
        from building_creator.blender.adapters.assets import capture_asset,registry
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter
        from building_creator.blender import runtime
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.application.commands.material_resources import CAPABILITY
        service=BuildingService(BlenderExecutionAdapter(bpy.context.scene),runtime.diagnostics());bp,plan,_=service.generate(create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
        cid=next(c.component_id for c in plan.components if 'WINDOW' in c.payload['component']['semantic']);part=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid)
        source=bpy.data.objects.new('Owned source with deliberately absent UV',part.data.copy());bpy.context.scene.collection.objects.link(source)
        for uv in list(source.data.uv_layers):source.data.uv_layers.remove(uv)
        source.data.materials.clear();bpy.context.view_layer.update()
        asset=capture_asset(source,plan.by_id[cid].payload['component']['semantic'],include_materials=True).to_dict();self.assertIn(CAPABILITY,asset['compatibility']['required_capabilities'])
        self.assertEqual({},asset['extensions']['org.buildingcreator.geometry']['uv_maps'])
        candidate=bp.edited(lambda d:d['asset_bindings'].update({cid:{'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}}))
        service=BuildingService(service.adapter,runtime.diagnostics(),assets=registry());compiled,result,_=service.generate(candidate,plan)
        obj=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid);self.assertEqual(0,len(obj.data.uv_layers));self.assertEqual([],service.health(compiled,result))

    def test_actual_044_legacy_observation_hash_contract_is_preserved(self):
        from pathlib import Path
        import zipfile
        from building_creator.blender import observation
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.44.zip'
        with zipfile.ZipFile(archive) as z:code=z.read('building_creator/blender/observation.py').decode()
        old={'__name__':'legacy_044_observation'};exec(compile(code,str(archive),'exec'),old)
        material=self.material();self.image(material)
        self.assertEqual(old['material_signature'](material,{}),observation.material_signature(material,{}))
        node=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED');node.location.x+=123
        self.assertEqual(old['material_signature'](material,{}),observation.material_signature(material,{}))
        mesh=bpy.data.meshes.new('Owned legacy attribute observation');mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)])
        mesh.attributes.new('Legacy small integer','INT8','POINT')
        self.assertEqual(old['mesh_signature'](mesh),observation.mesh_signature(mesh))
