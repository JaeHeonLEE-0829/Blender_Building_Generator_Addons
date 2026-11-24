"""Versioned shared-wall spans referenced to existing parcel boundary members.

The span contains references/edge parameters, never a second polygon or free
wall coordinate system. More than two members can partition either side of
one physical fence after an explicitly confirmed parcel topology operation.
"""
import math
from copy import deepcopy
from building_creator.core.values import stable_id,validate_id
from building_creator.core.regions import area,cross

VERSION='1.1.0'
ENVIRONMENT_VERSION='1.27.0'
FIELDS=('owner_id','frame_id','ground_id','region_id')


def extended(fence):
    return fence.get('shared',{}).get('version')==VERSION


def identity(fence,member):
    return member.get('member_id',stable_id('fmem',fence['fence_id'],member['boundary_id']))


def endpoint(data,members,reference):
    from building_creator.core.shared_fences import segment
    if not {'member_id','fraction'}<=set(reference):raise ValueError('공유 담장 끝점의 미지원 참조 형식입니다.')
    member=members.get(reference['member_id']);t=reference['fraction']
    if member is None or type(t) not in (int,float) or not math.isfinite(t) or not 0<=t<=1:raise ValueError('공유 담장 끝점의 경계·비율 참조가 끊어졌습니다: '+str(reference))
    a,b=segment(data,member)
    # Preserve exact authored endpoint values instead of round-tripping0/1.
    if t==0:return list(a)
    if t==1:return list(b)
    return [a[k]+t*(b[k]-a[k]) for k in (0,1)]


def basis(data,fence):
    value=fence['shared'];members={m['member_id']:m for m in value['members']};spine=value['spine']
    a=endpoint(data,members,spine['start']);b=endpoint(data,members,spine['end']);length=math.dist(a,b);sign=spine['normal_sign']
    if type(sign) is not int or sign not in (-1,1) or length<=.01:raise ValueError('공유 담장의 진행 방향·길이가 퇴화했습니다: '+fence['fence_id'])
    return a,b,[-sign*(b[1]-a[1])/length,sign*(b[0]-a[0])/length]


def intervals(data,fence):
    from building_creator.core.shared_fences import segment
    a,b,n=basis(data,fence);length=math.dist(a,b);u=[(b[k]-a[k])/length for k in (0,1)];rows=[]
    for member in fence['shared']['members']:
        x,y=segment(data,member)
        if max(abs(cross(a,b,q)) for q in (x,y))>1e-7:raise ValueError('공유 담장과 같은 직선의 실제 필지 경계가 아닙니다: '+member['member_id'])
        values=[sum((q[k]-a[k])*u[k] for k in (0,1)) for q in (x,y)];lo=max(0,min(values));hi=min(length,max(values))
        if hi-lo<=.01:raise ValueError('공유 담장과 떨어진 경계·점 접촉입니다: '+member['member_id'])
        winding=1 if area(data['parcels'][member['parcel_id']]['polygon'])>0 else -1
        direction=1 if values[1]>values[0] else -1
        rows.append({'member_id':member['member_id'],'parcel_id':member['parcel_id'],'side':winding*direction,'interval':[lo,hi]})
    return length,rows


def validate(data,fence):
    value=fence['shared'];members=value['members'];fid=fence['fence_id']
    if value.get('version')!=VERSION or not 2<=len(members)<=64:raise ValueError('공유 담장 구간 소속은 명시적인1.1형식의2–64경계입니다: '+fid)
    if len({m['member_id'] for m in members})!=len(members):raise ValueError('공유 담장 소속 ID가 중복됐습니다: '+fid)
    seen=set()
    for member in members:
        validate_id(member['member_id'],'fmem');p=data['parcels'].get(member['parcel_id']);key=(member['parcel_id'],tuple(member['points']))
        if p is None or any(p[k]!=fence[k] for k in FIELDS):raise ValueError('공유 담장 소유자·프레임·지면·구역이 다릅니다: '+fid+' / '+member['parcel_id'])
        if key in seen:raise ValueError('공유 담장의 같은 실제 경계를 중복 소유합니다: '+member['member_id'])
        seen.add(key)
    length,rows=intervals(data,fence);sides={}
    for row in rows:
        if row['parcel_id'] in sides and sides[row['parcel_id']]!=row['side']:raise ValueError('하나의 필지가 담장 양쪽을 동시에 소유할 수 없습니다: '+row['parcel_id'])
        sides[row['parcel_id']]=row['side']
    for side in (-1,1):
        end=0
        for row in sorted((v for v in rows if v['side']==side),key=lambda v:(v['interval'][0],v['interval'][1],v['member_id'])):
            lo,hi=row['interval']
            if lo>end+1e-7:raise ValueError('공유 담장의 한쪽 소속에 빈 구간이 있습니다: '+fid+' / '+row['member_id'])
            if lo<end-1e-7:raise ValueError('공유 담장의 같은 쪽 소속이 겹칩니다: '+fid+' / '+row['member_id'])
            end=hi
        if abs(end-length)>1e-7:raise ValueError('공유 담장 양쪽 필지가 전체 구간을 덮지 못합니다: '+fid)
    if sides.get(fence['parcel_id'])!=value['spine']['normal_sign']:raise ValueError('공유 담장 이격의 기준 필지 방향을 보존할 수 없습니다: '+fid)
    return rows


def upgrade(data,fence):
    """Value-only conversion of the exact legacy span; caller owns commit."""
    if extended(fence):validate(data,fence);return deepcopy(fence)
    from building_creator.core.shared_fences import adjacency
    old=fence['shared']
    if set(old)-{'members'}:raise ValueError('공유 담장의 미지 형식을 추측하여 전환하지 않습니다: '+fence['fence_id'])
    a,b,n=adjacency(data,old['members']);result=deepcopy(fence);members=result['shared']['members']
    for member in members:member['member_id']=identity(fence,member)
    p=data['parcels'][members[0]['parcel_id']]
    result['shared'].update(version=VERSION,spine={'start':{'member_id':members[0]['member_id'],'fraction':0},'end':{'member_id':members[0]['member_id'],'fraction':1},'normal_sign':1 if area(p['polygon'])>0 else -1})
    validate(data,result);return result
