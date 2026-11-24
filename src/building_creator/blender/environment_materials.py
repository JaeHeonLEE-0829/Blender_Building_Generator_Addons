"""Versioned environment surfaces; no edits to building/archived foliage materials."""
import bpy
from building_creator.core.values import digest
from building_creator.blender.adapters.execution import material_facts


def cultivation_retirement_candidates(objects):
    """Reuse exact procedural-resource receipts, not an orphan-library sweep."""
    result={'materials':{},'node_groups':{}}
    crops=[o for o in objects if o.get('bc_cultivation_surface')]
    if not crops:return result
    from building_creator.blender.cultivation_runtime import retirement_guard
    from building_creator.blender.coast_materials import _metadata_clean
    from building_creator.blender.adapters.execution import material_fingerprint
    retirement_guard(crops)
    keys={digest(['environment.surface',3,role,expression]) for role in ('farm_soil','farm_dike','farm_crop') for expression in ('ANIME','REALISTIC')}
    for obj in crops:
        for mat in obj.data.materials:
            if mat is None or mat.library or mat.get('bc_material_key') not in keys:continue
            if not _metadata_clean(mat,'materials'):raise ValueError('사용자·미지 메타데이터가 있는 경작 재질을 먼저 보존하세요: '+str(obj.get('bc_cultivation_surface')))
            if mat.get('bc_material_fingerprint')!=material_fingerprint(mat):raise ValueError('직접 수정한 경작 재질을 보존합니다: '+str(obj.get('bc_cultivation_surface')))
            result['materials'][(mat.as_pointer(),mat.session_uid)]=(mat['bc_material_key'],mat['bc_material_fingerprint'])
    return result


def lit_brush(base,role,*,reuse=True):
    """Fork revision 4 cards to receive scene lighting; preserve archived art."""
    from building_creator.blender.adapters.execution import material_fingerprint,stamp_material
    key=digest(['environment.scene_lit_brush',4,role,base.get('bc_material_key')])
    found=next((m for m in bpy.data.materials if m.get('bc_material_key')==key and
                m.get('bc_material_fingerprint')==material_fingerprint(m)),None)
    if reuse and found:return found
    from building_creator.blender.resource_ownership import created
    mat=created('materials',base.copy());mat.name='BC Environment lit '+role;mat['bc_material_key']=key
    nodes,links=mat.node_tree.nodes,mat.node_tree.links
    emission=next(n for n in nodes if n.type=='EMISSION')
    diffuse=nodes.new('ShaderNodeBsdfDiffuse');diffuse.label='Scene-lit brush colour'
    diffuse.location=emission.location;diffuse.inputs['Roughness'].default_value=1.
    color=next(link.from_socket for link in links if link.to_socket==emission.inputs['Color'])
    destinations=[link.to_socket for link in links if link.from_node==emission]
    links.new(color,diffuse.inputs['Color'])
    for target in destinations:links.new(diffuse.outputs[0],target)
    nodes.remove(emission)
    mat['bc_environment_foliage_lighting']=1
    stamp_material(mat)
    return mat


