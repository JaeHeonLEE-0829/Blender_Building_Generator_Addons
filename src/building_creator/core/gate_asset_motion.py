"""Conservative swept bounds for explicit copied gate-mesh parts.

This is a pure planning prerequisite. It never creates or modifies a gate.
The future adapter must still check these bounds against all scene protection.
"""
import math
from building_creator.application.commands.village_assets import validate
from building_creator.core.semantic.spatial import transform_point
from building_creator.core.values import Transform

KEY='org.buildingcreator.gate_motion'
VERSION='1.0.0'


def pose_vertex(point,group,length,kind,inward_sign,opened):
    x,y,z=point
    if not opened:return [x,y,z]
    if kind=='SLIDE':return [x+length+.15,y,z]
    pivot=0 if group=='LEFT' else length;angle=(inward_sign if group=='LEFT' else -inward_sign)*math.pi/2
    c,s=math.cos(angle),math.sin(angle);return [pivot+c*(x-pivot)-s*y,s*(x-pivot)+c*y,z]


def sweep(record,length,kind,inward_sign):
    asset=validate(record).to_dict();mesh=record['realization']
    if kind not in ('SWING','SLIDE') or asset.get('semantic')!='BOUNDARY.'+str(kind) or mesh.get('kind')!='MESH':
        raise ValueError('선택한 대문 종류와 실제 메시 자산이 다릅니다.')
    if type(inward_sign) is not int or inward_sign not in (-1,1) or not math.isfinite(length) or length<=0:
        raise ValueError('대문의 폭과 안쪽 방향을 명시하세요.')
    contract=asset.get('extensions',{}).get(KEY)
    if not isinstance(contract,dict) or set(contract)!={'version','groups'} or contract['version']!=VERSION or not isinstance(contract['groups'],list):
        raise ValueError('대문 움직임의 명시적인 정점 그룹 기록이 필요합니다.')
    groups=contract['groups'];expected={'LEFT','RIGHT'} if kind=='SWING' else {'SLIDE'}
    if len(groups)!=len(mesh['vertices']) or set(groups)!=expected:
        raise ValueError('모든 대문 정점은 지원하는 움직임 그룹 하나에 속해야 합니다.')
    if any(len({groups[i] for i in face})!=1 for face in mesh['faces']):
        raise ValueError('하나의 면을 서로 다른 대문 움직임에 걸쳐 두지 않습니다.')
    if any(groups[a]!=groups[b] for a,b in mesh.get('edges',[])):
        raise ValueError('하나의 모서리를 서로 다른 대문 움직임에 걸쳐 두지 않습니다.')
    adapter=asset.get('adapter_transform') or Transform(space='ASSET').to_dict()
    vertices=[transform_point(v,adapter) for v in mesh['vertices']]
    for (x,y,z),group in zip(vertices,groups):
        if x < -1e-4 or x > length+1e-4 or abs(y)>.2+1e-4 or z < -1e-4:
            raise ValueError('닫힌 대문 메시가 지정된 폭·두께·지면 원점을 벗어납니다.')
        if kind=='SWING' and (group=='LEFT' and x>length/2+1e-4 or group=='RIGHT' and x<length/2-1e-4):
            raise ValueError('여닫이 양쪽 정점은 각각의 회전축 쪽에 있어야 합니다.')
    points=[]
    for (x,y,z),group in zip(vertices,groups):
        if kind=='SLIDE':
            points.extend(((x,y,z),(x+length+.15,y,z)));continue
        pivot=0 if group=='LEFT' else length;vx=x-pivot;direction=inward_sign if group=='LEFT' else -inward_sign
        lo,hi=sorted((0.,direction*math.pi/2));angles=[lo,hi]
        for base in (math.atan2(-y,vx),math.atan2(vx,y)):
            angles.extend(base+k*math.pi for k in range(-2,3) if lo<=base+k*math.pi<=hi)
        for angle in angles:
            c,s=math.cos(angle),math.sin(angle);points.append((pivot+c*vx-s*y,s*vx+c*y,z))
    opened={group:[pose_vertex(p,g,length,kind,inward_sign,True) for p,g in zip(vertices,groups) if g==group] for group in expected}
    return {'kind':kind,'bounds':[[min(v[i] for v in points) for i in range(3)],
                                  [max(v[i] for v in points) for i in range(3)]],
            'vertices':len(vertices),'groups':sorted(expected),
            'opened_x':{group:[min(p[0] for p in pts),max(p[0] for p in pts)] for group,pts in opened.items()}}
