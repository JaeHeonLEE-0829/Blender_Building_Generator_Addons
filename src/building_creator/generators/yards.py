"""Closed paving shell on the captured ground triangles. Pure plan data."""
def geometry(yard):
    from building_creator.core.values import digest
    vertices=[];faces=[];indices={};edges={}
    def vertex(v):
        key=tuple(round(x,10) for x in v)
        if key not in indices:indices[key]=len(vertices);vertices.append(list(v))
        return indices[key]
    for triangle in yard['surface']:
        top=[vertex([v[0],v[1],v[2]+.025]) for v in triangle];bottom=[vertex([v[0],v[1],v[2]-.05]) for v in triangle]
        faces.extend([top,list(reversed(bottom))])
        for a,b,lo,hi in zip(top,top[1:]+top[:1],bottom,bottom[1:]+bottom[:1]):
            key=tuple(sorted((a,b)));edges.setdefault(key,[]).append([a,lo,hi,b])
    for values in edges.values():
        if len(values)==1:faces.extend(values)
    result={'kind':'ENV_MESH','vertices':vertices,'faces':faces,'materials':[yard['material']],'face_materials':[0]*len(faces),'yard_id':yard['yard_id'],'surface_hash':yard['surface_hash']}
    from building_creator.core.industrial_clearance import KEY,markings
    value=yard.get('extensions',{}).get(KEY)
    if value is not None:
        paint=markings(yard,value);offset=len(vertices);result['industrial_paint_start']=offset;result['industrial_paint_radius']=paint['outer_radius'];result['industrial_clearance_height']=paint['height']
        vertices.extend(paint['vertices']);faces.extend([[i+offset for i in f] for f in paint['faces']]);result['materials'].append('marking');result['face_materials'].extend([1]*len(paint['faces']))
    return result