def material(role,expression,*,reuse=True):
    if role.startswith(('coast_','sea_')):
        from building_creator.blender.coast_materials import material as coast_material
        return coast_material(role,expression,reuse=reuse)
    if role.startswith('river_'):
        from building_creator.blender.water_materials import material as water_material
        return water_material(role,expression,reuse=reuse)
    if role.startswith('facility_'):return living_material(role,expression)
    if role not in ('ground','rock','asphalt','sidewalk','curb','retaining','crosswalk_white','farm_soil','farm_dike','farm_crop') and not role.startswith('fence_'):
        return None
    key=digest(['environment.surface',3,role,expression])
    found=next((m for m in bpy.data.materials if m.get('bc_material_key')==key and
                m.get('bc_material_fingerprint')==digest(material_facts(m))),None)
    if reuse and found:return found
    palettes={'ground':((.155,.215,.075,1),(.2,.27,.095,1),(.25,.3,.135,1)),
              'rock':((.12,.145,.15,1),(.31,.34,.33,1),(.5,.49,.44,1)),
              'asphalt':((.052,.062,.07,1),(.058,.068,.076,1),(.064,.074,.082,1)),
              'sidewalk':((.40,.39,.34,1),(.44,.42,.36,1),(.48,.46,.40,1)),
              'curb':((.53,.52,.45,1),(.58,.56,.48,1),(.61,.59,.51,1)),
              'retaining':((.28,.31,.29,1),(.32,.35,.32,1),(.35,.38,.35,1)),
              'crosswalk_white':((.75,.77,.75,1),(.85,.87,.84,1),(.93,.94,.91,1))}
    if role.startswith('fence_'):
        kind,tone=role.split('_')[1:];base={'concrete':(.55,.53,.47),'metal':(.16,.2,.21),'wood':(.43,.23,.1)}[kind]
        factor={'light':1.4,'dark':.45,'red':.85}[tone];color=tuple(min(.9,v*factor) for v in base)
        if tone=='red':color=(color[0]*1.5,color[1]*.6,color[2]*.6)
        palettes[role]=tuple(tuple(min(.95,v*k) for v in color)+(1,) for k in (.85,1,1.1))
    palettes.update(farm_soil=((.12,.065,.025,1),(.20,.115,.045,1),(.27,.17,.08,1)),farm_dike=((.19,.23,.065,1),(.28,.32,.10,1),(.35,.38,.15,1)),farm_crop=((.22,.34,.035,1),(.41,.52,.07,1),(.59,.64,.13,1)))
    colors=palettes[role];anime=expression=='ANIME'
    from building_creator.blender.resource_ownership import created
    mat=created('materials',bpy.data.materials.new('BC Environment '+role));mat.use_nodes=True
    mat['bc_material_key']=key;mat.diffuse_color=colors[1]
    nodes,links=mat.node_tree.nodes,mat.node_tree.links
    shader=next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
    shader.inputs['Roughness'].default_value=.87
    coordinate=nodes.new('ShaderNodeTexCoord')
    noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.085 if role=='ground' else 1.2
    noise.inputs['Detail'].default_value=0 if anime else 4
    links.new(coordinate.outputs['Object'],noise.inputs['Vector'])
    ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.interpolation='CONSTANT' if anime and role in ('ground','rock') else 'EASE'
    ramp.color_ramp.elements[0].position=.3;ramp.color_ramp.elements[0].color=colors[0]
    ramp.color_ramp.elements[1].position=.68;ramp.color_ramp.elements[1].color=colors[2]
    ramp.color_ramp.elements.new(.48).color=colors[1]
    links.new(noise.outputs['Fac'],ramp.inputs['Fac']);links.new(ramp.outputs['Color'],shader.inputs['Base Color'])
    if role=='sidewalk':
        # Metre-sized paving joints, rather than an arbitrary stretched noise.
        pavers=nodes.new('ShaderNodeTexBrick');pavers.offset=0
        pavers.inputs['Scale'].default_value=1
        pavers.inputs['Brick Width'].default_value=1.2;pavers.inputs['Row Height'].default_value=.6
        pavers.inputs['Mortar Size'].default_value=.007
        pavers.inputs['Color1'].default_value=colors[1];pavers.inputs['Color2'].default_value=colors[2]
        pavers.inputs['Mortar'].default_value=colors[0]
        links.new(coordinate.outputs['Object'],pavers.inputs['Vector']);links.new(pavers.outputs['Color'],shader.inputs['Base Color'])
    if not anime:
        grain=nodes.new('ShaderNodeTexNoise');grain.inputs['Scale'].default_value=85 if role in ('asphalt','rock') else 22
        grain.inputs['Detail'].default_value=3
        links.new(coordinate.outputs['Object'],grain.inputs['Vector'])
        bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.3
        bump.inputs['Distance'].default_value=.012 if role=='rock' else .004
        links.new(grain.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    mat['bc_material_fingerprint']=digest(material_facts(mat))
    return mat


def living_material(role,expression):
    anime=expression=='ANIME'
    colors=({
        'facility_body':(.39,.45,.48,1),'facility_red':(.68,.045,.035,1),'facility_blue':(.045,.18,.46,1),
        'facility_dark':(.022,.030,.038,1),'facility_metal':(.28,.34,.38,1),'facility_wood':(.42,.19,.075,1),
        'facility_label':(.92,.93,.85,1),'facility_screen':(.28,.64,.82,1),'facility_glass':(.66,.79,.85,1),
        'facility_plinth':(.39,.40,.37,1),'facility_lamp_on':(.92,.94,.88,1),'facility_lamp_off':(.89,.91,.86,1),
    } if anime else {
        'facility_body':(.32,.37,.39,1),'facility_red':(.53,.035,.025,1),'facility_blue':(.035,.13,.34,1),
        'facility_dark':(.018,.024,.029,1),'facility_metal':(.22,.27,.29,1),'facility_wood':(.34,.155,.06,1),
        'facility_label':(.85,.86,.78,1),'facility_screen':(.25,.55,.7,1),'facility_glass':(.6,.72,.77,1),
        'facility_plinth':(.33,.34,.31,1),'facility_lamp_on':(.85,.87,.82,1),'facility_lamp_off':(.85,.87,.82,1),
    })
    if role not in colors:raise ValueError('지원하지 않는 생활시설 재질입니다: '+role)
    key=digest(['environment.living',2 if role=='facility_glass' else 1,role,expression]);found=next((m for m in bpy.data.materials if m.get('bc_material_key')==key and m.get('bc_material_fingerprint')==digest(material_facts(m))),None)
    if found:return found
    base=colors[role]
    from building_creator.blender.resource_ownership import created
    mat=created('materials',bpy.data.materials.new('BC Living '+role));mat.use_nodes=True;mat['bc_material_key']=key;mat.diffuse_color=base
    nodes,links=mat.node_tree.nodes,mat.node_tree.links
    shader=next(n for n in nodes if n.type=='BSDF_PRINCIPLED');shader.inputs['Base Color'].default_value=base;shader.inputs['Roughness'].default_value=.50 if anime else .62
    if role=='facility_metal':shader.inputs['Metallic'].default_value=.75;shader.inputs['Roughness'].default_value=.24 if anime else .34
    if role=='facility_plinth':shader.inputs['Roughness'].default_value=.72 if anime else .84
    if role=='facility_glass':
        # Raster-visible interior without enabling costly scene ray tracing.
        # New material key preserves existing saved materials and user edits.
        shader.inputs['Alpha'].default_value=.12;shader.inputs['Roughness'].default_value=.14 if anime else .08
    if role=='facility_lamp_on':shader.inputs['Emission Color'].default_value=base;shader.inputs['Emission Strength'].default_value=2.2 if anime else 1.8
    if role=='facility_screen':shader.inputs['Emission Color'].default_value=base;shader.inputs['Emission Strength'].default_value=.85 if anime else .6
    if anime and role=='facility_wood':
        tex=nodes.new('ShaderNodeTexNoise');tex.inputs['Scale'].default_value=18;tex.inputs['Detail'].default_value=1
        bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.06;bump.inputs['Distance'].default_value=.002;links.new(tex.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    elif not anime and role not in ('facility_glass','facility_lamp_on','facility_screen'):
        coord=nodes.new('ShaderNodeTexCoord')
        tex=nodes.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value=18. if role=='facility_wood' else (28. if role in ('facility_metal','facility_plinth') else 14.)
        tex.inputs['Detail'].default_value=4.
        links.new(coord.outputs['Object'],tex.inputs['Vector'])
        ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.interpolation='EASE'
        ramp.color_ramp.elements[0].position=.28;ramp.color_ramp.elements[0].color=(max(0.,base[0]*.86),max(0.,base[1]*.86),max(0.,base[2]*.86),1.)
        ramp.color_ramp.elements[1].position=.72;ramp.color_ramp.elements[1].color=(min(1.,base[0]*1.10),min(1.,base[1]*1.10),min(1.,base[2]*1.10),1.)
        ramp.color_ramp.elements.new(.50).color=base
        links.new(tex.outputs['Fac'],ramp.inputs['Fac']);links.new(ramp.outputs['Color'],shader.inputs['Base Color'])
        rough=nodes.new('ShaderNodeMapRange');rough.clamp=True
        rough.inputs['From Min'].default_value=.25;rough.inputs['From Max'].default_value=.75
        lo,hi=(.24,.44) if role=='facility_metal' else (.72,.92) if role=='facility_plinth' else (.58,.82) if role=='facility_wood' else (.48,.74)
        rough.inputs['To Min'].default_value=lo;rough.inputs['To Max'].default_value=hi
        links.new(tex.outputs['Fac'],rough.inputs['Value']);links.new(rough.outputs['Result'],shader.inputs['Roughness'])
        bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.14 if role in ('facility_wood','facility_plinth') else .08;bump.inputs['Distance'].default_value=.002
        links.new(tex.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    mat['bc_material_fingerprint']=digest(material_facts(mat));return mat
