"""Asset spatial inspection and candidate requirements, without Blender access.

Geometry, anchors, ports, clearance and size limits remain in the existing
Asset document. The inspection is a projection, not another asset authority.
"""
import math
from copy import deepcopy
from building_creator.core.values import Transform,stable_id

KEY='org.buildingcreator.asset_spatial'
VERSION='1.0.0'
PROFILES=('PROP','LINEAR','GATE','POLE','VENDING')


def declared_profile(document,requested=None):
    """A versioned inspection contract, containing no alternate coordinates."""
    implied=kind(document['semantic']);record=document.get('extensions',{}).get(KEY)
    reasons=[];declared=None
    if record is not None:
        if not isinstance(record,dict) or record.get('version')!=VERSION:reasons.append('spatial_contract_version')
        elif set(record)-{'version','profile'} or record.get('profile') not in PROFILES:reasons.append('spatial_contract_fields')
        else:declared=record['profile']
    if requested is not None and requested not in PROFILES:raise ValueError('Unknown requested asset spatial profile')
    if declared and (implied and implied!=declared or requested and requested!=declared):reasons.append('spatial_contract_profile_conflict')
    return implied or requested or declared,reasons


def kind(semantic):
    if semantic in ('BOUNDARY.SWING','BOUNDARY.SLIDE'):return 'GATE'
    if semantic.startswith(('BOUNDARY.','UTILITY.WIRE.')):return 'LINEAR'
    if semantic.startswith('LIVING.POLE_'):return 'POLE'
    if semantic.startswith('LIVING.VENDING_'):return 'VENDING'
    if semantic.startswith('LIVING.'):return 'PROP'
    return None


def transform(t,p):
    """Same declared scale, quaternion, translation order as Asset realization."""
    from building_creator.core.semantic.spatial import transform_point
    Transform.from_dict(t)
    return transform_point(p,t)


def requirements(document,profile=None):
    """Missing essential contracts exclude candidates; legacy data is not edited."""
    profile,reasons=declared_profile(document,profile)
    if profile is None:return reasons
    anchors=document['anchors'];ports=document['ports'];clearances=document['clearance']
    ground=[a for a in anchors if a['role'].startswith('GROUND.') or profile=='LINEAR' and a['role']=='LINE.START']
    if not ground:reasons.append('spatial_ground_anchor_required')
    elif not any(math.dist(a['transform']['position'],[0,0,0])<=1e-7 for a in ground):reasons.append('spatial_ground_anchor_origin')
    bounds=document['compatibility'].get('size_range',{})
    if not all(len(bounds.get(k,[]))==3 for k in ('min','max')):reasons.append('spatial_size_range_required')
    def count(port_type):return sum(p['type']==port_type for p in ports)
    if profile=='LINEAR' or profile=='GATE':
        port_type='UTILITY.POWER' if document['semantic']=='UTILITY.WIRE.POWER' else 'UTILITY.TELECOM' if document['semantic']=='UTILITY.WIRE.TELECOM' else 'BOUNDARY.CONNECT'
        if count(port_type)<2:reasons.append('spatial_start_end_ports_required')
        selected=[p for p in ports if p['type']==port_type]
        if len(selected)>=2 and document['semantic']!='BOUNDARY.CORNER':
            left,right=sorted(selected,key=lambda p:p['transform']['position'][0])[:1]+sorted(selected,key=lambda p:p['transform']['position'][0])[-1:]
            if left['transform']['position'][0]>=right['transform']['position'][0] or left['direction'][0]>=0 or right['direction'][0]<=0:reasons.append('spatial_linear_port_direction')
    if profile=='GATE':
        if not any(c['purpose']=='ACCESS' for c in clearances):reasons.append('spatial_gate_passage_required')
        motion='DOOR_SWING' if document['semantic']=='BOUNDARY.SWING' else 'MAINTENANCE'
        if not any(c['purpose']==motion for c in clearances):reasons.append('spatial_gate_motion_required')
    if profile=='VENDING':
        if not any(p['type']=='PEDESTRIAN.ACCESS' and p['direction'][1]<0 for p in ports):reasons.append('spatial_front_access_port_required')
        if not any(c['purpose'] in ('ACCESS','MAINTENANCE') and c['transform']['position'][1]<0 for c in clearances):reasons.append('spatial_front_clearance_required')
    if profile=='POLE' and (count('UTILITY.POWER')<3 or count('UTILITY.TELECOM')<1):reasons.append('spatial_power_telecom_ports_required')
    return reasons


def bounds(vertices):
    if not vertices:raise ValueError('에셋 원본에 검사할 실제 정점이 없습니다.')
    if any(len(p)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in p) for p in vertices):raise ValueError('에셋 형상의 좌표가 올바르지 않습니다.')
    return [[min(p[i] for p in vertices) for i in range(3)],[max(p[i] for p in vertices) for i in range(3)]]


