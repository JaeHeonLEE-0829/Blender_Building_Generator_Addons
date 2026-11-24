"""Explicit movement of existing parcel/site/placement authority. No Blender API."""
from copy import deepcopy
import math
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.city import CityDocument,corners
from building_creator.core.frames import point
from building_creator.core.parcels import root,contains_polygon
from building_creator.core.fences import FLAGS,layout,access,support_token
from building_creator.core.values import digest
from building_creator.core.parcel_layout import placed

KEY_MOVE='org.buildingcreator.parcel_movement'
VERSION='1.0.0'
from building_creator.core.road_frontage import KEY,resolve,SUPPORTED
from building_creator.application.commands.environment import placement_connection,validate_change


def shifted(values,delta):
    return [[v[0]+delta[0],v[1]+delta[1],*v[2:]] for v in values]


def close(a,b):
    return len(a)==len(b) and all(len(x)==len(y) and math.dist(x,y)<1e-6 for x,y in zip(a,b))


def frontage(d,parcel,delta=None):
    f=parcel.get('extensions',{}).get(KEY)
    if f is None:return None
    if not isinstance(f,dict) or f.get('version') not in SUPPORTED:raise ValueError('미지원 도로 전면 기록을 보존합니다: '+str(f))
    road=d['roads'].get(f.get('road_id'))
    try:index=resolve(road,f)
    except ValueError as exc:raise ValueError(str(exc)+' · 도로 '+str(f.get('road_id'))) from exc
    if any(road[k]!=parcel[k] for k in ('ground_id','frame_id','owner_id')):raise ValueError('도로 전면 소유권·지면·프레임 불일치: '+f['road_id'])
    if delta is None:return f
    from building_creator.core.road_frontage import CURVED_VERSION
    if f['version']==CURVED_VERSION:
        from building_creator.core.curve_frontage import segment_profile,_ray_edge,project_station,edge_station
        points,miters,stations=segment_profile(road,index);entry=f['entry']
        front=[entry['front'][i]+delta[i] for i in (0,1)];direction=entry['direction'];sign=1 if f['side']=='LEFT' else -1
        if f.get('entry_target',{}).get('external_prefix'):
            site_id=f['entry_target'].get('site_id');site=d['sites'].get(site_id);path=site.get('access',[]) if site else []
            parcel_id=next((key for key,value in d['parcels'].items() if value is parcel),None)
            if not site or site.get('parcel_id')!=parcel_id or len(path)<3 or math.dist(path[0][:2],entry['road_edge'])>1e-7:
                raise ValueError('기존 외부 굴절 진입로와 명시적 필지·도로 참조가 다릅니다: '+str(site_id))
            delta_xy=[path[0][i]-path[1][i] for i in (0,1)];length=math.hypot(*delta_xy)
            if length<.1:raise ValueError('기존 외부 진입 구간이 퇴화했습니다: '+site_id)
            origin=[path[1][i]+delta[i] for i in (0,1)];ray=[v/length for v in delta_xy]
            target=_ray_edge(origin,ray,points,miters,road['width']/2+road.get('sidewalk',0),sign)
        else:target=_ray_edge(front,direction,points,miters,road['width']/2+road.get('sidewalk',0),sign)
        edge_station(road,index,f['side'],target)
        values=[s for v in parcel['polygon'] for s in project_station(points,stations,v)]
        f['span']=[min(values),max(values)];f['road_setback']=math.dist(front,target)
        entry['front']=front;entry['road_edge']=target
        return f
    a,b=road['points'][index:index+2];length=math.dist(a[:2],b[:2]);u=[(b[i]-a[i])/length for i in (0,1)];n=[-u[1],u[0]]
    entry=f['entry'];front=[entry['front'][i]+delta[i] for i in (0,1)];direction=entry['direction'];den=sum(direction[i]*n[i] for i in (0,1))
    if abs(den)<1e-7:raise ValueError('도로와 평행한 진입 방향을 연결할 수 없습니다: '+f['road_id'])
    edge=sum((entry['road_edge'][i]-a[i])*n[i] for i in (0,1));t=(edge-sum((front[i]-a[i])*n[i] for i in (0,1)))/den
    target=[front[i]+direction[i]*t for i in (0,1)];along=sum((target[i]-a[i])*u[i] for i in (0,1));offset=sum(delta[i]*u[i] for i in (0,1))
    span=[v+offset for v in f['span']]
    if not 0<=along<=length or min(span)<0 or max(span)>length or t<0:raise ValueError('이동 필지 전면·진입구가 기존 도로 구간 밖입니다: '+f['road_id'])
    f['span']=span;f['road_setback']=abs(sum((front[i]-target[i])*n[i] for i in (0,1)));entry['front']=front;entry['road_edge']=target
    return f


