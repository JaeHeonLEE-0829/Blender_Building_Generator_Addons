"""Geometry/identity postconditions and measurable performance facts."""
import math


def validate_mesh_layers(g):
    faces=g['faces'];vertices=g['vertices'];maps=g.get('uv_maps',{})
    if not isinstance(maps,dict):raise ValueError('Invalid copied UV maps')
    for name,values in maps.items():
        if not isinstance(name,str) or not name or len(values)!=len(faces) or any(len(uvs)!=len(face) or
                any(len(uv)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in uv) for uv in uvs)
                for face,uvs in zip(faces,values)):raise ValueError('Invalid copied UV map: '+str(name))
    for field in ('uv_active','uv_render'):
        if g.get(field) is not None and g[field] not in maps:raise ValueError('Copied UV selection is missing: '+field)
    edges=g.get('edges',[])
    if any(len(e)!=2 or e[0]==e[1] or any(type(i) is not int or not 0<=i<len(vertices) for i in e) for e in edges):raise ValueError('Invalid copied mesh edges')
    if len({tuple(sorted(e)) for e in edges})!=len(edges):raise ValueError('Duplicate copied mesh edge')
    sizes={'POINT':len(vertices),'EDGE':len(edges),'FACE':len(faces),'CORNER':sum(map(len,faces))}
    layouts={'FLOAT':('value',1),'INT':('value',1),'INT8':('value',1),'BOOLEAN':('value',1),'FLOAT_VECTOR':('vector',3),
             'FLOAT2':('vector',2),'FLOAT_COLOR':('color',4),'BYTE_COLOR':('color',4)}
    names=set(maps)
    for item in g.get('attributes',[]):
        if not isinstance(item,dict) or set(item)!={'name','type','domain','field','values'}:raise ValueError('Invalid copied mesh attribute')
        name=item['name'];kind=item['type'];domain=item['domain']
        if not isinstance(name,str) or not name or name.startswith('.') or name in names or name in ('position','material_index','sharp_face','bc_component_index'):
            raise ValueError('Copied attribute name conflicts with native identity: '+str(name))
        names.add(name)
        if kind not in layouts or domain not in sizes or item['field']!=layouts[kind][0] or len(item['values'])!=sizes[domain]:raise ValueError('Invalid copied attribute layout: '+name)
        for value in item['values']:
            width=layouts[kind][1];values=[value] if width==1 else value
            if not isinstance(values,list) or len(values)!=width or any(type(v) not in (bool,int,float) or not math.isfinite(v) for v in values):raise ValueError('Invalid copied attribute value: '+name)
            if kind in ('INT','INT8') and (type(value) is not int or not (-128<=value<=127 if kind=='INT8' else -2147483648<=value<=2147483647)):raise ValueError('Invalid copied integer attribute: '+name)
            if kind=='BOOLEAN' and type(value) is not bool:raise ValueError('Invalid copied Boolean attribute: '+name)


def validate_geometry(g):
    """Existing plan geometry postconditions, also used for portable sources."""
    total=0
    if g['kind']=='MESH':
        vertices=g['vertices']; faces=g['faces']; total+=len(vertices)
        if not vertices or not faces or len(g['face_materials'])!=len(faces):
            raise ValueError('Empty or partial mesh realization')
        if any(len(v)!=3 or not all(math.isfinite(x) for x in v) for v in vertices):
            raise ValueError('Invalid geometry coordinate')
        if any(len(f)<3 or any(type(i) is not int or i<0 or i>=len(vertices) for i in f) for f in faces):
            raise ValueError('Invalid face topology')
        if any(i<0 or i>=len(g['materials']) for i in g['face_materials']):
            raise ValueError('Invalid material binding')
        if 'smooth_faces' in g and (len(g['smooth_faces'])!=len(faces) or
                                   any(type(v) is not bool for v in g['smooth_faces'])):
            raise ValueError('Invalid face shading data')
        if 'surface_trim_rows' in g and (len(g['surface_trim_rows'])!=len(faces) or
                any(type(v) is not int or v<0 or v>=g.get('appearance',{}).get('material.trim_rows',6)
                    for v in g['surface_trim_rows'])):
            raise ValueError('Invalid trim strip assignments')
        for key,size in (('corner_uvs',2),('corner_normals',3)):
            if key in g:
                values=g[key]
                if len(values)!=len(faces) or any(len(items)!=len(face) or
                    any(len(v)!=size or not all(math.isfinite(x) for x in v) for v in items)
                    for face,items in zip(faces,values)):
                    raise ValueError('Invalid face-corner data: '+key)
        validate_mesh_layers(g)
    elif g['kind']=='LIGHT':
        if not math.isfinite(g['energy']) or g['energy']<0:
            raise ValueError('Invalid light energy')
    else:
        raise ValueError('Unsupported realization kind')
    return total


def validate_plan(blueprint,plan):
    if plan.building_id!=blueprint.building_id or plan.input_hash!=blueprint.hash:
        raise ValueError('Plan source manifest mismatch')
    if set(plan.by_id)!=set(blueprint.to_dict()['components']):
        raise ValueError('Generator omitted or invented authoritative components')
    total=sum(validate_geometry(c.payload['geometry']) for c in plan.components)
    return {'components':len(plan.components),'vertices':total,
            'warnings':['OBJECT_BUDGET'] if len(plan.components)>10000 else []}
