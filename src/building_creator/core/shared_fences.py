"""One Environment.fences attachment, two explicit parcel boundary references."""
import math
from building_creator.core.values import stable_id,validate_id,digest
from building_creator.core.frames import point
from building_creator.core.regions import area,cross,overlap
from building_creator.core.parcels import world_polygon,contains_polygon

VERSION='1.11.0'
FIELDS=('ground_id','frame_id','owner_id','region_id')

def member(d,pid,index):
    from copy import deepcopy
    p=d['parcels'].get(pid)
    if p is None or type(index) is not int or not 0<=index<len(p['polygon']):raise ValueError('기존 필지·경계 구간을 명시적으로 선택하세요: '+pid)
    ids=[p['point_ids'][index],p['point_ids'][(index+1)%len(p['point_ids'])]]
    return {'parcel_id':pid,'points':ids,'boundary_id':stable_id('pedge',pid,*ids),'boundary_snapshot':{k:deepcopy(p[k]) for k in ('polygon','point_ids')}}

def segment(d,m):
    p=d['parcels'].get(m['parcel_id'])
    if not p or m['boundary_snapshot']!={k:p[k] for k in ('polygon','point_ids')}:raise ValueError('공유 담장을 보존할 수 없는 필지 경계·분할·병합입니다: '+m['parcel_id'])
    from building_creator.core.fences import edges
    if tuple(m['points']) not in edges(p) or m['boundary_id']!=stable_id('pedge',m['parcel_id'],*m['points']):raise ValueError('공유 경계 점·구간 참조가 끊어졌습니다: '+m['parcel_id'])
    return [p['polygon'][p['point_ids'].index(k)] for k in m['points']]

def adjacency(d,members):
    if len(members)!=2 or members[0]['parcel_id']==members[1]['parcel_id']:raise ValueError('서로 다른 두 필지의 경계를 명시적으로 선택하세요.')
    ids=[m['parcel_id'] for m in members]
    if any(pid not in d['parcels'] for pid in ids):raise ValueError('공유 담장의 필지 참조가 끊어졌습니다: '+' / '.join(ids))
    pa,pb=[d['parcels'][pid] for pid in ids]
    if any(pa[k]!=pb[k] for k in FIELDS):raise ValueError('다른 소유자·프레임·지면·구역의 공동 편집은 지원하지 않습니다: '+' / '.join(ids))
    a,b=segment(d,members[0]);x,y=segment(d,members[1]);L=math.dist(a,b)
    # Full edge-to-edge sharing is deliberate. Partial overlap is never silently
    # extended, split, snapped, or consumed from the neighbor's boundary.
    if max(abs(cross(a,b,x)),abs(cross(a,b,y)))>1e-7:raise ValueError('선택 구간이 같은 실제 공유 경계가 아닙니다: '+' / '.join(m['boundary_id'] for m in members))
    u=[(b[i]-a[i])/L for i in (0,1)];ts=[sum((q[i]-a[i])*u[i] for i in (0,1)) for q in (x,y)];shared=max(0,min(L,max(ts))-max(0,min(ts)))
    if shared<=.01:raise ValueError('떨어진 경계·점 접촉은 공유 구간이 아닙니다: '+' / '.join(ids))
    if not ((math.dist(a,x)<1e-7 and math.dist(b,y)<1e-7) or (math.dist(a,y)<1e-7 and math.dist(b,x)<1e-7)):
        raise ValueError('부분 공유 경계는 아직 지원하지 않습니다. 겹침 %.3fm / 경계 %.3f·%.3fm: %s'%(shared,L,math.dist(x,y),' / '.join(m['boundary_id'] for m in members)))
    # Valid, disjoint parcels must occupy opposite sides, including reversed
    # polygon windings. Test a small inward point rather than infer winding.
    n=[-(b[1]-a[1])/L,(b[0]-a[0])/L];n=[v*(1 if area(pa['polygon'])>0 else -1) for v in n]
    from building_creator.core.environment import polygon_distance
    q=[(a[i]+b[i])/2+n[i]*.01 for i in (0,1)]
    if polygon_distance(*q,pb['polygon'])<0:raise ValueError('두 필지가 공유 경계의 같은 쪽에 있습니다: '+' / '.join(ids))
    return a,b,n

def boundary(d,f):
    from building_creator.core.shared_boundary_spans import extended,basis
    return basis(d,f) if extended(f) else adjacency(d,f['shared']['members'])


def layout(d,f):
    from building_creator.core.fences import rectangle
    a,b,n=boundary(d,f);eid,e=next(iter(f['edges'].items()));L=math.dist(a,b);u=[(b[i]-a[i])/L for i in (0,1)];length=L-.5
    if length<.5:raise ValueError('공유 담장의 양 끝 여유 0.25m와 최소 패널/마감 길이가 부족합니다: '+eid)
    if e['omitted']:return []
    at=lambda t:[a[i]+u[i]*(t+.25)+n[i]*e['inset'] for i in (0,1)]
    parts=[]
    def add(role,key,lo,hi):
        x,y=at(lo),at(hi);foot_a=at(lo-.02);foot_b=at(hi+.02)
        parts.append({'part_id':stable_id('fpart',f['fence_id'],(eid,key)),'edge_id':eid,'role':role,'kit':e['kit'],'material':e['material'],'height':e['height'],'mode':e['mode'],'a':x,'b':y,'length':hi-lo,'footprint':rectangle(foot_a,foot_b,.12)})
    count=max(1,math.ceil(length/2.5));step=length/count
    if step-.2<.3:raise ValueError('공유 담장 패널은 0.3m 이상이어야 합니다.')
    add('END','start',-.1,.1)
    for i in range(count):
        add('PANEL',('panel',i),i*step+.1,(i+1)*step-.1)
        if i:add('POST',('post',i),i*step-.1,i*step+.1)
    add('END','end',length-.1,length+.1)
    if len(parts)>1024:raise ValueError('공유 담장 부품은 1,024개 이하입니다.')
    return parts

