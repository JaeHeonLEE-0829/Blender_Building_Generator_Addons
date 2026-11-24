"""Scene-owned explicit port links; no nearest-pole query or scene mutation."""
from copy import deepcopy
import math
from building_creator.core.values import stable_id,new_id,validate_id
from building_creator.core.frames import point
from building_creator.assets.utility_poles import PROFILES as POLES,CHANNELS
from building_creator.assets.living import resolve as pole_asset,BINDING_FIELDS
from building_creator.assets.utility_wires import resolve as wire_asset

VERSION='1.0.0'
CROSS_VILLAGE_VERSION='1.1.0'
FIELDS={'utility_span_version','connection_kind','span_id','scope','source_facility_id','target_facility_id','frame_id','endpoint_binding','channels','sag','clearance','extensions','locked','detached','user_modified','overrides','attachments'}
ENDPOINT_FIELDS={'facility_id','owner_id','frame_id','ground_id','region_id','position','yaw','asset_binding','frame','ports','rule'}

def known(v):
    return (isinstance(v,dict) and v.get('utility_span_version') in (VERSION,CROSS_VILLAGE_VERSION) and (v.get('utility_span_version')!=CROSS_VILLAGE_VERSION or v.get('connection_kind')=='INTER_VILLAGE') and isinstance(v.get('channels'),dict) and set(v['channels'])==set(CHANNELS)
            and all(isinstance(w,dict) and w.get('asset_binding',{}).get('asset_version')=='1.0.0' for w in v['channels'].values()))

def parameters(sag,clear,sid):
    if type(sag) not in (int,float) or not math.isfinite(sag) or not .1<=sag<=2:raise ValueError('전선 처짐은 0.1..2m를 지원합니다: '+sid)
    for name,minimum in (('ground',4.5),('road',5.5)):
        if type(clear.get(name)) not in (int,float) or not math.isfinite(clear[name]) or not minimum<=clear[name]<=12:raise ValueError('전선 통과 여유 '+name+'는 '+str(minimum)+'..12m여야 합니다: '+sid)

def endpoint(d,fid):
    f=d.get('facilities',{}).get(fid)
    if not f or f.get('asset_kind') not in POLES:raise ValueError('기존 전신주를 명시적으로 선택하세요. 끊어진 참조를 대체하지 않습니다: '+str(fid))
    if f.get('asset_copy'):
        from building_creator.application.commands.facility_asset_candidates import candidate
        from building_creator.assets.pole_contract import resolve as pole_ports
        projection=candidate(f['asset_copy'],f['asset_kind'])
        port_pairs=pole_ports(f['asset_copy']['asset'],projection['ports']);rule=POLES[f['asset_kind']]['rule']
    else:
        if f.get('asset_binding',{}).get('asset_version') not in ('1.0.1','1.0.2'):raise ValueError('기존 전신주의 중앙 단자·본체가 겹치는 1.0.0은 전선 연결 전에 명시적 현재 자산 버전 교체가 필요합니다: '+fid)
        asset=pole_asset(f['asset_kind'],f['asset_binding']);ports={p['port_id']:p for p in asset['ports']}
        port_pairs=[{'channel':t['channel'],'port':ports[t['port_id']]} for t in asset['utility_pole']['terminals']];rule=asset['utility_pole']['rule']
    frame=d['frames'].get(f['frame_id'])
    if not frame or frame['owner_id']!=f['owner_id']:raise ValueError('전신주의 좌표계·소유자 참조가 끊어졌습니다: '+fid)
    values=[];c,s=math.cos(f['yaw']),math.sin(f['yaw'])
    for t in port_pairs:
        p=t['port'];x,y,z=p['transform']['position'];position=[f['position'][0]+c*x-s*y,f['position'][1]+s*x+c*y,f['position'][2]+z];v=p['direction'];values.append({'channel':t['channel'],'port_id':p['port_id'],'type':p['type'],'position':position,'direction':[c*v[0]-s*v[1],s*v[0]+c*v[1],v[2]]})
    return {'facility_id':fid,**{k:deepcopy(f[k]) for k in ('owner_id','frame_id','ground_id','region_id','position','yaw')},'asset_binding':{k:deepcopy(v) for k,v in f['asset_binding'].items() if k in BINDING_FIELDS},'frame':{k:deepcopy(frame.get(k,1 if k=='scale' else None)) for k in ('origin','yaw','scale')},'ports':values,'rule':rule}

