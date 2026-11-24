"""Coastal material slots and driver-free geometry motion at Blender boundary."""
import bpy,math
from building_creator.core.values import digest
from building_creator.blender.resource_ownership import created
from building_creator.blender.adapters.execution import material_fingerprint,stamp_material

ROLES={'sea_shallow':(.035,.38,.43,1),'sea_deep':(.015,.07,.16,1),'sea_foam':(.87,.95,.95,1),
       'coast_dry':(.14,.24,.075,1),'coast_sand':(.66,.53,.32,1),
       'coast_wet':(.25,.22,.13,1),'coast_bed':(.17,.23,.19,1)}


def _tree_metadata_clean(tree,*,motion=False):
    if tree is None:return True
    allowed={'bc_coast_motion','bc_coast_motion_fingerprint'} if motion else set()
    if set(tree.keys())-allowed:return False
    for node in tree.nodes:
        if set(node.keys())-({'bc_coast_role'} if motion else set()):return False
        for socket in (*node.inputs,*node.outputs):
            try:extra=set(socket.keys())
            except TypeError:continue  # This native socket cannot store ID properties.
            if extra:return False
    return True


def _metadata_clean(value,kind):
    if kind=='node_groups':return _tree_metadata_clean(value,motion=True)
    return not set(value.keys())-{'bc_material_key','bc_material_fingerprint','bc_material_observation_version'} and _tree_metadata_clean(value.node_tree)


def retirement_candidates(objects):
    """Exact removed-object resource receipts, never a global orphan sweep."""
    if not objects:return {'materials':{},'node_groups':{}}
    from building_creator.blender.observation import node_signature
    keys={digest(['environment.coast.material',1,role,expression]) for role in ROLES for expression in ('ANIME','REALISTIC')}
    result={'materials':{},'node_groups':{}}
    for obj in objects:
        for mat in getattr(obj.data,'materials',()):
            if mat is None or mat.library or mat.get('bc_material_key') not in keys:continue
            if not _metadata_clean(mat,'materials'):raise ValueError('사용자·미지 메타데이터가 있는 해안 재질을 먼저 보존/분리하세요: '+str(obj.get('bc_environment_component',obj.get('bc_coast_surface','explicit resource'))))
            try:valid=mat.get('bc_material_fingerprint')==material_fingerprint(mat)
            except Exception:valid=False
            if valid:result['materials'][(mat.as_pointer(),mat.session_uid)]=(mat['bc_material_key'],mat['bc_material_fingerprint'])
        if not obj.get('bc_coast_surface'):continue
        for modifier in obj.modifiers:
            group=modifier.node_group if modifier.type=='NODES' else None
            if group is None or group.library or not group.get('bc_coast_motion'):continue
            if not _metadata_clean(group,'node_groups'):raise ValueError('사용자·미지 메타데이터가 있는 해안 파도 노드를 먼저 보존/분리하세요: '+str(obj.get('bc_environment_component',obj.get('bc_coast_surface','explicit resource'))))
            try:valid=group.get('bc_coast_motion_fingerprint')==node_signature(group,{})
            except Exception:valid=False
            if valid:result['node_groups'][(group.as_pointer(),group.session_uid)]=(group['bc_coast_motion'],group['bc_coast_motion_fingerprint'])
    return result


def release_retired(candidates):
    """After commit, release only unchanged, unused exact captured resources.

    A different object/scene, fake user, library or later manual edit retains the
    original. Inconclusive cleanup preserves it; it never affects live validation.
    """
    from building_creator.blender.observation import node_signature
    counts={}
    for kind in ('materials','node_groups'):
        if not candidates[kind]:counts[kind]=0;continue
        library=getattr(bpy.data,kind);removed=[]
        for value in library:
            expected=candidates[kind].get((value.as_pointer(),value.session_uid))
            if expected is None or value.users or value.library:continue
            if not _metadata_clean(value,kind):continue
            try:
                actual=(value.get('bc_material_key'),material_fingerprint(value)) if kind=='materials' else (value.get('bc_coast_motion'),node_signature(value,{}))
            except Exception:continue
            if actual==expected:removed.append(value)
        if removed:bpy.data.batch_remove(removed)
        counts[kind]=len(removed)
    return counts


