"""Actual static-scene VFX plate capture, not final UI/provider acceptance."""
from pathlib import Path
import os,time,unittest,json
import bpy
from mathutils import Vector

from building_creator.blender.compositor_capture import Capture,source_facts
from building_creator.core.values import digest,new_id
from building_creator.blender import compositor_inputs
from building_creator.core.compositing import defaults
from building_creator.generators.compositing import compile_graph
from building_creator.blender.compositor_graph import build


def fixture():
    sc=bpy.data.scenes.new('Static separated VFX fixture');sc.render.engine='BLENDER_EEVEE';sc.render.resolution_x=48;sc.render.resolution_y=48;sc.render.resolution_percentage=100
    camera=bpy.data.objects.new('Capture camera',bpy.data.cameras.new('Capture camera'));sc.collection.objects.link(camera);camera.location=(0,-8,2.);camera.rotation_euler=(Vector((0,0,1.))-camera.location).to_track_quat('-Z','Y').to_euler();camera.data.type='ORTHO';camera.data.ortho_scale=5.;sc.camera=camera
    vfx=bpy.data.collections.new('Explicit VFX input');sc.collection.children.link(vfx)
    world=bpy.data.worlds.new('Original capture World');world.use_nodes=True;sc.world=world;bg=next(n for n in world.node_tree.nodes if n.type=='BACKGROUND');bg.inputs['Color'].default_value=(.3,.4,.5,1.);bg.inputs['Strength'].default_value=.2
    def emission(name,color):
        mat=bpy.data.materials.new(name);mat.use_nodes=True;mat.node_tree.nodes.clear();e=mat.node_tree.nodes.new('ShaderNodeEmission');e.inputs['Color'].default_value=(*color,1.);out=mat.node_tree.nodes.new('ShaderNodeOutputMaterial');mat.node_tree.links.new(e.outputs[0],out.inputs['Surface']);return mat
    mat=emission('Original background',(.2,.15,.1));m=bpy.data.meshes.new('Original wall');m.from_pydata([(-5,2,-4),(5,2,-4),(5,2,6),(-5,2,6)],[],[(0,1,2,3)]);obj=bpy.data.objects.new('Background wall',m);sc.collection.objects.link(obj);m.materials.append(mat)
    def cube(name,x,mat):
        m=bpy.data.meshes.new(name);m.from_pydata([(x+a*.45,b*.4,1+c*.6) for a,b,c in ((-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1))],[],[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]);o=bpy.data.objects.new(name,m);vfx.objects.link(o);m.materials.append(mat);return o
    cube('Opaque emissive VFX',-1.4,emission('VFX body',(3.,.2,.1)))
    mat=emission('VFX transparent particle',(.1,1.,.2));nodes,links=mat.node_tree.nodes,mat.node_tree.links;out=next(n for n in nodes if n.type=='OUTPUT_MATERIAL');e=out.inputs['Surface'].links[0].from_socket;t=nodes.new('ShaderNodeBsdfTransparent');t.inputs[0].default_value=(.6,.8,1.,1.);mix=nodes.new('ShaderNodeMixShader');mix.inputs[0].default_value=.5;links.new(e,mix.inputs[1]);links.new(t.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],out.inputs['Surface']);cube('Transparent VFX',0,mat)
    mat=bpy.data.materials.new('Real selected VFX volume');mat.use_nodes=True;nodes,links=mat.node_tree.nodes,mat.node_tree.links;nodes.clear();out=nodes.new('ShaderNodeOutputMaterial');vol=nodes.new('ShaderNodeVolumePrincipled');vol.inputs['Density'].default_value=.5;vol.inputs['Color'].default_value=(1.,.3,.2,1.);links.new(vol.outputs[0],out.inputs['Volume']);cube('Real volume VFX',1.4,mat)
    sc.view_layers[0].update();return sc,vfx


class CompositingCaptureNative(unittest.TestCase):
    engine='BLENDER_EEVEE'
    def test_actual_opaque_transparent_volume_capture_original_preservation_and_packed_passes(self):
        root=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);sc,vfx=fixture();sc.render.engine=self.engine
        if self.engine=='CYCLES':sc.cycles.samples=32;sc.cycles.use_denoising=False
        layer=sc.view_layers[0];before=digest(source_facts(sc,vfx,layer));original_world=sc.world;original_objects={o:tuple(slot.material for slot in o.material_slots) for o in sc.objects};job=Capture(sc,vfx,layer,directory=root)
        try:
            deadline=time.monotonic()+180
            while job.poll() is None:
                if time.monotonic()>deadline:self.fail('Private capture timeout')
                time.sleep(.1)
            refs,receipt=job.result();self.assertEqual(6,receipt['scene_renders']);self.assertEqual(1,receipt['compositor_renders']);self.assertEqual([0.,1.],receipt['transmittance_range']);self.assertEqual(before,digest(source_facts(sc,vfx,layer)));self.assertIs(sc.world,original_world)
            for o,mats in original_objects.items():self.assertEqual(mats,tuple(slot.material for slot in o.material_slots))
            c=defaults();c.update(enabled=True,inputs=refs);c['background']['color']['ev']=1.
            graph=compile_graph(new_id('look'),c);inner=build(graph);tree=bpy.data.node_groups.new('Captured graph render','CompositorNodeTree');tree.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');node=tree.nodes.new('CompositorNodeGroup');node.node_tree=inner
            for role,ref in refs.items():
                if role in node.inputs:tree.links.new(compositor_inputs.socket(tree,ref),node.inputs[role])
            out=tree.nodes.new('NodeGroupOutput');tree.links.new(node.outputs['Image'],out.inputs['Image']);sc.compositing_node_group=tree;sc.use_nodes=True;sc.render.use_compositing=True;sc.render.image_settings.file_format='OPEN_EXR';sc.render.image_settings.color_depth='32';sc.render.filepath=str(root/'actual-separated-color.exr');bpy.ops.render.render(write_still=True,scene=sc.name)
            im=bpy.data.images.load(sc.render.filepath,check_existing=False);pixels=list(im.pixels);self.assertTrue(pixels);self.assertGreater(max(pixels),1.)
            (root/'capture-receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf8');(root/'input-references.json').write_text(json.dumps(refs,indent=2),encoding='utf8')
        finally:
            job.cancel()

    def test_source_silent_edit_is_not_hidden_by_export_or_cached_observation(self):
        sc,vfx=fixture();layer=sc.view_layers[0];before=digest(source_facts(sc,vfx,layer));obj=next(o for o in sc.objects if o.type=='MESH');obj.data.vertices[0].co.x+=.000001
        self.assertNotEqual(before,digest(source_facts(sc,vfx,layer)))


class CompositingCaptureCycles(CompositingCaptureNative):
    engine='CYCLES'