def known_endpoint(v):
    fields={k:deepcopy(v.get(k)) for k in ENDPOINT_FIELDS}
    fields['ports']=sorted(({k:p.get(k) for k in ('channel','port_id','type','position','direction')} for p in v.get('ports',[])),key=lambda p:p['channel'])
    fields['frame']={k:v.get('frame',{}).get(k) for k in ('origin','yaw','scale')}
    fields['asset_binding']={k:x for k,x in v.get('asset_binding',{}).items() if k in BINDING_FIELDS}
    return deepcopy(fields)


def project_ports(endpoint_binding, target_frame):
    """Project captured port geometry into an explicitly supplied rigid frame.

    This is a pure view of an existing endpoint, not a new binding or owner.
    In particular, projecting a port must never rewrite the captured frame,
    asset binding, user data, or port identity in the authoritative document.
    """
    from building_creator.core.frames import validate
    source_frame=validate(endpoint_binding['frame']);target_frame=validate(target_frame)
    ports=deepcopy(endpoint_binding['ports'])
    # Preserve existing same-frame plans byte for byte; do not round-trip
    # through trigonometry when no coordinate conversion is necessary.
    if all(source_frame.get(k,1 if k=='scale' else None)==target_frame.get(k,1 if k=='scale' else None) for k in ('origin','yaw','scale')):
        return ports
    angle=source_frame['yaw']-target_frame['yaw'];c,s=math.cos(angle),math.sin(angle)
    for port in ports:
        port['position']=point(target_frame,point(source_frame,port['position']),inverse=True)
        x,y,z=port['direction'];port['direction']=[c*x-s*y,s*x+c*y,z]
    return ports


def binding_mode(d, a, b, sid):
    """Resolve only explicit endpoint ownership; never search for a ground."""
    if a['rule']!=b['rule']:
        raise ValueError('전신주의 기반 시설 규칙이 다릅니다: '+sid+' / '+a['facility_id']+' / '+b['facility_id'])
    if all(a[k]==b[k] for k in ('owner_id','frame_id','ground_id','region_id')):
        return 'LOCAL'
    if a['owner_id']==b['owner_id'] or any(x['owner_id'] not in d.get('villages',{}) for x in (a,b)):
        raise ValueError('서로 다른 두 마을의 명시적 전신주가 필요합니다: '+sid+' / '+a['owner_id']+' / '+b['owner_id'])
    from building_creator.core.parcels import root
    try:
        roots=[root(d,x['ground_id']) for x in (a,b)]
    except KeyError as exc:
        raise ValueError('전선 끝의 지면 참조가 끊어졌습니다: '+sid+' / '+str(exc)) from exc
    if roots[0]!=roots[1]:
        raise ValueError('마을 간 전선은 명시적으로 연결된 같은 실제 지면만 지원합니다: '+sid+' / '+a['ground_id']+' / '+b['ground_id'])
    return 'CROSS_VILLAGE'

def points(a,b,sag):
    return [[a[k]+(b[k]-a[k])*i/32-(4*sag*(i/32)*(1-i/32) if k==2 else 0) for k in range(3)] for i in range(33)]

def segment_closest(a,b,c,d):
    """Exact closest distance between two finite 3D line segments."""
    dot=lambda u,v:sum(x*y for x,y in zip(u,v));sub=lambda u,v:[x-y for x,y in zip(u,v)]
    u,v,w=sub(b,a),sub(d,c),sub(a,c);aa,bb,cc,dd,ee=dot(u,u),dot(u,v),dot(v,v),dot(u,w),dot(v,w);den=aa*cc-bb*bb
    if aa<=1e-20 or cc<=1e-20:raise ValueError('퇴화 전선 구간입니다.')
    sn,sd,tn,td=den,den,den,den
    if den<1e-20:sn,sd,tn,td=0.,1.,ee,cc
    else:
        sn,tn=bb*ee-cc*dd,aa*ee-bb*dd
        if sn<0:sn,tn,td=0.,ee,cc
        elif sn>sd:sn,tn,td=sd,ee+bb,cc
    if tn<0:
        tn=0.
        if -dd<0:sn=0.
        elif -dd>aa:sn=sd
        else:sn,sd=-dd,aa
    elif tn>td:
        tn=td
        if -dd+bb<0:sn=0.
        elif -dd+bb>aa:sn=sd
        else:sn,sd=-dd+bb,aa
    sc=0. if abs(sn)<1e-20 else sn/sd;tc=0. if abs(tn)<1e-20 else tn/td
    return math.sqrt(sum((w[k]+sc*u[k]-tc*v[k])**2 for k in range(3))),[a[k]+sc*u[k] for k in range(3)],[c[k]+tc*v[k] for k in range(3)]

