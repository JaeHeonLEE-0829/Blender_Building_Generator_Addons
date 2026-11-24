"""Actual surface/volume radiance separation; no full-scene acceptance claim."""
from pathlib import Path
from array import array
from copy import deepcopy
import json,os,time,unittest
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
from test_compositing_capture import fixture
from building_creator.blender.compositor_capture import Capture,source_facts
from building_creator.blender.compositor_sources import mute_emission_materials
from building_creator.blender.observation import node_signature
from building_creator.blender.compositor_graph import build
from building_creator.blender.compositor_inputs import resolve,socket
from building_creator.core.compositing import defaults
from building_creator.core.values import digest,new_id
from building_creator.generators.compositing import compile_graph


class CompositingEmissionNative(unittest.TestCase):
    def test_nested_emission_links_and_unknown_data_remain_on_original_group(self):
        material=bpy.data.materials.new('Nested emitting VFX');material.use_nodes=True;material['user_extension']='preserved'
        group=bpy.data.node_groups.new('Shared emission shader','ShaderNodeTree');group['user_extension']='preserved';group.interface.new_socket(name='Shader',in_out='OUTPUT',socket_type='NodeSocketShader');emit=group.nodes.new('ShaderNodeEmission');value=group.nodes.new('ShaderNodeValue');value.outputs[0].default_value=4.;group.links.new(value.outputs[0],emit.inputs['Strength']);out=group.nodes.new('NodeGroupOutput');group.links.new(emit.outputs[0],out.inputs['Shader']);node=material.node_tree.nodes.new('ShaderNodeGroup');node.node_tree=group;target=next(n for n in material.node_tree.nodes if n.type=='OUTPUT_MATERIAL');material.node_tree.links.new(node.outputs['Shader'],target.inputs['Surface'])
        before=node_signature(material.node_tree,{});copied,changes=mute_emission_materials({material});self.assertEqual(before,node_signature(material.node_tree,{}));self.assertEqual('preserved',copied[material]['user_extension']);nested=next(n.node_tree for n in copied[material].node_tree.nodes if n.bl_idname=='ShaderNodeGroup');self.assertNotEqual(group.as_pointer(),nested.as_pointer());self.assertEqual('preserved',nested['user_extension']);muted=nested.nodes[emit.name].inputs['Strength'];self.assertFalse(muted.is_linked);self.assertEqual(0.,muted.default_value);self.assertTrue(emit.inputs['Strength'].is_linked)

    def test_geometry_node_supplied_glass_is_not_silently_missed(self):
        from building_creator.blender.compositor_worker import _check_vfx
        mat=bpy.data.materials.new('GN supplied glass');mat.use_nodes=True;nodes=mat.node_tree.nodes;glass=nodes.new('ShaderNodeBsdfGlass');out=next(n for n in nodes if n.type=='OUTPUT_MATERIAL');mat.node_tree.links.new(glass.outputs[0],out.inputs['Surface']);mesh=bpy.data.meshes.new('GN source');obj=bpy.data.objects.new('GN source',mesh);group=bpy.data.node_groups.new('GN actual material reference','GeometryNodeTree');node=group.nodes.new('GeometryNodeSetMaterial');node.inputs['Material'].default_value=mat;obj.modifiers.new('Actual GN','NODES').node_group=group
        with self.assertRaisesRegex(ValueError,'굴절'):_check_vfx({obj})

    def test_private_muting_preserves_shared_original_and_transparent_closures(self):
        sc,vfx=fixture();mat=next(m for m in bpy.data.materials if m.name=='VFX transparent particle')
        before=node_signature(mat.node_tree,{})
        copied,changes=mute_emission_materials({mat})
        self.assertEqual(before,node_signature(mat.node_tree,{}));self.assertIn(mat,copied);self.assertTrue(changes)
        first=mat.node_tree;second=copied[mat].node_tree
        self.assertEqual([n.bl_idname for n in first.nodes],[n.bl_idname for n in second.nodes])
        a=next(n for n in first.nodes if n.bl_idname=='ShaderNodeBsdfTransparent');b=second.nodes[a.name]
        self.assertEqual(list(a.inputs[0].default_value),list(b.inputs[0].default_value))
        self.assertEqual(next(n for n in first.nodes if n.type=='MIX_SHADER').inputs[0].default_value,next(n for n in second.nodes if n.type=='MIX_SHADER').inputs[0].default_value)
        self.assertEqual(0.,next(n for n in second.nodes if n.bl_idname=='ShaderNodeEmission').inputs['Strength'].default_value)

    def capture_and_glow(self,engine):
        root=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);sc,vfx=fixture();sc.render.engine=engine;sc.cycles.samples=32;sc.cycles.use_denoising=False
        volume=next(o for o in vfx.objects if o.name.startswith('Real volume VFX'));vol=next(n for n in volume.data.materials[0].node_tree.nodes if n.bl_idname=='ShaderNodeVolumePrincipled');vol.inputs['Emission Strength'].default_value=3.;vol.inputs['Emission Color'].default_value=(.2,.4,1.,1.)
        layer=sc.view_layers[0];before=digest(source_facts(sc,vfx,layer));job=Capture(sc,vfx,layer,directory=root)
        try:
            deadline=time.monotonic()+180
            while job.poll() is None:
                if time.monotonic()>deadline:self.fail('Private capture timeout')
                time.sleep(.1)
            refs,receipt=job.result();self.assertEqual('1.1.0',receipt['capture_version']);self.assertEqual(7,receipt['scene_renders']);self.assertEqual(2,receipt['compositor_renders']);self.assertIn('EMISSION',refs);self.assertEqual(before,digest(source_facts(sc,vfx,layer)));self.assertEqual([0.,1.],receipt['transmittance_range'])
            emission=resolve(refs['EMISSION']);pixels=array('f',[0])*len(emission.pixels);emission.pixels.foreach_get(pixels);co=world_to_camera_view(sc,sc.camera,volume.matrix_world@sum((v.co for v in volume.data.vertices),Vector())/len(volume.data.vertices));w,h=emission.size;x,y=int(co.x*w),int(co.y*h);self.assertGreater(max(pixels[4*(y*w+x):4*(y*w+x)+3]),1.)
            c=defaults();c.update(enabled=True,inputs=refs);owner=new_id('look')
            def render(config,name):
                graph=compile_graph(owner,config);inner=build(graph);tree=bpy.data.node_groups.new('Emission validation output','CompositorNodeTree');tree.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');node=tree.nodes.new('CompositorNodeGroup');node.node_tree=inner
                for role,ref in refs.items():
                    if role in node.inputs:tree.links.new(socket(tree,ref),node.inputs[role])
                out=tree.nodes.new('NodeGroupOutput');tree.links.new(node.outputs['Image'],out.inputs['Image']);sc.compositing_node_group=tree;sc.use_nodes=True;sc.render.use_compositing=True;sc.render.compositor_precision='FULL';fmt=sc.render.image_settings;fmt.media_type='IMAGE';fmt.file_format='OPEN_EXR';fmt.color_depth='32';fmt.color_mode='RGBA';fmt.exr_codec='ZIP';sc.render.filepath=str(root/(engine+'-'+name+'.exr'));bpy.ops.render.render(write_still=True,scene=sc.name);im=bpy.data.images.load(sc.render.filepath,check_existing=False);p=array('f',[0])*len(im.pixels);im.pixels.foreach_get(p);return p,graph
            neutral,_=render(c,'neutral');zero=deepcopy(c);zero['vfx_glow'].update(enabled=True,strength=0.);zero_pixels,_=render(zero,'zero-glow');self.assertEqual(neutral,zero_pixels)
            glow=deepcopy(c);glow['vfx_glow'].update(enabled=True,threshold=.5,size=.25,strength=1.);with_glow,graph=render(glow,'vfx-glow');self.assertEqual(neutral[3::4],with_glow[3::4]);self.assertGreater(max(b-a for i,(a,b) in enumerate(zip(neutral,with_glow)) if i%4!=3),.01)
            halo=next(n['node_id'] for n in graph['nodes'] if n['role']=='vfx/glare');self.assertTrue(any(a==halo and port=='Glare' for a,port,_,_ in graph['links']));self.assertFalse(any(a==halo and port=='Image' for a,port,_,_ in graph['links']))
            (root/(engine+'-receipt.json')).write_text(json.dumps({'capture':receipt,'original_source_exact':True,'volume_emission_rgb':list(pixels[4*(y*w+x):4*(y*w+x)+3]),'zero_glow_exact_neutral':True,'full_alpha_preserved':True,'only_halo_added':True,'capture_directory':str(job.root)},indent=2),encoding='utf8')
        finally:job.cancel()

    def test_cycles_surface_volume_emission_glow_without_body_duplication(self):self.capture_and_glow('CYCLES')

    def test_eevee_surface_volume_emission_glow_without_body_duplication(self):self.capture_and_glow('BLENDER_EEVEE')
