"""Pure conservative clipping of one closed convex user mesh.

This is a geometry primitive, not yet connected to an authoring workflow.
It never modifies its input and refuses data it cannot preserve exactly.
"""
from collections import Counter
from copy import deepcopy
import math

from building_creator.core.fence_seams import distance
from building_creator.validation.plans import validate_geometry


def clip_convex(mesh, plane, *, cap_material=None):
    """Clip a closed convex mesh, interpolating supported source layers.

    New cap UVs use the explicit plane tangent and global Z. Unsupported mesh
    layers, non-convex topology, and ambiguous or degenerate cuts are rejected.
    """
    original=deepcopy(mesh);validate_geometry(original)
    if any(a['domain'] not in ('POINT','FACE') for a in original.get('attributes',[])):
        raise ValueError('변·코너 사용자 속성은 안전한 절단 지원 전까지 보존합니다.')
    allowed={'kind','vertices','faces','edges','materials','face_materials','material_resources','uv_maps','uv_active','uv_render','corner_uvs','corner_normals','smooth_faces','attributes'}
    if set(original)-allowed:raise ValueError('미지 메시 데이터는 안전한 절단 지원 전까지 보존합니다: '+', '.join(sorted(set(original)-allowed)))
    if plane.get('sign') not in (-1,1) or len(plane.get('a',()))!=2 or len(plane.get('b',()))!=2 or any(not math.isfinite(v) for v in (*plane['a'],*plane['b'])):raise ValueError('유효한 절단 경계가 필요합니다.')
    if {'\0corner','\0normal'} & set(original.get('uv_maps',{})):raise ValueError('지원하지 않는 UV 이름을 보존합니다.')
    if cap_material is None:
        if len(set(original['face_materials']))!=1:raise ValueError('여러 재질의 새 절단면 재질을 명시적으로 선택하세요.')
        cap_material=original['face_materials'][0]
    if type(cap_material) is not int or not 0<=cap_material<len(original['materials']):raise ValueError('절단면 재질이 기존 자원 범위 밖입니다.')
    for attr in original.get('attributes',[]):
        if attr['domain']=='FACE' and any(v!=attr['values'][0] for v in attr['values'][1:]):raise ValueError('서로 다른 면 속성으로 새 절단면 값을 추측하지 않습니다: '+attr['name'])
    faces=original['faces'];vertices=original['vertices'];edge_count=Counter(tuple(sorted((a,b))) for face in faces for a,b in zip(face,face[1:]+face[:1]))
    if 'edges' in original and set(map(lambda e:tuple(sorted(e)),original['edges']))!=set(edge_count):raise ValueError('면에 속하지 않는 독립 변을 보존합니다.')
    directed=Counter((a,b) for face in faces for a,b in zip(face,face[1:]+face[:1]))
    if any(n!=2 for n in edge_count.values()) or any(directed[a,b]!=1 or directed[b,a]!=1 for a,b in edge_count):raise ValueError('방향이 일치하는 닫힌 매니폴드 메시만 절단할 수 있습니다.')
    # Every face must bound the complete solid on one side. This rejects
    # concave solids, coplanar degenerate faces and inconsistent winding.
    for face in faces:
        a,b,c=(vertices[face[i]] for i in (0,1,2));u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
        n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];length=math.sqrt(sum(x*x for x in n))
        if length<1e-10:raise ValueError('퇴화된 사용자 메시 면은 절단하지 않습니다.')
        signs=[sum(n[i]*(p[i]-a[i]) for i in range(3))/length for p in vertices]
        if max(signs)>1e-8:raise ValueError('오목하거나 면 방향이 뒤집힌 사용자 메시는 임의로 절단하지 않습니다.')
        if any(abs(signs[i])>1e-8 for i in face):raise ValueError('평면이 아닌 사용자 면은 절단하지 않습니다.')
        for i in range(len(face)):
            x,y,z=(vertices[face[(i+j)%len(face)]] for j in range(3));v1=[y[k]-x[k] for k in range(3)];v2=[z[k]-y[k] for k in range(3)]
            turn=[v1[1]*v2[2]-v1[2]*v2[1],v1[2]*v2[0]-v1[0]*v2[2],v1[0]*v2[1]-v1[1]*v2[0]]
            if sum(turn[k]*n[k] for k in range(3)) < -1e-10:raise ValueError('오목한 사용자 면은 임의로 절단하지 않습니다.')
    ds=[distance(plane,v) for v in vertices]
    if all(x>=0 for x in ds):return original
    if not any(x>0 for x in ds):raise ValueError('절단 후 남는 사용자 메시가 없습니다.')
    if any(abs(x)<1e-10 for x in ds):raise ValueError('절단면과 기존 꼭짓점이 겹칩니다. 명시적 재편집이 필요합니다.')
    points=deepcopy(vertices);crossings={};cap=set();outfaces=[];outuv={name:[] for name in original.get('uv_maps',{})};outcorner=[];outnormals=[];outmaterials=[];smooth=[]
    point_attributes=[deepcopy(a) for a in original.get('attributes',[]) if a['domain']=='POINT']
    face_attributes=[{**deepcopy(a),'values':[]} for a in original.get('attributes',[]) if a['domain']=='FACE']
    def intersection(i,j):
        key=tuple(sorted((i,j)))
        if key not in crossings:
            t=ds[i]/(ds[i]-ds[j]);crossings[key]=len(points);points.append([vertices[i][k]+t*(vertices[j][k]-vertices[i][k]) for k in range(3)])
            for attr in point_attributes:
                left,right=attr['values'][i],attr['values'][j]
                if attr['type'] in ('INT','INT8','BOOLEAN'):
                    if left!=right:raise ValueError('서로 다른 정수·불리언 점 속성은 보간하지 않습니다: '+attr['name'])
                    new=left
                elif isinstance(left,list):new=[left[k]+t*(right[k]-left[k]) for k in range(len(left))]
                else:new=left+t*(right-left)
                attr['values'].append(new)
        cap.add(crossings[key]);return crossings[key]
    def mix(a,b,t):return [a[k]+t*(b[k]-a[k]) for k in range(len(a))]
    for fi,face in enumerate(faces):
        values={name:rows[fi] for name,rows in original.get('uv_maps',{}).items()}
        if 'corner_uvs' in original:values['\0corner']=original['corner_uvs'][fi]
        if 'corner_normals' in original:values['\0normal']=original['corner_normals'][fi]
        result=[];layers={name:[] for name in values}
        for k,(i,j) in enumerate(zip(face,face[1:]+face[:1])):
            if ds[i]>0:
                result.append(i)
                for name,row in values.items():layers[name].append(deepcopy(row[k]))
            if (ds[i]>0)!=(ds[j]>0):
                result.append(intersection(i,j));t=ds[i]/(ds[i]-ds[j])
                for name,row in values.items():
                    value=mix(row[k],row[(k+1)%len(face)],t)
                    if name=='\0normal':
                        length=math.sqrt(sum(x*x for x in value));value=[x/length for x in value] if length else [0,0,0]
                    layers[name].append(value)
        if len(result)>=3:
            outfaces.append(result);outmaterials.append(original['face_materials'][fi])
            if 'smooth_faces' in original:smooth.append(original['smooth_faces'][fi])
            for attr in face_attributes:
                source=next(v for v in original['attributes'] if v['name']==attr['name']);attr['values'].append(deepcopy(source['values'][fi]))
            for name in outuv:outuv[name].append(layers[name])
            if 'corner_uvs' in original:outcorner.append(layers['\0corner'])
            if 'corner_normals' in original:outnormals.append(layers['\0normal'])
    if len(cap)<3:raise ValueError('절단면을 닫을 수 없습니다.')
    a,b=plane['a'],plane['b'];tangent=[b[i]-a[i] for i in (0,1)];length=math.hypot(*tangent)
    if length<1e-10:raise ValueError('절단 경계가 퇴화했습니다.')
    tangent=[x/length for x in tangent];center=[sum(points[i][k] for i in cap)/len(cap) for k in range(3)]
    capface=sorted(cap,key=lambda i:math.atan2(points[i][2]-center[2],sum((points[i][k]-center[k])*tangent[k] for k in (0,1))))
    if plane['sign']<0:capface.reverse()
    outfaces.append(capface);outmaterials.append(cap_material)
    if 'smooth_faces' in original:smooth.append(False)
    capuv=[[sum((points[i][k]-a[k])*tangent[k] for k in (0,1)),points[i][2]] for i in capface]
    for name in outuv:outuv[name].append(deepcopy(capuv))
    if 'corner_uvs' in original:outcorner.append(deepcopy(capuv))
    if 'corner_normals' in original:outnormals.append([[plane['sign']*tangent[1],-plane['sign']*tangent[0],0] for _ in capface])
    for attr in face_attributes:
        source=next(v for v in original['attributes'] if v['name']==attr['name']);attr['values'].append(deepcopy(source['values'][0]))
    used=sorted({i for face in outfaces for i in face});mapping={v:i for i,v in enumerate(used)}
    result={**original,'vertices':[points[i] for i in used],'faces':[[mapping[i] for i in face] for face in outfaces],'face_materials':outmaterials}
    if 'edges' in original:result['edges']=[list(edge) for edge in sorted({tuple(sorted((a,b))) for face in result['faces'] for a,b in zip(face,face[1:]+face[:1])})]
    if 'uv_maps' in original:result['uv_maps']=outuv
    if 'corner_uvs' in original:result['corner_uvs']=outcorner
    if 'corner_normals' in original:result['corner_normals']=outnormals
    if 'smooth_faces' in original:result['smooth_faces']=smooth
    if 'attributes' in original:
        lookup={a['name']:a for a in point_attributes+face_attributes}
        for attr in point_attributes:attr['values']=[attr['values'][i] for i in used]
        result['attributes']=[lookup[a['name']] for a in original['attributes']]
    check=Counter(tuple(sorted((a,b))) for face in result['faces'] for a,b in zip(face,face[1:]+face[:1]))
    if any(n!=2 for n in check.values()):raise ValueError('절단 결과의 닫힌 경계를 확인할 수 없습니다.')
    validate_geometry(result);return result