def contains(d,f,poly):
    return abs(area(poly))-sum(overlap(d['parcels'][pid]['polygon'],poly) for pid in dict.fromkeys(m['parcel_id'] for m in f['shared']['members']))<=1e-7

def token(d,f):
    from building_creator.core.fences import _support_token
    from building_creator.core.shared_boundary_spans import extended
    members=sorted(f['shared']['members'],key=lambda m:m['member_id']) if extended(f) else f['shared']['members']
    return digest([_support_token(d,{**f,'parcel_id':m['parcel_id']}) for m in members])

def validate(d,fid,f):
    from building_creator.core.fences import validate_parts,collisions,layout as any_layout,access,rectangle
    if d['version'] not in (VERSION,'1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):raise ValueError('공유 담장에는 Environment 1.11 전환이 필요합니다: '+fid)
    if any(edge.get('joint_style','SEPARATE') != 'SEPARATE' for edge in f['edges'].values()):
        raise ValueError('공유 담장은 독립 연결 기둥만 지원합니다: '+fid)
    members=f['shared']['members']
    from building_creator.core.shared_boundary_spans import extended,validate as validate_span
    if extended(f):
        if d['version'] not in ('1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):raise ValueError('여러 필지 공유 담장에는 명시적인 Environment1.27 전환이 필요합니다: '+fid)
        validate_span(d,f)
    else:adjacency(d,members)
    if f['fence_id']!=fid or (f['parcel_id']!=members[0]['parcel_id'] if not extended(f) else f['parcel_id'] not in {m['parcel_id'] for m in members}):raise ValueError('공유 담장 ID·기준 필지 참조가 일치하지 않습니다: '+fid)
    if f.get('gate'):raise ValueError('공유 구간 대문은 지원하지 않습니다: '+fid+' / '+' / '.join(m['parcel_id'] for m in members))
    p=d['parcels'][f['parcel_id']]
    if f['boundary_snapshot']!={k:p[k] for k in ('polygon','point_ids')} or any(f[k]!=p[k] for k in FIELDS):raise ValueError('공유 담장 소유권·경계 참조가 다릅니다: '+fid)
    if len(f['edges'])!=1:raise ValueError('공유 담장은 명시적으로 선택한 한 경계만 소유합니다: '+fid)
    eid,e=next(iter(f['edges'].items()));validate_id(eid,'fed')
    if (e['points']!=members[0]['points'] if not extended(f) else not any(m['parcel_id']==f['parcel_id'] and e['points']==m['points'] for m in members)):raise ValueError('공유 담장 경계 ID가 다릅니다: '+eid)
    if e['kit'] not in ('CONCRETE','METAL','WOOD') or e['material'] not in ('LIGHT','DARK','RED') or e['mode'] not in ('FOLLOW','STEP') or not .5<=e['height']<=2 or not -2<=e['inset']<=2 or type(e['omitted']) is not bool:raise ValueError('공유 담장 높이 0.5–2m·이격 -2–2m·키트·재질·경사·생략 설정이 범위 밖입니다: '+fid)
    if f['support_token']!=token(d,f):raise ValueError('공유 담장 양쪽의 보호 지면 의존성이 달라집니다: '+fid)
    parts=layout(d,f);validate_parts(f,parts);collisions(d,f,parts)
    a,b,_=boundary(d,f)
    for oid,other in d.get('fences',{}).items():
        if oid==fid:continue
        if other.get('shared'):
            x,y,_=boundary(d,other)
            frame=d['frames'][f['frame_id']];oframe=d['frames'][other['frame_id']];x,y=[point(frame,point(oframe,q),inverse=True) for q in (x,y)]
            if max(abs(cross(a,b,x)),abs(cross(a,b,y)))<1e-7:
                axis=max(range(2),key=lambda i:abs(b[i]-a[i]));length=min(max(a[axis],b[axis]),max(x[axis],y[axis]))-max(min(a[axis],b[axis]),min(x[axis],y[axis]))
                if length>.01:raise ValueError('같은 공유 경계의 중복 담장입니다: '+fid+' / '+oid)
        others=any_layout(d,other);access(d,other,others)
        for op in others:
            u=[(op['b'][i]-op['a'][i])/op['length'] for i in (0,1)]
            poly=op.get('clearance_polygon') or rectangle([op['a'][i]-u[i]*.02 for i in (0,1)],[op['b'][i]+u[i]*.02 for i in (0,1)],.12)
            frame=d['frames'][f['frame_id']];oframe=d['frames'][other['frame_id']];poly=[point(frame,point(oframe,q),inverse=True) for q in poly]
            if any(overlap(v['footprint'],poly)>1e-7 for v in parts):raise ValueError('기존 담장·기둥·대문/부착물과 겹칩니다. 자동 변경하지 않습니다: '+fid+' / '+oid+' / '+op['part_id'])
