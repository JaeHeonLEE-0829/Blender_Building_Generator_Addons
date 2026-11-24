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
    anime=expression=='ANIME'
    colors=({
        'river_bed':(.12,.19,.14,1),'river_bank':(.22,.27,.12,1),'river_wet':(.04,.10,.09,1),
        'river_water':(.03,.26,.31,1),'river_flow':(.48,.80,.78,1),'river_foam':(.92,.97,.95,1),
    } if anime else {
        'river_bed':(.13,.15,.11,1),'river_bank':(.19,.20,.12,1),'river_wet':(.055,.075,.06,1),
        'river_water':(.025,.18,.21,1),'river_flow':(.32,.58,.56,1),'river_foam':(.80,.87,.82,1),
    })
    base=colors[role]
    mat=created('materials',bpy.data.materials.new('BC River '+role));mat.use_nodes=True;mat['bc_material_key']=key;mat.diffuse_color=base
    nodes,links=mat.node_tree.nodes,mat.node_tree.links;shader=next(n for n in nodes if n.type=='BSDF_PRINCIPLED');out=next(n for n in nodes if n.type=='OUTPUT_MATERIAL')
    shader.inputs['Base Color'].default_value=base
    shader.inputs['Roughness'].default_value=(.90 if anime else .84) if role in ('river_bed','river_bank') else (.22 if anime else .26)
    uv=nodes.new('ShaderNodeUVMap');uv.uv_map='RiverFlow'
    if role=='river_water':
        shader.inputs['IOR'].default_value=1.333;shader.inputs['Transmission Weight'].default_value=.25 if anime else .45;shader.inputs['Roughness'].default_value=.22 if anime else .12
        if not anime:
            ripple=nodes.new('ShaderNodeTexNoise');ripple.inputs['Scale'].default_value=6.;ripple.inputs['Detail'].default_value=4.;links.new(uv.outputs['UV'],ripple.inputs['Vector'])
            bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.10;bump.inputs['Distance'].default_value=.015;links.new(ripple.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    if role in ('river_flow','river_foam'):
        separate=nodes.new('ShaderNodeSeparateXYZ');links.new(uv.outputs['UV'],separate.inputs['Vector'])
        time=nodes.new('ShaderNodeAttribute');time.attribute_name='bc_water_time'
        offset=nodes.new('ShaderNodeMath');offset.operation='SUBTRACT';links.new(separate.outputs['X'],offset.inputs[0]);links.new(time.outputs['Fac'],offset.inputs[1])
        vector=nodes.new('ShaderNodeCombineXYZ');links.new(offset.outputs[0],vector.inputs['X']);links.new(separate.outputs['Y'],vector.inputs['Y'])
        stretch=nodes.new('ShaderNodeVectorMath');stretch.operation='MULTIPLY';stretch.inputs[1].default_value=(1.7,8.,1.) if role=='river_flow' else (5.,5.,1.);links.new(vector.outputs[0],stretch.inputs[0])
        noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=1. if anime else 1.35;noise.inputs['Detail'].default_value=.5 if anime else 4.5
        if not anime:noise.inputs['Roughness'].default_value=.6
        links.new(stretch.outputs['Vector'],noise.inputs['Vector'])
        ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.interpolation='CONSTANT' if anime else 'EASE'
        ramp.color_ramp.elements[0].position=(.56 if role=='river_flow' else .40) if anime else (.50 if role=='river_flow' else .32)
        ramp.color_ramp.elements[1].position=(.64 if role=='river_flow' else .54) if anime else (.72 if role=='river_flow' else .62)
        links.new(noise.outputs['Fac'],ramp.inputs['Fac'])
        if anime:
            shader.inputs['Roughness'].default_value=.32
        else:
            rough=nodes.new('ShaderNodeMapRange');rough.clamp=True
            rough.inputs['From Min'].default_value=.25;rough.inputs['From Max'].default_value=.75
            rough.inputs['To Min'].default_value=.16;rough.inputs['To Max'].default_value=.38
            links.new(noise.outputs['Fac'],rough.inputs['Value']);links.new(rough.outputs['Result'],shader.inputs['Roughness'])
        transparent=nodes.new('ShaderNodeBsdfTransparent');mix=nodes.new('ShaderNodeMixShader');links.new(ramp.outputs['Color'],mix.inputs[0]);links.new(transparent.outputs[0],mix.inputs[1]);links.new(shader.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],out.inputs['Surface'])
        if hasattr(mat,'surface_render_method'):mat.surface_render_method='DITHERED'
    elif role!='river_water':
        noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=1.4 if anime else 4.5;noise.inputs['Detail'].default_value=0. if anime else 5.
        links.new(uv.outputs['UV'],noise.inputs['Vector'])
        ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.interpolation='CONSTANT' if anime else 'EASE'
        dark=(max(0.,base[0]*.78),max(0.,base[1]*.78),max(0.,base[2]*.78),1.)
        light=(min(1.,base[0]*1.18),min(1.,base[1]*1.18),min(1.,base[2]*1.18),1.)
        if anime:
            ramp.color_ramp.elements[0].position=.45;ramp.color_ramp.elements[0].color=dark
            ramp.color_ramp.elements[1].position=.55;ramp.color_ramp.elements[1].color=light
        else:
            ramp.color_ramp.elements[0].position=.28;ramp.color_ramp.elements[0].color=dark
            ramp.color_ramp.elements[1].position=.72;ramp.color_ramp.elements[1].color=light
            ramp.color_ramp.elements.new(.50).color=base
            bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.18 if role=='river_wet' else .26;bump.inputs['Distance'].default_value=.025
            links.new(noise.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
            rough=nodes.new('ShaderNodeMapRange');rough.clamp=True
            rough.inputs['From Min'].default_value=.25;rough.inputs['From Max'].default_value=.75
            rough.inputs['To Min'].default_value=.14 if role=='river_wet' else .72
            rough.inputs['To Max'].default_value=.34 if role=='river_wet' else .95
            links.new(noise.outputs['Fac'],rough.inputs['Value']);links.new(rough.outputs['Result'],shader.inputs['Roughness'])
        links.new(noise.outputs['Fac'],ramp.inputs['Fac']);links.new(ramp.outputs['Color'],shader.inputs['Base Color'])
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