def inspect(document,profile=None):
    from building_creator.core.semantic.spatial import compose_asset_transform,clearance_bounds
    g=document.get('extensions',{}).get('org.buildingcreator.geometry',{})
    adapter=document.get('adapter_transform') or Transform(space='ASSET').to_dict()
    projected=deepcopy({k:document[k] for k in ('semantic','anchors','ports','clearance','compatibility')})
    if KEY in document.get('extensions',{}):projected['extensions']={KEY:deepcopy(document['extensions'][KEY])}
    for a in projected['anchors']+projected['ports']:a['transform']=compose_asset_transform(adapter,a['transform'])
    origin=transform(adapter,[0,0,0])
    for p in projected['ports']:
        end=transform(adapter,p['direction']);direction=[end[i]-origin[i] for i in range(3)];length=math.hypot(*direction)
        p['direction']=[v/length for v in direction]
    for c in projected['clearance']:
        lo,hi=clearance_bounds({'transform':adapter},c);c['shape']='BOX';c['dimensions']=[hi[i]-lo[i] for i in range(3)];c['transform']=Transform(tuple((hi[i]+lo[i])/2 for i in range(3)),space='LOCAL').to_dict()
    reasons=requirements(projected,profile)
    points=[transform(adapter,p) for p in g.get('vertices',[])];box=bounds(points) if points else None
    size=[box[1][i]-box[0][i] for i in range(3)] if box else None
    if box:
        actual_kind=declared_profile(document,profile)[0]
        if actual_kind and abs(box[0][2])>1e-4:reasons.append('spatial_geometry_ground_origin')
        if actual_kind in ('LINEAR','GATE') and abs(box[0][0])>1e-4:reasons.append('spatial_geometry_start_origin')
        limits=document['compatibility'].get('size_range',{})
        if size and any(size[i]<limits.get('min',[0,0,0])[i]-1e-4 or size[i]>limits.get('max',[float('inf')]*3)[i]+1e-4 for i in range(3)):reasons.append('spatial_geometry_size_range')
    return {'asset_id':document['asset_id'],'version':document['version'],'semantic':document['semantic'],'profile':declared_profile(document,profile)[0],'bounds':box,'dimensions':size,'anchors':projected['anchors'],'ports':projected['ports'],'clearance':projected['clearance'],'size_range':document['compatibility'].get('size_range',{}),'reasons':reasons,'frame':'Asset coordinates after declared adapter transform; +Z up, prop -Y front, linear +X progression'}


def template(aid,semantic,dimensions):
    """Explicitly requested starting values; never guesses a real connector."""
    if len(dimensions)!=3 or any(not math.isfinite(v) or v<=0 for v in dimensions):raise ValueError('원본 치수는 양수인 XYZ 값이어야 합니다.')
    w,d,h=dimensions;profile=kind(semantic) or 'PROP'
    anchor={'anchor_id':stable_id('anc',aid,'ground'),'role':'GROUND.START' if profile in ('LINEAR','GATE') else 'GROUND.ORIGIN','transform':Transform(space='ASSET').to_dict()}
    def port(key,role,pos,direction):return {'port_id':stable_id('port',aid,key),'type':role,'required':True,'direction':direction,'transform':Transform(tuple(pos),space='ASSET').to_dict()}
    def clearance(key,purpose,pos,size):return {'clearance_id':stable_id('clr',aid,key),'purpose':purpose,'shape':'BOX','transform':Transform(tuple(pos),space='ASSET').to_dict(),'dimensions':size}
    ports=[];clearances=[]
    if profile in ('LINEAR','GATE'):
        role='UTILITY.POWER' if semantic=='UTILITY.WIRE.POWER' else 'UTILITY.TELECOM' if semantic=='UTILITY.WIRE.TELECOM' else 'BOUNDARY.CONNECT'
        ports=[port('start',role,[0,0,0],[-1,0,0]),port('end',role,[w,0,0],[1,0,0])]
    elif profile=='POLE':
        ports=[port('phase'+str(i),'UTILITY.POWER',[(i-1)*w*.35,0,h*.92],[0,1,0]) for i in range(3)]+[port('telecom','UTILITY.TELECOM',[0,0,h*.65],[0,1,0])]
    else:
        ports=[port('front','PEDESTRIAN.ACCESS',[0,-d/2,0],[0,-1,0])]
    if semantic.startswith('LIVING.SIGN_'):
        ports=[port('sign-view','ROAD.SIGN_VIEW',[0,-d/2,h*.8],[0,-1,0])]
    anchors=[anchor]
    if semantic=='LIVING.STREETLIGHT':
        # Explicit editable starting values, not inferred native connections.
        anchors.append({'anchor_id':stable_id('anc',aid,'emitter'),'role':'LIGHT.EMITTER','transform':Transform((0,-d/4,h*.9),space='ASSET').to_dict()})
        ports.append(port('power','UTILITY.POWER',[0,0,h*.1],[0,1,0]))
    if profile in ('PROP','VENDING','POLE'):clearances=[clearance('front','MAINTENANCE',[0,-d/2-.55,1],[w,1.1,2])]
    if profile=='GATE':clearances=[clearance('pass','ACCESS',[w/2,0,1],[w,2,2]),clearance('motion','DOOR_SWING' if semantic=='BOUNDARY.SWING' else 'MAINTENANCE',[w/2,d/2,h/2],[w,max(d,w),h])]
    return {'anchors':anchors,'ports':ports,'clearance':clearances,'size_range':{'min':list(dimensions),'max':list(dimensions)}}
