"""River surfaces and driver-free Scene Time flow, owned by the adapter."""
import bpy
from building_creator.core.values import digest
from building_creator.blender.resource_ownership import created


def material(role,expression,*,reuse=True):
    if role not in ('river_bed','river_bank','river_wet','river_water','river_flow','river_foam'):raise ValueError('미지원 수계 재질입니다: '+role)
    from building_creator.blender.adapters.execution import material_fingerprint,stamp_material
    key=digest(['environment.water.surface',1,role,expression])
    found=next((m for m in bpy.data.materials if m.get('bc_material_key')==key and m.get('bc_material_fingerprint')==material_fingerprint(m)),None)
    if reuse and found:return found
    colors={'river_bed':(.13,.16,.12,1),'river_bank':(.20,.22,.12,1),'river_wet':(.055,.085,.07,1),'river_water':(.025,.20,.23,1),'river_flow':(.35,.65,.62,1),'river_foam':(.83,.91,.84,1)}
    mat=created('materials',bpy.data.materials.new('BC River '+role));mat.use_nodes=True;mat['bc_material_key']=key;mat.diffuse_color=colors[role]
    nodes,links=mat.node_tree.nodes,mat.node_tree.links;shader=next(n for n in nodes if n.type=='BSDF_PRINCIPLED');out=next(n for n in nodes if n.type=='OUTPUT_MATERIAL')
    shader.inputs['Base Color'].default_value=colors[role];shader.inputs['Roughness'].default_value=.85 if role in ('river_bed','river_bank') else .28
    uv=nodes.new('ShaderNodeUVMap');uv.uv_map='RiverFlow'
    if role=='river_water':
        shader.inputs['IOR'].default_value=1.333;shader.inputs['Transmission Weight'].default_value=.45 if expression=='REALISTIC' else .25;shader.inputs['Roughness'].default_value=.16
    if role in ('river_flow','river_foam'):
        separate=nodes.new('ShaderNodeSeparateXYZ');links.new(uv.outputs['UV'],separate.inputs['Vector'])
        time=nodes.new('ShaderNodeAttribute');time.attribute_name='bc_water_time'
        offset=nodes.new('ShaderNodeMath');offset.operation='SUBTRACT';links.new(separate.outputs['X'],offset.inputs[0]);links.new(time.outputs['Fac'],offset.inputs[1])
        vector=nodes.new('ShaderNodeCombineXYZ');links.new(offset.outputs[0],vector.inputs['X']);links.new(separate.outputs['Y'],vector.inputs['Y'])
        stretch=nodes.new('ShaderNodeVectorMath');stretch.operation='MULTIPLY';stretch.inputs[1].default_value=(1.7,8.,1.) if role=='river_flow' else (5.,5.,1.);links.new(vector.outputs[0],stretch.inputs[0])
        noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=1.;noise.inputs['Detail'].default_value=2.;links.new(stretch.outputs['Vector'],noise.inputs['Vector'])
        ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].position=.55 if role=='river_flow' else .35;ramp.color_ramp.elements[1].position=.68 if role=='river_flow' else .58;links.new(noise.outputs['Fac'],ramp.inputs['Fac'])
        transparent=nodes.new('ShaderNodeBsdfTransparent');mix=nodes.new('ShaderNodeMixShader');links.new(ramp.outputs['Color'],mix.inputs[0]);links.new(transparent.outputs[0],mix.inputs[1]);links.new(shader.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],out.inputs['Surface'])
        if hasattr(mat,'surface_render_method'):mat.surface_render_method='DITHERED'
    elif role!='river_water':
        noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=3.;links.new(uv.outputs['UV'],noise.inputs['Vector'])
        bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.15;bump.inputs['Distance'].default_value=.025;links.new(noise.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    stamp_material(mat);return mat


def motion(obj,speed):
    """Evaluated time is a named field, never a changing observed RNA default."""
    from building_creator.blender.observation import node_signature
    key=digest(['environment.water.motion',1,speed]);group=next((g for g in bpy.data.node_groups if g.get('bc_water_motion')==key and g.get('bc_water_motion_fingerprint')==node_signature(g,{})),None)
    if group is None:
        group=created('node_groups',bpy.data.node_groups.new('BC River flow','GeometryNodeTree'));group['bc_water_motion']=key
        group.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');group.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
        nodes,links=group.nodes,group.links;inp=nodes.new('NodeGroupInput');out=nodes.new('NodeGroupOutput');time=nodes.new('GeometryNodeInputSceneTime')
        multiply=nodes.new('ShaderNodeMath');multiply.operation='MULTIPLY';multiply.inputs[1].default_value=speed;links.new(time.outputs['Seconds'],multiply.inputs[0])
        attribute=nodes.new('GeometryNodeStoreNamedAttribute');attribute.data_type='FLOAT';attribute.domain='POINT';attribute.inputs['Name'].default_value='bc_water_time';links.new(multiply.outputs[0],attribute.inputs['Value']);links.new(inp.outputs['Geometry'],attribute.inputs['Geometry']);links.new(attribute.outputs['Geometry'],out.inputs['Geometry'])
        group['bc_water_motion_fingerprint']=node_signature(group,{})
    modifier=obj.modifiers.get('BC River flow')
    if modifier is None:modifier=obj.modifiers.new('BC River flow','NODES')
    if modifier.type!='NODES':raise ValueError('사용자가 편집한 수계 흐름 수정자를 보존합니다: '+obj.name)
    modifier.node_group=group
