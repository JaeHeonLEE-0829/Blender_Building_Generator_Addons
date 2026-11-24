"""Reachable native shader coverage; no scene/material authority is rewritten."""
import unittest
import bpy

from test_asset_sources import _ids
from building_creator.blender.compositor_materials import opaque_material,port
from building_creator.blender.compositor_worker import _probe_material
from building_creator.blender import material_resources


def nested_material():
    material=bpy.data.materials.new('Explicit nested background');material.use_nodes=True
    material.node_tree.nodes.clear()
    leaf=bpy.data.node_groups.new('Actual Principled closure','ShaderNodeTree')
    for name in ('Alpha','Transmission'):
        leaf.interface.new_socket(name=name,in_out='INPUT',socket_type='NodeSocketFloat')
    leaf.interface.new_socket(name='Surface',in_out='OUTPUT',socket_type='NodeSocketShader')
    incoming=leaf.nodes.new('NodeGroupInput');out=leaf.nodes.new('NodeGroupOutput')
    shader=leaf.nodes.new('ShaderNodeBsdfPrincipled')
    leaf.links.new(incoming.outputs['Alpha'],port(shader,'Alpha'))
    leaf.links.new(incoming.outputs['Transmission'],port(shader,'Transmission Weight'))
    leaf.links.new(shader.outputs[0],out.inputs['Surface'])
    outer=bpy.data.node_groups.new('Actual outer instance','ShaderNodeTree')
    for name in ('Alpha','Transmission'):
        outer.interface.new_socket(name=name,in_out='INPUT',socket_type='NodeSocketFloat')
    outer.interface.new_socket(name='Surface',in_out='OUTPUT',socket_type='NodeSocketShader')
    incoming=outer.nodes.new('NodeGroupInput');out=outer.nodes.new('NodeGroupOutput')
    inside=outer.nodes.new('ShaderNodeGroup');inside.node_tree=leaf
    for name in ('Alpha','Transmission'):outer.links.new(incoming.outputs[name],inside.inputs[name])
    outer.links.new(inside.outputs['Surface'],out.inputs['Surface'])
    group=material.node_tree.nodes.new('ShaderNodeGroup');group.node_tree=outer
    group.inputs['Alpha'].default_value=1.;group.inputs['Transmission'].default_value=0.
    output=material.node_tree.nodes.new('ShaderNodeOutputMaterial')
    material.node_tree.links.new(group.outputs['Surface'],port(output,'Surface'))
    return material,group,shader