def protected(items,*,allow_authored_access=False):
    for key,item in items:
        from building_creator.core.access import known
        manual=item.get('access_manual') and not (allow_authored_access and known(item))
        if any(item.get(k) for k in FLAGS) or manual:
            raise ValueError('잠금·분리·사용자 수정·수동 진입 경로를 보존합니다: '+key)


def through_gate(d,f,path):
    parts=layout(d,f);access(d,f,parts)
    gate=next(p for p in parts if p['role'] in ('SWING','SLIDE'));a,b=gate['a'],gate['b'];n=gate['inward']
    for i,(x,y) in enumerate(zip(path,path[1:])):
        dx=sum((x[k]-a[k])*n[k] for k in (0,1));dy=sum((y[k]-a[k])*n[k] for k in (0,1))
        if dx*dy<0:
            # Retain the entire original crossing segment. Inserting a point at
            # the gate changes strip joins and their protected terrain profile.
            return deepcopy(path[:i+2])
    raise ValueError('기존 대문을 유일하게 통과하는 진입 참조가 필요합니다: '+f['fence_id'])


def propose(environment,city,mode,pid,parcel_id,delta,shapes,follow=False,*,parcel_ids=()):
    if mode in ('PARCEL','GROUP'):
        from building_creator.application.commands.parcel_translation import translate
        return translate(environment,city,parcel_ids if mode=='GROUP' else [parcel_id],delta,shapes,joint=mode=='GROUP',follow=follow)
    report={'action':mode,'parcel_id':parcel_id,'placement_ids':[],'site_ids':[],'fence_ids':[],'revalidated_fences':[],'road_ids':[],'before':{},'after':{},'reasons':[],'bodies':[],'fixed':['도로·보호 높이','환경 식생·제외/잠금 기록','다른 필지·배치·마을','설계·프리셋·알 수 없는 값']}
    result={'environment':environment,'city':city,'report':report,'blocked':True}
    try:
        if environment.read_only or city.read_only:raise ValueError('편집 가능한 환경·도시 문서가 필요합니다.')
        if mode!='HOUSE' or len(delta)!=2 or not all(type(x) in (float,int) and math.isfinite(x) for x in delta) or math.hypot(*delta)<1e-7:raise ValueError('이동 모드와 0이 아닌 유한한 월드 XY 이동량을 명시하세요.')
        d=environment.to_dict();c=city.to_dict()
        if mode=='HOUSE':
            p=c['placements'].get(pid);site=d['sites'].get(p.get('site_id')) if p else None
            if not site or not site.get('parcel_id'):raise ValueError('필지·접지 대지가 연결된 기존 건물을 선택하세요: '+pid)
            parcel_id=site['parcel_id'];report['parcel_id']=parcel_id
        parcel=d['parcels'].get(parcel_id)
        if not parcel:raise ValueError('기존 필지를 명시적으로 선택하세요: '+parcel_id)
        frame=d['frames'][parcel['frame_id']];local=point(frame,[delta[0]+frame['origin'][0],delta[1]+frame['origin'][1],frame['origin'][2]],inverse=True)[:2]
        dependencies=[(parcel_id,parcel),(parcel['region_id'],d['regions'][parcel['region_id']]),(parcel['owner_id'],d['villages'][parcel['owner_id']]),(parcel['ground_id'],d['grounds'][parcel['ground_id']]),(root(d,parcel['ground_id']),d['grounds'][root(d,parcel['ground_id'])])]
        protected(dependencies)
        for gid,g in d['grounds'].items():
            for aid,app in g.get('applications',{}).items():
                if g is d['grounds'][root(d,parcel['ground_id'])] or app.get('owner_id')==parcel['owner_id']:raise ValueError('0.8.11 적용 지형의 이동 제한입니다. 적용을 Undo한 뒤 이동하세요: '+gid+' / '+aid)
        front=frontage(d,parcel)
        if front:
            report['road_ids']=[front['road_id']];protected([(front['road_id'],d['roads'][front['road_id']])])
        sites={k:v for k,v in d['sites'].items() if v.get('parcel_id')==parcel_id and k==c['placements'][pid]['site_id']}
        placements={k:v for k,v in c['placements'].items() if v.get('site_id') in sites}
        if mode=='HOUSE' and set(placements)!={pid}:raise ValueError('하나의 접지 대지에 여러 배치가 연결됐습니다: '+str(list(placements)))
        attached={k:f for k,f in d.get('fences',{}).items() if parcel_id in ([m['parcel_id'] for m in f['shared']['members']] if f.get('shared') else [f['parcel_id']])}
        report.update(site_ids=sorted(sites),placement_ids=sorted(placements),fence_ids=sorted(attached))
        protected([*sites.items(),*placements.items()])
        for fid,f in attached.items():
            access(d,f,layout(d,f))
        report['before']={'parcel':deepcopy(parcel),'sites':deepcopy(sites),'placements':deepcopy(placements),'fences':deepcopy(attached)}
        for sid,site in sites.items():
            placement_id=site.get('placement_id');p=placements.get(placement_id)
            if p is None:raise ValueError('소속 대지의 건물 참조가 끊겼거나 비어 있습니다. 자동으로 소속을 추측하지 않습니다: '+sid)
            if any(p[k]!=site[k] or site[k]!=parcel[k] for k in ('ground_id',) if k in p) or any(p[k]!=parcel[k] or site[k]!=parcel[k] for k in ('frame_id','owner_id')):raise ValueError('필지·대지·배치 소유권·프레임 참조 불일치: '+sid+' / '+placement_id)
            shape=shapes[p['design_id']];old_position=list(p['position']);p['position'][:2]=[old_position[i]+local[i] for i in (0,1)]
            if mode=='HOUSE':
                old_site=environment.data['sites'][sid]
                from building_creator.core.road_frontage import CURVED_VERSION
                existing_front=d['parcels'][parcel_id].get('extensions',{}).get(KEY,{}) if parcel_id else {}
                _,canonical,_=placement_connection(environment,city,placement_id,shape,site['ground_id'],site.get('margin',3),False,parcel_id,preserve_road=existing_front.get('version')==CURVED_VERSION)
                proof=old_site.get('extensions',{}).get(KEY_MOVE)
                generated=(isinstance(proof,dict) and proof.get('version')==VERSION and proof.get('access_hash')==digest(old_site.get('access',[]))) if proof is not None else close(old_site.get('access',[]),canonical.get('access',[]))
                if not close(old_site['polygon'],canonical['polygon']) or not generated:raise ValueError('기존 대지·진입로가 자동 생성 결과와 다릅니다. 직접 편집 경로를 덮어쓰지 않습니다: '+sid)
                if follow and d['grounds'][site['ground_id']]['kind']!='TERRAIN':raise ValueError('집만 이동의 지형 추종은 자체 TERRAIN에서 지원합니다: '+sid)
                proposed_city=CityDocument(c);_,new_site,linked=placement_connection(environment,proposed_city,placement_id,shape,site['ground_id'],site.get('margin',3),follow,parcel_id,preserve_road=True)
                p.update(linked.data['placements'][placement_id]);gates=[f for f in attached.values() if f.get('gate',{}).get('site_id')==sid]
                if len(gates)>1:raise ValueError('여러 대문에 연결된 진입로는 명시적인 내부 경로 편집이 필요합니다: '+sid)
                if old_site.get('access'):
                    prefix=through_gate(environment.data,gates[0],old_site['access']) if gates else [deepcopy(old_site['access'][0])]
                    tail=new_site.get('access',[])[-2:]
                    if len(tail)<2:raise ValueError('이동 건물의 출입 방향에 자동 내부 진입로를 연결할 수 없습니다: '+sid)
                    new_site['access']=[*prefix,*tail]
                d['sites'][sid]=new_site;sites[sid]=new_site
            if site.get('access') and not front:raise ValueError('명시적인 도로 전면 참조가 없는 진입로를 추측해 연결하지 않습니다: '+sid)
            proof=sites[sid].setdefault('extensions',{}).get(KEY_MOVE,{})
            if proof and proof.get('version')!=VERSION:raise ValueError('지원하지 않는 이동·진입 경로 기록입니다: '+sid)
            sites[sid]['extensions'][KEY_MOVE]={**deepcopy(proof),'version':VERSION,'access_hash':digest(d['sites'][sid].get('access',[]))}
            body=placed(shape['body'],p['position'][:2],p['yaw']) if shape.get('body') else [list(q[:2]) for q in corners({**p,'clearance':0},shape)]
            if not contains_polygon(parcel['polygon'],body):raise ValueError('실제 건물 형상·출입 여유가 필지 밖입니다: '+placement_id)
            report['bodies'].append({'placement_id':placement_id,'parcel_id':parcel_id,'body':body,'site':deepcopy(d['sites'][sid]),'reasons':[]})
        # Dependency records may change while physical fences stay fixed. Every
        # affected fence is explicitly listed and rechecked on actual surfaces.
        for fid,f in d.get('fences',{}).items():
            token=support_token(d,f)
            if token!=f['support_token']:
                protected([(fid,f)])
                if f['owner_id']!=parcel['owner_id']:raise ValueError('다른 소유자의 담장 지면 의존성을 변경할 수 없습니다: '+fid)
                f['support_token']=token;report['revalidated_fences'].append(fid)
        from building_creator.core.yards import refresh as refresh_yards
        refresh_yards(environment.data,d,report)
        d['version']=latest_version(d['version'],'1.12.0');d['revision']+=1;c['revision']+=1
        desired=validate_change(environment,EnvironmentDocument(d));town=CityDocument(c)
        report['after']={'parcel':deepcopy(parcel),'sites':deepcopy(sites),'placements':deepcopy(placements),'fences':deepcopy(attached)}
        result.update(environment=desired,city=town,blocked=False)
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:report['reasons'].append(str(exc))
    return result
