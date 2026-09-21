"""Deterministic plane fracture of closed mesh islands; expensive only on request."""
import math


def clip(vertices,faces,axis,limit,keep_less):
    polygons=[]; cap=[]
    def inside(p):
        return p[axis]<=limit+1e-8 if keep_less else p[axis]>=limit-1e-8
    for face in faces:
        points=[vertices[i] for i in face]; output=[]
        for a,b in zip(points,points[1:]+points[:1]):
            ia,ib=inside(a),inside(b)
            if ia:
                output.append(a)
            if ia!=ib:
                t=(limit-a[axis])/(b[axis]-a[axis]); p=[a[i]+t*(b[i]-a[i]) for i in range(3)]
                output.append(p); cap.append(p)
        if len(output)>=3:
            polygons.append(output)
    unique={tuple(round(v,8) for v in p):p for p in cap}
    if len(unique)>=3:
        points=list(unique.values()); center=[sum(p[i] for p in points)/len(points) for i in range(3)]
        u,v=[i for i in range(3) if i!=axis]
        points.sort(key=lambda p:math.atan2(p[v]-center[v],p[u]-center[u]))
        normal_sign=1 if axis in (0,2) else -1
        if normal_sign!=(1 if keep_less else -1):
            points.reverse()
        polygons.append(points)
    result=[]; indices={}; output=[]
    for polygon in polygons:
        face=[]
        for p in polygon:
            key=tuple(round(v,8) for v in p)
            if key not in indices:
                indices[key]=len(result); result.append(list(p))
            if not face or face[-1]!=indices[key]:
                face.append(indices[key])
        if len(face)>1 and face[0]==face[-1]:
            face.pop()
        if len(set(face))>=3:
            output.append(face)
    return result,output


def fracture_mesh(geometry,cuts=(2,2,2),max_fragments=256):
    if geometry.get('kind')!='MESH' or len(cuts)!=3 or any(type(n) is not int or n<1 for n in cuts):
        raise ValueError('Fracture requires mesh geometry and three positive integer cuts')
    if math.prod(cuts)>max_fragments:
        raise ValueError('Fracture budget exceeded')
    vertices=geometry['vertices']; faces=geometry['faces']
    owners={}; islands=[]; remaining=set(range(len(faces)))
    for i,face in enumerate(faces):
        for vertex in face:
            owners.setdefault(vertex,set()).add(i)
    while remaining:
        pending=[min(remaining)]; members=set()
        while pending:
            index=pending.pop()
            if index not in remaining:
                continue
            remaining.remove(index); members.add(index)
            for vertex in faces[index]:
                pending.extend(owners[vertex]&remaining)
        island_faces=[faces[i] for i in sorted(members)]
        used={v for face in island_faces for v in face}
        # Convex islands admit a single cap loop. Fail closed for unsupported concavity.
        for face in island_faces:
            a,b,c=(vertices[i] for i in face[:3])
            u=[b[i]-a[i] for i in range(3)]; v=[c[i]-a[i] for i in range(3)]
            normal=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
            signs=[sum((vertices[index][i]-a[i])*normal[i] for i in range(3)) for index in used]
            if min(signs)<-1e-6 and max(signs)>1e-6:
                raise ValueError('Fracture requires convex mesh islands; split concave source first')
        islands.append(island_faces)
    low=[min(v[i] for v in vertices) for i in range(3)]; high=[max(v[i] for v in vertices) for i in range(3)]
    fragments=[]
    for x in range(cuts[0]):
        for y in range(cuts[1]):
            for z in range(cuts[2]):
                combined_points=[]; combined_faces=[]
                for island_faces in islands:
                    points,polygons=vertices,island_faces
                    for axis,index in enumerate((x,y,z)):
                        a=low[axis]+(high[axis]-low[axis])*index/cuts[axis]
                        b=low[axis]+(high[axis]-low[axis])*(index+1)/cuts[axis]
                        points,polygons=clip(points,polygons,axis,a,False)
                        if not polygons:
                            break
                        points,polygons=clip(points,polygons,axis,b,True)
                    offset=len(combined_points); combined_points.extend(points)
                    combined_faces.extend([[i+offset for i in face] for face in polygons])
                points,polygons=combined_points,combined_faces
                if polygons and len(points)>=4:
                    fragments.append({'kind':'MESH','vertices':points,'faces':polygons,
                        'materials':geometry['materials'][:1],'face_materials':[0]*len(polygons),
                        'rigid_body':{'mass':1.,'collision_shape':'CONVEX_HULL'}})
    if not fragments:
        raise ValueError('Fracture produced no volume')
    return fragments