def segment_distance(a,b,c,d):return segment_closest(a,b,c,d)[0]

def bounds(points):return ([min(p[k] for p in points) for k in range(3)],[max(p[k] for p in points) for k in range(3)])

def box_distance_squared(a,b):return sum(max(a[0][k]-b[1][k],b[0][k]-a[1][k],0)**2 for k in range(3))

def layout(d,v,*,check_binding=True):
    if not known(v) or v.get('scope')!='SCENE':raise ValueError('지원하지 않는 장면 소유 전선 연결입니다: '+str(v.get('span_id')))
    sid=v['span_id'];validate_id(sid,'span');a=endpoint(d,v['source_facility_id']);b=endpoint(d,v['target_facility_id'])
    if a['facility_id']==b['facility_id']:raise ValueError('같은 전신주로 되돌아오는 전선은 지원하지 않습니다: '+sid)
    mode=binding_mode(d,a,b,sid)
    expected=VERSION if mode=='LOCAL' else CROSS_VILLAGE_VERSION
    if v['utility_span_version']!=expected:raise ValueError('전선 연결의 명시적 버전·마을 소유권이 일치하지 않습니다: '+sid)
    if v.get('frame_id')!=a['frame_id']:raise ValueError('전선과 전신주의 명시적 프레임이 다릅니다: '+sid)
    if not isinstance(v.get('endpoint_binding'),list) or len(v['endpoint_binding'])!=2:raise ValueError('전선의 명시적 양 끝 포트 기록이 필요합니다: '+sid)
    if check_binding and [known_endpoint(x) for x in v['endpoint_binding']]!=[a,b]:raise ValueError('전선 끝의 전신주 위치·자산 포트·좌표계가 달라졌습니다. 대상을 명시적으로 다시 연결하세요: '+sid)
    sag=v['sag'];clear=v['clearance'];parameters(sag,clear,sid)
    if set(v['channels'])!=set(CHANNELS):raise ValueError('3상 전력과 통신의 명시적 포트 묶음이 필요합니다: '+sid)
    curves=[];target_ports=project_ports(b,a['frame'])
    for channel in CHANNELS:
        x=next(p for p in a['ports'] if p['channel']==channel);y=next(p for p in target_ports if p['channel']==channel);record=v['channels'][channel];wire_kind='TELECOM' if channel=='TELECOM' else 'POWER';wire_id=record['wire_id'];validate_id(wire_id,'wire')
        if record['source_port_id']!=x['port_id'] or record['target_port_id']!=y['port_id'] or record['asset_kind']!=wire_kind or x['type']!=y['type']:raise ValueError('전력·통신의 정확한 채널/포트 참조가 다릅니다: '+sid+' / '+wire_id)
        start,end=x['position'],y['position'];length=math.dist(start[:2],end[:2])
        asset=wire_asset(wire_kind,length,max(sag,abs(end[2]-start[2])),record['asset_binding'])
        if asset['binding']!={k:w for k,w in record['asset_binding'].items() if k in BINDING_FIELDS}:raise ValueError('전선 자산의 정확한 버전·내용 바인딩이 다릅니다: '+wire_id)
        axis=[(end[k]-start[k])/length for k in (0,1)]
        if any(abs(sum(axis[k]*p['direction'][k] for k in (0,1)))<math.cos(math.pi/6)-1e-9 for p in (x,y)):raise ValueError('전신주 가로대에 수직인 포트 방향의 ±30도 연결을 지원합니다. 전신주를 자동 회전하지 않습니다: '+sid+' / '+wire_id)
        # A shared terminal is identified by its authoritative facility/port
        # and original world position. A target projected into another frame
        # can acquire round-trip noise, so its curve endpoint is not an exact
        # identity key. Native contacts still verify every realized endpoint
        # against its complete expected curve before using this joint data.
        original_target=next(p for p in b['ports'] if p['channel']==channel)
        joints={'source':point(a['frame'],x['position']),
                'target':point(b['frame'],original_target['position'])}
        curves.append({'wire_id':wire_id,'channel':channel,'asset':asset,'points':points(start,end,sag),'frame':a['frame'],'ground_id':a['ground_id'],'source_facility_id':a['facility_id'],'target_facility_id':b['facility_id'],'source_port_id':x['port_id'],'target_port_id':y['port_id'],'joint_positions':joints})
    if len({p['wire_id'] for p in curves})!=4:raise ValueError('전선 ID가 중복됐습니다: '+sid)
    for i,x in enumerate(curves):
        for y in curves[i+1:]:
            minimum=(1.0 if (x['channel']=='TELECOM')!=(y['channel']=='TELECOM') else .2)+x['asset']['radius']+y['asset']['radius']
            if box_distance_squared(bounds(x['points']),bounds(y['points']))>=minimum**2:continue
            if any(segment_distance(a,b,c,d)<minimum for a,b in zip(x['points'],x['points'][1:]) for c,d in zip(y['points'],y['points'][1:])):raise ValueError('전력·통신선의 교차 또는 통과 여유가 부족합니다. 채널을 추측으로 바꾸지 않습니다: '+sid+' / '+x['wire_id']+' / '+y['wire_id'])
    return curves