class CompositingMaterialsNative(unittest.TestCase):
    def setUp(self):self.before=_ids()
    def tearDown(self):
        added=[value for key,value in _ids().items() if key not in self.before]
        if added:bpy.data.batch_remove(added)

    def inspect(self,material,reason=None):
        record=material_resources.capture(material);ids=set(_ids())
        if reason:
            with self.assertRaisesRegex(ValueError,reason):opaque_material(material)
        else:self.assertEqual('OUTPUT_MATERIAL',opaque_material(material).type)
        self.assertEqual(ids,set(_ids()));self.assertEqual(record,material_resources.capture(material))

    def test_nested_instance_values_and_exact_float32_edit(self):
        material,group,shader=nested_material();self.inspect(material)
        group.inputs['Alpha'].default_value=.99999994;self.inspect(material,'Alpha')
        group.inputs['Alpha'].default_value=1.;group.inputs['Transmission'].default_value=.00000001
        self.inspect(material,'Transmission Weight')

    def test_same_group_different_instances_are_not_conflated(self):
        material,first,_=nested_material();tree=material.node_tree
        second=tree.nodes.new('ShaderNodeGroup');second.node_tree=first.node_tree
        second.inputs['Alpha'].default_value=.5;second.inputs['Transmission'].default_value=0.
        mix=tree.nodes.new('ShaderNodeMixShader');mix.inputs[0].default_value=.5
        tree.links.new(first.outputs[0],mix.inputs[1]);tree.links.new(second.outputs[0],mix.inputs[2])
        out=opaque_material(material);tree.links.new(mix.outputs[0],port(out,'Surface'))
        self.inspect(material,'Alpha');second.inputs['Alpha'].default_value=1.;self.inspect(material)

    def test_reachable_mix_branches_and_linked_constant_group_input(self):
        material,group,_=nested_material();tree=material.node_tree;output=opaque_material(material)
        transparent=tree.nodes.new('ShaderNodeBsdfTransparent');mix=tree.nodes.new('ShaderNodeMixShader')
        tree.links.new(group.outputs[0],mix.inputs[1]);tree.links.new(transparent.outputs[0],mix.inputs[2])
        tree.links.new(mix.outputs[0],port(output,'Surface'))
        mix.inputs[0].default_value=0.;self.inspect(material)
        mix.inputs[0].default_value=1.;self.inspect(material,'투명/굴절')
        mix.inputs[0].default_value=.5;self.inspect(material,'투명/굴절')
        value=tree.nodes.new('ShaderNodeValue');value.outputs[0].default_value=0.
        tree.links.new(value.outputs[0],mix.inputs[0]);self.inspect(material)
        value.outputs[0].default_value=1.;self.inspect(material,'투명/굴절')

    def test_dynamic_alpha_transmission_and_unknown_closure_stay_blocked(self):
        material,group,_=nested_material();tree=material.node_tree;noise=tree.nodes.new('ShaderNodeTexNoise')
        link=tree.links.new(noise.outputs['Fac'],group.inputs['Alpha']);self.inspect(material,'Alpha')
        tree.links.remove(link);tree.links.new(noise.outputs['Fac'],group.inputs['Transmission'])
        self.inspect(material,'Transmission Weight')
        volume=tree.nodes.new('ShaderNodeVolumePrincipled');output=next(n for n in tree.nodes if n.type=='OUTPUT_MATERIAL')
        tree.links.new(volume.outputs[0],port(output,'Surface'));self.inspect(material,'closure')

    def test_shader_group_input_reroute_and_native_mute_bypass(self):
        material,group,_=nested_material();tree=material.node_tree;output=opaque_material(material)
        passthrough=bpy.data.node_groups.new('Actual shader passthrough','ShaderNodeTree')
        passthrough.interface.new_socket(name='Original',in_out='INPUT',socket_type='NodeSocketShader')
        passthrough.interface.new_socket(name='Result',in_out='OUTPUT',socket_type='NodeSocketShader')
        a=passthrough.nodes.new('NodeGroupInput');b=passthrough.nodes.new('NodeGroupOutput')
        passthrough.links.new(a.outputs[0],b.inputs[0]);instance=tree.nodes.new('ShaderNodeGroup');instance.node_tree=passthrough
        reroute=tree.nodes.new('NodeReroute');tree.links.new(group.outputs[0],reroute.inputs[0]);tree.links.new(reroute.outputs[0],instance.inputs[0]);tree.links.new(instance.outputs[0],port(output,'Surface'))
        self.inspect(material);instance.mute=True
        self.assertTrue(instance.internal_links);self.inspect(material)
        transparent=tree.nodes.new('ShaderNodeBsdfTransparent');tree.links.new(transparent.outputs[0],instance.inputs[0])
        self.inspect(material,'투명/굴절')

    def test_color_graphs_are_not_surface_closures_and_actual_identifiers_win(self):
        material,group,shader=nested_material();tree=shader.id_data
        transparent=tree.nodes.new('ShaderNodeBsdfTransparent');rgb=tree.nodes.new('ShaderNodeShaderToRGB')
        tree.links.new(transparent.outputs[0],rgb.inputs[0]);tree.links.new(rgb.outputs[0],port(shader,'Base Color'))
        port(shader,'Alpha').name='사용자 표시 이름';self.inspect(material)
        group.inputs['Alpha'].default_value=.25;self.inspect(material,'Alpha')

    def test_asset_roundtrip_and_probe_leave_source_and_shared_groups_exact(self):
        material,_,_=nested_material();record=material_resources.capture(material)
        restored=material_resources.realize(record);self.assertEqual(record,material_resources.capture(restored))
        self.inspect(restored);before=material_resources.capture(material)
        groups={n.node_tree.as_pointer() for n in material.node_tree.nodes if n.type=='GROUP'}
        probe=_probe_material(material,(1.,0.,0.));self.assertIsNot(material,probe)
        self.assertEqual(groups,{n.node_tree.as_pointer() for n in probe.node_tree.nodes if n.type=='GROUP'})
        self.assertEqual(before,material_resources.capture(material))
        self.assertEqual(record,material_resources.capture(restored))

    def test_rejection_precedes_probe_allocation_and_preserves_source(self):
        material,group,shader=nested_material();group.inputs['Alpha'].default_value=.5
        record=material_resources.capture(material);ids=set(_ids())
        with self.assertRaisesRegex(ValueError,'Alpha'):_probe_material(material,(0.,0.,0.))
        self.assertEqual(ids,set(_ids()));self.assertEqual(record,material_resources.capture(material))
        group.inputs['Alpha'].default_value=1.
        weight=next((s for s in shader.inputs if s.identifier=='Weight'),None)
        if weight is not None and not weight.is_unavailable:weight.default_value=0.;self.inspect(material,'Weight')
        else:self.inspect(material)
