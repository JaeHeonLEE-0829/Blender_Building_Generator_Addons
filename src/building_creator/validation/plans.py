"""Geometry/identity postconditions and measurable performance facts."""
import math


def validate_plan(blueprint,plan):
    if plan.building_id!=blueprint.building_id or plan.input_hash!=blueprint.hash:
        raise ValueError('Plan source manifest mismatch')
    if set(plan.by_id)!=set(blueprint.to_dict()['components']):
        raise ValueError('Generator omitted or invented authoritative components')
    total=0
    for c in plan.components:
        g=c.payload['geometry']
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
        elif g['kind']=='LIGHT':
            if not math.isfinite(g['energy']) or g['energy']<0:
                raise ValueError('Invalid light energy')
        else:
            raise ValueError('Unsupported realization kind')
    return {'components':len(plan.components),'vertices':total,
            'warnings':['OBJECT_BUDGET'] if len(plan.components)>10000 else []}