def create(d,source_id,target_id,*,sag=.6,clearance=None,span_id=None,allow_cross_village=False):
    if type(allow_cross_village) is not bool:raise ValueError('마을 간 연결 선택은 명시적인 참/거짓이어야 합니다.')
    a,b=endpoint(d,source_id),endpoint(d,target_id);sid=span_id or new_id('span');value={'utility_span_version':VERSION,'span_id':sid,'scope':'SCENE','source_facility_id':source_id,'target_facility_id':target_id,'frame_id':a['frame_id'],'endpoint_binding':[a,b],'sag':sag,'clearance':deepcopy(clearance or {'ground':4.5,'road':5.5}),'channels':{},'extensions':{}}
    parameters(sag,value['clearance'],sid)
    if source_id==target_id:raise ValueError('서로 다른 기존 전신주를 명시하세요: '+sid)
    mode=binding_mode(d,a,b,sid)
    if allow_cross_village and mode!='CROSS_VILLAGE':raise ValueError('마을 간 연결에는 서로 다른 두 마을의 전신주를 선택하세요: '+sid+' / '+a['owner_id'])
    if mode=='CROSS_VILLAGE':
        if not allow_cross_village:raise ValueError('두 마을의 장면 소유 전선 연결을 명시적으로 선택하세요: '+sid+' / '+a['owner_id']+' / '+b['owner_id'])
        value['utility_span_version']=CROSS_VILLAGE_VERSION
        value['connection_kind']='INTER_VILLAGE'
    target_ports=project_ports(b,a['frame'])
    for channel in CHANNELS:
        x=next(p for p in a['ports'] if p['channel']==channel);y=next(p for p in target_ports if p['channel']==channel);kind='TELECOM' if channel=='TELECOM' else 'POWER';length=math.dist(x['position'][:2],y['position'][:2]);asset=wire_asset(kind,length,max(sag,abs(x['position'][2]-y['position'][2])))
        value['channels'][channel]={'wire_id':stable_id('wire',sid,channel),'source_port_id':x['port_id'],'target_port_id':y['port_id'],'asset_kind':kind,'asset_binding':asset['binding']}
    layout(d,value);return value

def validate(document):
    """Validate scene links without reparenting them to either endpoint village."""
    if document._local:return
    d=document.data;spans=d.get('utility_spans',{})
    if not spans:return
    if tuple(map(int,d['version'].split('.')))<(1,20,0):raise ValueError('전신주 포트 연결에는 명시적 Environment 1.20 전환이 필요합니다.')
    pairs={};wire_ids=set();curves=[]
    for sid,v in sorted(spans.items()):
        if v.get('span_id')!=sid:raise ValueError('장면 소유 전선의 ID/참조가 다릅니다: '+sid)
        pair=tuple(sorted((v['source_facility_id'],v['target_facility_id'])))
        if pair in pairs:raise ValueError('같은 전신주 사이의 전선 묶음을 중복 생성하지 않습니다: '+pairs[pair]+' / '+sid)
        pairs[pair]=sid
        for c in layout(d,v):
            if c['wire_id'] in wire_ids:raise ValueError('장면 내 전선 ID가 중복됐습니다: '+c['wire_id'])
            wire_ids.add(c['wire_id']);c['span_id']=sid;c['points']=[point(c['frame'],p) for p in c['points']];c['bounds']=bounds(c['points']);curves.append(c)
    validate_world_curves(curves,include_same_span=False)