def material(role,expression,*,reuse=True):
    if role not in ROLES:raise ValueError('미지원 해안 재질입니다: '+role)
    key=digest(['environment.coast.material',1,role,expression])
    found=next((m for m in bpy.data.materials if m.get('bc_material_key')==key and m.get('bc_material_fingerprint')==material_fingerprint(m)),None)
    if reuse and found:return found
    anime=expression=='ANIME'
    palette=({
        'sea_shallow':(.04,.44,.50,1),'sea_deep':(.018,.09,.22,1),'sea_foam':(.93,.98,.98,1),
        'coast_dry':(.16,.29,.085,1),'coast_sand':(.76,.62,.38,1),
        'coast_wet':(.29,.25,.14,1),'coast_bed':(.19,.28,.23,1),
    } if anime else ROLES)
    base=palette[role]
    mat=created('materials',bpy.data.materials.new('BC Coast '+role));mat.use_nodes=True;mat['bc_material_key']=key;mat.diffuse_color=base
    nodes,links=mat.node_tree.nodes,mat.node_tree.links;shader=nodes.get('Principled BSDF');out=nodes.get('Material Output')
    shader.inputs['Base Color'].default_value=base;shader.inputs['Roughness'].default_value=.12 if role.startswith('sea_') else (.28 if role=='coast_wet' else .88 if anime else .83)
    uv=nodes.new('ShaderNodeUVMap');uv.uv_map='CoastCoord'
    if role=='sea_foam':
        time=nodes.new('ShaderNodeAttribute');time.attribute_name='bc_coast_time'
        separate=nodes.new('ShaderNodeSeparateXYZ');links.new(uv.outputs['UV'],separate.inputs['Vector'])
        drift=nodes.new('ShaderNodeMath');drift.operation='SUBTRACT';links.new(separate.outputs['X'],drift.inputs[0]);links.new(time.outputs['Fac'],drift.inputs[1])
        vector=nodes.new('ShaderNodeCombineXYZ');links.new(drift.outputs[0],vector.inputs['X']);links.new(separate.outputs['Y'],vector.inputs['Y'])
        noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=1.6 if anime else 2.6;noise.inputs['Detail'].default_value=.5 if anime else 5.
        if not anime:noise.inputs['Roughness'].default_value=.6
        links.new(vector.outputs[0],noise.inputs['Vector'])
        ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.interpolation='CONSTANT' if anime else 'EASE'
        ramp.color_ramp.elements[0].position=.42 if anime else .34;ramp.color_ramp.elements[1].position=.58 if anime else .68;links.new(noise.outputs['Fac'],ramp.inputs[0])
        shader.inputs['Roughness'].default_value=.35 if anime else .20
        if not anime:
            bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.08;bump.inputs['Distance'].default_value=.01;links.new(noise.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
        transparent=nodes.new('ShaderNodeBsdfTransparent');mix=nodes.new('ShaderNodeMixShader');links.new(ramp.outputs['Color'],mix.inputs[0]);links.new(transparent.outputs[0],mix.inputs[1]);links.new(shader.outputs[0],mix.inputs[2]);links.new(mix.outputs[0],out.inputs['Surface']);mat.surface_render_method='DITHERED'
    elif role.startswith('sea_'):
        shader.inputs['IOR'].default_value=1.333
        shader.inputs['Roughness'].default_value=.17 if anime else .075
        noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.6 if anime else 1.4;noise.inputs['Detail'].default_value=.5 if anime else 4.;links.new(uv.outputs['UV'],noise.inputs['Vector'])
        bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.10 if anime else .22;bump.inputs['Distance'].default_value=.035;links.new(noise.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    else:
        noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.45 if anime else (4.5 if role in ('coast_sand','coast_wet') else 2.2)
        noise.inputs['Detail'].default_value=0. if anime else 5.;links.new(uv.outputs['UV'],noise.inputs['Vector'])
        ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.interpolation='CONSTANT' if anime else 'EASE'
        dark=(max(0.,base[0]*.82),max(0.,base[1]*.82),max(0.,base[2]*.82),1.)
        light=(min(1.,base[0]*1.14),min(1.,base[1]*1.14),min(1.,base[2]*1.14),1.)
        if anime:
            ramp.color_ramp.elements[0].position=.44;ramp.color_ramp.elements[0].color=dark
            ramp.color_ramp.elements[1].position=.56;ramp.color_ramp.elements[1].color=light
        else:
            ramp.color_ramp.elements[0].position=.28;ramp.color_ramp.elements[0].color=dark
            ramp.color_ramp.elements[1].position=.72;ramp.color_ramp.elements[1].color=light
            ramp.color_ramp.elements.new(.50).color=base
            grain=nodes.new('ShaderNodeTexNoise');grain.inputs['Scale'].default_value=24. if role in ('coast_sand','coast_wet') else 10.;grain.inputs['Detail'].default_value=4.
            links.new(uv.outputs['UV'],grain.inputs['Vector'])
            bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.22;bump.inputs['Distance'].default_value=.012
            links.new(grain.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
            rough=nodes.new('ShaderNodeMapRange');rough.clamp=True
            rough.inputs['From Min'].default_value=.25;rough.inputs['From Max'].default_value=.75
            rough.inputs['To Min'].default_value=.15 if role=='coast_wet' else .72
            rough.inputs['To Max'].default_value=.38 if role=='coast_wet' else .94
            links.new(noise.outputs['Fac'],rough.inputs['Value']);links.new(rough.outputs['Result'],shader.inputs['Roughness'])
        links.new(noise.outputs['Fac'],ramp.inputs[0]);links.new(ramp.outputs['Color'],shader.inputs['Base Color'])
    stamp_material(mat);return mat


def motion_key(record,expression):
    return digest(['environment.coast.motion',1,expression,{k:record[k] for k in ('shallow_width','wave_amplitude','wave_length','wave_speed')}])


def motion(obj,record,expression):
    from building_creator.blender.observation import node_signature
    key=motion_key(record,expression)
    group=next((g for g in bpy.data.node_groups if g.get('bc_coast_motion')==key and g.get('bc_coast_motion_fingerprint')==node_signature(g,{})),None)
    if group is None:
        group=created('node_groups',bpy.data.node_groups.new('BC Coast waves','GeometryNodeTree'));group['bc_coast_motion']=key
        group.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');group.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
        nodes,links=group.nodes,group.links
        def node(kind,role):
            n=nodes.new(kind);n.label=role;n['bc_coast_role']=role;return n
        def put(socket,value):
            if isinstance(value,bpy.types.NodeSocket):links.new(value,socket)
            else:socket.default_value=value
        def math_node(role,operation,a,b=None):
            n=node('ShaderNodeMath',role);n.operation=operation;put(n.inputs[0],a)
            if b is not None:put(n.inputs[1],b)
            return n.outputs[0]
        inp=node('NodeGroupInput','input');out=node('NodeGroupOutput','output');time=node('GeometryNodeInputSceneTime','time')
        uv=node('GeometryNodeInputNamedAttribute','coordinates');uv.data_type='FLOAT_VECTOR';uv.inputs['Name'].default_value='CoastCoord'
        split=node('ShaderNodeSeparateXYZ','split-coordinates');links.new(uv.outputs['Attribute'],split.inputs['Vector'])
        sea=split.outputs['X'];station=split.outputs['Y'];drift=math_node('drift','MULTIPLY',time.outputs['Seconds'],record['wave_speed'])
        shifted=math_node('shifted-distance','SUBTRACT',sea,drift);phase=math_node('phase','MULTIPLY',shifted,math.tau/record['wave_length'])
        along=math_node('along-1','MULTIPLY',station,.025);first=math_node('wave-1','SINE',math_node('phase-1','ADD',phase,along));value=first
        if expression=='REALISTIC':
            second=math_node('wave-2','SINE',math_node('phase-2','SUBTRACT',math_node('frequency-2','MULTIPLY',phase,1.7),math_node('along-2','MULTIPLY',station,.11)))
            third=math_node('wave-3','SINE',math_node('phase-3','ADD',math_node('frequency-3','MULTIPLY',phase,2.9),math_node('along-3','MULTIPLY',station,.17)))
            value=math_node('sum-12','ADD',math_node('weight-1','MULTIPLY',first,.6),math_node('weight-2','MULTIPLY',second,.25))
            value=math_node('sum-123','ADD',value,math_node('weight-3','MULTIPLY',third,.15))
        fade=node('ShaderNodeMapRange','shore-fade');fade.data_type='FLOAT';fade.interpolation_type='SMOOTHSTEP';fade.clamp=True;links.new(sea,fade.inputs['Value']);fade.inputs['From Min'].default_value=0.;fade.inputs['From Max'].default_value=record['shallow_width']
        value=math_node('fade','MULTIPLY',value,fade.outputs['Result']);value=math_node('amplitude','MULTIPLY',value,record['wave_amplitude'])
        vector=node('ShaderNodeCombineXYZ','offset');links.new(value,vector.inputs['Z']);position=node('GeometryNodeSetPosition','position');links.new(inp.outputs['Geometry'],position.inputs['Geometry']);links.new(vector.outputs[0],position.inputs['Offset'])
        attribute=node('GeometryNodeStoreNamedAttribute','material-time');attribute.domain='POINT';attribute.data_type='FLOAT';attribute.inputs['Name'].default_value='bc_coast_time';links.new(drift,attribute.inputs['Value']);links.new(position.outputs['Geometry'],attribute.inputs['Geometry']);links.new(attribute.outputs['Geometry'],out.inputs['Geometry'])
        group['bc_coast_motion_fingerprint']=node_signature(group,{})
    modifier=obj.modifiers.get('BC Coast waves')
    if modifier is None:modifier=obj.modifiers.new('BC Coast waves','NODES')
    if modifier.type!='NODES':raise ValueError('사용자 해안 수정자를 보존합니다: '+obj.name)
    modifier.node_group=group
