"""Preserve existing render-UV, face shading and custom normal contracts."""
import bpy,math,json
from copy import deepcopy
from mathutils import Vector,Matrix,Quaternion
from test_asset_sources import AssetSourceTests,document
from building_creator.blender.adapters.assets import capture_asset,registry
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_plan,load_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.blender import runtime
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.values import canonical_json

class AssetSurfaceNative(AssetSourceTests):
    def surface(self):
        mesh=self.obj.data
        for name,values in [('User render UV',[(.12,.19),(.84,.23),(.77,.89),(.22,.72)]),('User auxiliary UV',[(2.,3.)]*4)]:
            uv=mesh.uv_layers.new(name=name)
            for loop,value in zip(uv.data,values):loop.uv=value
        mesh.uv_layers.active_index=1;mesh.uv_layers[0].active_render=True
        mesh.polygons[0].use_smooth=True
        mesh.normals_split_custom_set([(.2,.3,.932737905)]*4)
        mesh['vendor']={'nested':{'preserve':True}}
        mesh.update();bpy.context.view_layer.update()
        return [[list(loop.uv) for loop in uv.data] for uv in mesh.uv_layers],[[list(mesh.corner_normals[i].vector) for i in face.loop_indices] for face in mesh.polygons]
    def assert_surface_unchanged(self,uvs,normals):
        self.assertEqual(uvs,[[list(loop.uv) for loop in uv.data] for uv in self.obj.data.uv_layers]);self.assertEqual(normals,[[list(self.obj.data.corner_normals[i].vector) for i in face.loop_indices] for face in self.obj.data.polygons]);self.assertTrue(self.obj.data['vendor']['nested']['preserve']);self.assertEqual(1,self.obj.data.uv_layers.active_index);self.assertTrue(self.obj.data.uv_layers[0].active_render)
    def test_surface_snapshot_uses_render_map_and_preserves_source_normal_uv_shading(self):
        uvs,normals=self.surface();g=self.snapshot(document('OBJECT',self.obj.name));self.assertEqual([uvs[0]],g['corner_uvs']);self.assertEqual([True],g['smooth_faces'])
        for a,b in zip(normals[0],g['corner_normals'][0]):self.assertLess((Vector(a)-Vector(b)).length,1e-6)
        self.assert_surface_unchanged(uvs,normals)
    def test_surface_collection_reflection_keeps_corner_alignment_and_inverse_normals(self):
        uvs,normals=self.surface();self.obj.scale=(-2,1,.5);self.obj.rotation_euler=(.1,.3,.5);bpy.context.view_layer.update();matrix=self.obj.matrix_world.copy();g=self.snapshot(document('COLLECTION',self.collection.name));self.assertEqual([list(reversed(uvs[0]))],g['corner_uvs']);self.assertEqual([[3,2,1,0]],g['faces']);expected=matrix.to_3x3().inverted().transposed()@Vector(normals[0][0]);expected.normalize()
        for actual,original in zip(g['corner_normals'][0],reversed(normals[0])):
            expected=(matrix.to_3x3().inverted().transposed()@Vector(original)).normalized();self.assertLess((Vector(actual)-expected).length,1e-6)
        self.assert_surface_unchanged(uvs,normals)
    def test_surface_capture_uses_evaluated_modifier_and_existing_immutable_contract(self):
        uvs,normals=self.surface();modifier=self.obj.modifiers.new('Preserved user solidify','SOLIDIFY');modifier.thickness=.25;vertices=[list(v.co) for v in self.obj.data.vertices];asset=capture_asset(self.obj,'FIXTURE.AC').to_dict();g=asset['extensions']['org.buildingcreator.geometry'];self.assertEqual(8,len(g['vertices']));self.assertEqual(len(g['faces']),len(g['smooth_faces']));self.assertEqual(len(g['faces']),len(g['corner_uvs']));self.assertEqual(vertices,[list(v.co) for v in self.obj.data.vertices]);self.assertEqual(1,len(self.obj.modifiers));self.assert_surface_unchanged(uvs,normals);json.dumps(asset,allow_nan=False)
    def test_surface_bound_building_realizes_adapter_reflection_uv_normals_and_detects_edits(self):
        self.surface();self.obj.scale=(-2,1,.5);self.obj.rotation_euler=(.1,.3,.5);bpy.context.view_layer.update()
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0});adapter=BlenderExecutionAdapter(bpy.context.scene);service=BuildingService(adapter,runtime.diagnostics());bp,plan,_=service.generate(bp);cid=next(k for k,c in bp.to_dict()['components'].items() if c['semantic']=='FIXTURE.AC');asset=capture_asset(self.obj,'FIXTURE.AC').to_dict();g=asset['extensions']['org.buildingcreator.geometry'];binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'};candidate=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}));service=BuildingService(adapter,runtime.diagnostics(),assets=registry());bp,plan,_=service.generate(candidate,plan);result=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid);planned=plan.by_id[cid].payload['geometry'];self.assertEqual(list(reversed(g['faces'][0])),planned['faces'][0]);self.assertEqual(list(reversed(g['corner_uvs'][0])),planned['corner_uvs'][0]);self.assertEqual(planned['corner_uvs'][0],[list(v.uv) for v in result.data.uv_layers.active.data]);self.assertTrue(result.data.polygons[0].use_smooth)
        matrix=Matrix.LocRotScale(Vector((0,0,0)),Quaternion(asset['adapter_transform']['rotation_quaternion']),Vector(asset['adapter_transform']['scale']));expected=(matrix.to_3x3().inverted().transposed()@Vector(g['corner_normals'][0][0])).normalized()
        for planned_normal,original,realized in zip(planned['corner_normals'][0],reversed(g['corner_normals'][0]),result.data.corner_normals):
            expected=(matrix.to_3x3().inverted().transposed()@Vector(original)).normalized();self.assertLess((Vector(planned_normal)-expected).length,1e-6);self.assertLess((realized.vector-expected).length,6e-5)
        self.assertEqual([],service.health(bp,plan));result.data.uv_layers.active.data[0].uv.x+=.1;self.assertTrue(service.health(bp,plan),'Real UV edits must still be detected');self.assertEqual(bp.hash,load_blueprint(bp.building_id).hash);self.assertEqual(plan.hash,load_plan(bp.building_id).hash)

    def test_surface_generated_and_legacy_roles_survive_material_rename_without_source_metadata_writes(self):
        service=BuildingService(BlenderExecutionAdapter(bpy.context.scene),runtime.diagnostics());bp,plan,_=service.generate(create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0}));part=next(o for o in bpy.context.scene.objects if o.get('bc_building_id')==bp.building_id and 'WINDOW' in o.get('bc_semantic',''));g=plan.by_id[part['bc_component_id']].payload['geometry'];captured=capture_asset(part,part['bc_semantic']).to_dict()['extensions']['org.buildingcreator.geometry'];self.assertEqual(g['materials'],captured['materials']);self.assertIn('glass',captured['materials'])
        for m in part.data.materials:m.pop('bc_material_role',None);m.name='Renamed user source role independent of name'
        before=[deepcopy(dict(m.items())) for m in part.data.materials];captured=capture_asset(part,part['bc_semantic']).to_dict()['extensions']['org.buildingcreator.geometry'];self.assertEqual(g['materials'],captured['materials']);self.assertEqual(g['face_materials'],captured['face_materials']);self.assertEqual(before,[dict(m.items()) for m in part.data.materials])
    def test_surface_changed_generated_shader_blocks_capture_without_discarding_user_edit_or_IDs(self):
        from building_creator.blender.adapters.asset_sources import _ids
        service=BuildingService(BlenderExecutionAdapter(bpy.context.scene),runtime.diagnostics());bp,plan,_=service.generate(create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0}));part=next(o for o in bpy.context.scene.objects if o.get('bc_building_id')==bp.building_id and 'WINDOW' in o.get('bc_semantic',''));material=part.data.materials[0];shader=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED');shader.inputs['Base Color'].default_value=(.91,.12,.23,1);before=set(_ids())
        with self.assertRaisesRegex(ValueError,'user edits'):capture_asset(part,part['bc_semantic'])
        self.assertEqual(before,set(_ids()));self.assertAlmostEqual(.91,shader.inputs['Base Color'].default_value[0],places=6)