def _nearby_indices(curves):
    """Call-local interval tree on X. Return original pair order, not tree order."""
    n=len(curves)
    fallback=lambda i:range(i+1,n)
    if n<32:return fallback
    radii=[c.get('radius',c.get('asset',{}).get('radius')) for c in curves]
    if not all(type(r) in (float,int) and math.isfinite(r) and r>=0 for r in radii):return fallback
    if not all(math.isfinite(v) for c in curves for end in c['bounds'] for v in end):return fallback
    order=sorted(range(n),key=lambda i:curves[i]['bounds'][0][0]);size=1<<(n-1).bit_length()
    high=[-math.inf]*(2*size)
    for j,idx in enumerate(order):high[size+j]=curves[idx]['bounds'][1][0]
    for j in range(size-1,0,-1):high[j]=max(high[2*j],high[2*j+1])
    largest=max(radii)
    def candidates(i):
        a,b=curves[i]['bounds'];margin=math.nextafter(1.+radii[i]+largest,math.inf)
        lo=math.nextafter(a[0]-margin,-math.inf);hi=math.nextafter(b[0]+margin,math.inf)
        result=[];todo=[(1,0,size)]
        while todo:
            node,left,right=todo.pop()
            if left>=n or high[node]<lo or curves[order[left]]['bounds'][0][0]>hi:continue
            if right-left==1:
                if order[left]>i:result.append(order[left])
            else:
                mid=(left+right)//2;todo.extend(((2*node,left,mid),(2*node+1,mid,right)))
        return sorted(result)
    return candidates

def validate_world_curves(curves,*,include_same_span=True):
    """Also used with exact native float32 points; never mutate input records."""
    curves=[{**c,'bounds':bounds(c['points'])} for c in curves]
    nearby=_nearby_indices(curves);pieces={}
    def segments(i):
        if i not in pieces:
            pts=curves[i]['points'];pieces[i]=[(a,b,bounds((a,b))) for a,b in zip(pts,pts[1:])]
        return pieces[i]
    for i,x in enumerate(curves):
        x_joints=x.get('joint_positions',{})
        x_ends={(x['source_facility_id'],x['source_port_id']):x_joints.get('source',x['points'][0]),(x['target_facility_id'],x['target_port_id']):x_joints.get('target',x['points'][-1])}
        for j in nearby(i):
            y=curves[j]
            if not include_same_span and x['span_id']==y['span_id']:continue
            minimum=(1.0 if (x['channel']=='TELECOM')!=(y['channel']=='TELECOM') else .2)+x.get('radius',x['asset']['radius'])+y.get('radius',y['asset']['radius'])
            if box_distance_squared(x['bounds'],y['bounds'])>=minimum**2:continue
            y_joints=y.get('joint_positions',{})
            y_ends={(y['source_facility_id'],y['source_port_id']):y_joints.get('source',y['points'][0]),(y['target_facility_id'],y['target_port_id']):y_joints.get('target',y['points'][-1])}
            joins=[x_ends[k] for k in x_ends.keys()&y_ends.keys() if x_ends[k]==y_ends[k]]
            for a,b,box in segments(i):
                for c,e,other in segments(j):
                    if box_distance_squared(box,other)>=minimum**2:continue
                    distance,p,q=segment_closest(a,b,c,e)
                    if distance>=minimum:continue
                    # Only the explicitly identical facility+terminal may form
                    # a joint, within its 0.5m service envelope. Matching Asset
                    # port IDs on different pole instances are never a joint.
                    if any(math.dist(p,join)<=.5 and math.dist(q,join)<=.5 for join in joins):continue
                    raise ValueError('서로 다른 전선 연결의 교차·통과 여유 충돌입니다. 다른 전신주/포트를 추측하지 않습니다: '+x['span_id']+' / '+x['wire_id']+' / '+y['span_id']+' / '+y['wire_id'])
