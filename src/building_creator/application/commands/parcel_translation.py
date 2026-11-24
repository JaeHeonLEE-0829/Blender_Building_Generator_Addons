"""One value builder for single-parcel and explicit shared-group translation."""
from copy import deepcopy
import math
from building_creator.core.environment import EnvironmentDocument,latest_version,segment_distance
from building_creator.core.city import CityDocument,corners
from building_creator.core.frames import point
from building_creator.core.parcels import root,contains_polygon
from building_creator.core.fences import layout,access,support_token,FLAGS
from building_creator.core.values import digest
from building_creator.core.parcel_layout import placed
from building_creator.application.commands.environment import placement_connection,validate_change
from building_creator.application.commands.parcel_movement import shifted,frontage,protected,close,KEY_MOVE,VERSION

def external_access_safety(d,city,shapes,site_id,parcel_id,road_id):
    """Protect every existing authority touched by a changed outer connector."""
    from building_creator.core.access import clearance
    from building_creator.core.environment import contains,road_strips,polygon_distance
    from building_creator.core.regions import polygon,overlap
    from building_creator.core.vegetation import rows,plant_radius
    site=d['sites'][site_id];parcel=d['parcels'][parcel_id];path=site['access']
    strips=clearance(site);head=strips[0];a,b=path[:2];length=math.dist(a[:2],b[:2])
    if length<.1 or abs(a[2]-b[2])/length>.15:raise ValueError('외부 진입 구간의 길이·종단 경사가 안전하지 않습니다: '+site_id)
    if not contains_polygon(polygon(d['regions'][parcel['region_id']]),head) or not all(contains(d['grounds'][parcel['ground_id']]['bounds'],*v) for v in head):
        raise ValueError('외부 진입 통과 여유가 구역·지면 범위 밖입니다: '+site_id)
    frame=d['frames'][parcel['frame_id']];ground=root(d,parcel['ground_id'])
    for sid,other in d['sites'].items():
        if sid==site_id or root(d,other['ground_id'])!=ground:continue
        poly=[point(frame,point(d['frames'][other['frame_id']],v),inverse=True) for v in other['polygon']]
        if overlap(head,poly)>1e-7:raise ValueError('외부 진입이 다른 보호 대지와 충돌합니다: '+site_id+' / '+sid)
    for pid,pose in city['placements'].items():
        if pid==site.get('placement_id'):continue
        body=shapes.get(pose['design_id'],{}).get('body')
        if not body:raise ValueError('기존 건물의 실제 형상·출입 여유가 필요합니다: '+pid)
        poly=[point(frame,point(d['frames'][pose['frame_id']],v),inverse=True) for v in placed(body,pose['position'][:2],pose['yaw'])]
        if overlap(head,poly)>1e-7:raise ValueError('외부 진입이 다른 건물의 실제 형상·출입 여유와 충돌합니다: '+site_id+' / '+pid)
    for pid,other in d['parcels'].items():
        if pid==parcel_id or root(d,other['ground_id'])!=ground:continue
        poly=[point(frame,point(d['frames'][other['frame_id']],v),inverse=True) for v in other['polygon']]
        if overlap(head,poly)>1e-7:raise ValueError('외부 진입이 다른 필지를 침범합니다: '+site_id+' / '+pid)
    for rid,other in d['roads'].items():
        if rid==road_id or root(d,other['ground_id'])!=ground:continue
        if any(overlap(head,[point(frame,point(d['frames'][other['frame_id']],v),inverse=True) for v in strip])>1e-7 for strip in road_strips(other)):
            raise ValueError('외부 진입이 다른 도로·보도를 가로지릅니다: '+site_id+' / '+rid)
    for gid,settings in d['vegetation'].items():
        if root(d,gid)!=ground:continue
        other=d['frames'][settings['frame_id']]
        for kind,row in rows(settings):
            local=point(frame,point(other,row[:3]),inverse=True)
            if polygon_distance(*local[:2],head)<plant_radius(kind,row[3])-1e-6:
                raise ValueError('외부 진입이 기존 식생을 침범합니다: '+site_id+' / '+str(row[6] if len(row)>6 else row[:3]))

def translate(environment,city,parcel_ids,delta,shapes,*,joint=False,follow=False):
    ids=list(parcel_ids);first=ids[0] if ids else ''
    r={'action':'GROUP' if joint else 'PARCEL','parcel_id':first,'parcel_ids':sorted(ids),'placement_ids':[],'site_ids':[],'fence_ids':[],'revalidated_fences':[],'road_ids':[],
       'before':{},'after':{},'reasons':[],'bodies':[],'fixed':['도로·보호 높이','환경 식생·제외/잠금 기록','선택하지 않은 필지·배치·마을','설계·프리셋·미지 데이터']}
    result={'environment':environment,'city':city,'report':r,'blocked':True}
    try:
        if environment.read_only or city.read_only:raise ValueError('편집 가능한 환경·도시 문서가 필요합니다.')
        if len(set(ids))!=len(ids) or not (2<=len(ids)<=32 if joint else len(ids)==1):raise ValueError('공동 이동은 서로 다른 기존 필지 2–32개를 명시적으로 선택하세요: '+str(ids))
        ids=sorted(ids);r['parcel_ids']=ids;r['parcel_id']=ids[0];first=ids[0]
        if len(delta)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in delta) or math.hypot(*delta)<1e-7:raise ValueError('0이 아닌 유한한 월드 XY 이동량을 명시하세요.')
        if follow:raise ValueError('필지 전체/공동 이동은 보호 높이를 유지합니다. 지형 추종은 집만 이동에서 명시하세요.')
        d=environment.to_dict();c=city.to_dict();parcels={pid:d.get('parcels',{}).get(pid) for pid in ids}
        if any(p is None for p in parcels.values()):raise ValueError('선택 필지 참조가 끊어졌습니다: '+str(ids))
        origin=parcels[first];fields=('owner_id','frame_id','ground_id','region_id')
        if any(p[k]!=origin[k] for p in parcels.values() for k in fields):raise ValueError('같은 소유자·프레임·지면·구역의 필지만 공동 이동할 수 있습니다: '+' / '.join(ids))
        frame=d['frames'][origin['frame_id']];local=point(frame,[delta[0]+frame['origin'][0],delta[1]+frame['origin'][1],frame['origin'][2]],inverse=True)[:2]
        protected([*parcels.items(),(origin['owner_id'],d.get('villages',{}).get(origin['owner_id'],{})),(origin['region_id'],d['regions'][origin['region_id']]),(origin['ground_id'],d['grounds'][origin['ground_id']]),(root(d,origin['ground_id']),d['grounds'][root(d,origin['ground_id'])])])
        for gid,g in d['grounds'].items():
            for aid,app in g.get('applications',{}).items():
                if gid==root(d,origin['ground_id']) or app.get('owner_id')==origin['owner_id']:raise ValueError('0.8.11 적용 지형 이동 제한입니다. 적용을 Undo한 뒤 이동하세요: '+gid+' / '+aid)
        sites={sid:s for sid,s in d['sites'].items() if s.get('parcel_id') in ids};poses={pid:p for pid,p in c['placements'].items() if p.get('site_id') in sites}
        from building_creator.core.access_surface import profile,ENTRY_VERSION
        for sid,site in sites.items():
            if profile(site) and profile(site)['version']==ENTRY_VERSION:raise ValueError('차량 도로 회전·앞치마가 연결된 필지는 회전을 명시적으로 제거한 뒤 이동하고 다시 검증하세요: '+sid+' / '+site['parcel_id'])
        fences={}
        for fid,f in d.get('fences',{}).items():
            members=[m['parcel_id'] for m in f['shared']['members']] if f.get('shared') else [f['parcel_id']]
            if not set(members).intersection(ids):continue
            fences[fid]=f
            if f.get('shared'):
                if not joint or not set(members).issubset(ids):raise ValueError('공유 담장의 양쪽 필지를 모두 공동 이동 대상으로 명시해야 합니다. 선택하지 않은 이웃을 이동하지 않습니다: '+fid+' / '+' / '.join(members))
                protected([(m['parcel_id']+'/'+m['boundary_id'],m) for m in f['shared']['members']])
            if f.get('attachments'):raise ValueError('담장 부착물의 안전한 이동 매핑이 필요합니다: '+fid+' / '+str(f['attachments']))
        r.update(site_ids=sorted(sites),placement_ids=sorted(poses),fence_ids=sorted(fences))
        protected([*sites.items(),*poses.items(),*fences.items(),*[(eid,e) for f in fences.values() for eid,e in f['edges'].items()],*[(f.get('gate',{}).get('gate_id',''),f.get('gate',{})) for f in fences.values()]],allow_authored_access=True)
        for pid,p in parcels.items():
            from building_creator.core.yards import known
            if (p.get('yard') and not known(p['yard'])) or any(v.get('parcel_id')==pid for v in d.get('facilities',{}).values()):raise ValueError('알 수 없는 마당·시설의 소속 이동 매핑을 먼저 확인하세요: '+pid)
            front=frontage(d,p)
            if front:r['road_ids'].append(front['road_id']);protected([(front['road_id'],d['roads'][front['road_id']])])
        for sid,s in sites.items():
            if s.get('yard') or s.get('attachments'):raise ValueError('기존 마당·부착물을 추측으로 이동하지 않습니다: '+sid)
        for f in fences.values():access(d,f,layout(d,f))
        from building_creator.core.fence_seams import joins
        for fid,f in fences.items():
            protected([(fid+'/'+pid,value) for pid,value in joins(f).items()])
            neighbors={v['other_fence_id'] for v in joins(f).values()}-set(fences)
            if neighbors:raise ValueError('절단 접합 담장의 반대쪽 필지도 공동 이동 대상으로 명시하세요: '+fid+' / '+' / '.join(sorted(neighbors)))
        r['before']={'parcel':deepcopy(parcels[first]),'parcels':deepcopy(parcels),'sites':deepcopy(sites),'placements':deepcopy(poses),'fences':deepcopy(fences)}
        old_parts={fid:{p['part_id'] for p in layout(d,f)} for fid,f in fences.items()}
        for pid,p in parcels.items():p['polygon']=shifted(p['polygon'],local);frontage(d,p,local)
        for f in fences.values():
            f['boundary_snapshot']['polygon']=deepcopy(parcels[f['parcel_id']]['polygon'])
            for member in f.get('shared',{}).get('members',[]):member['boundary_snapshot']['polygon']=deepcopy(parcels[member['parcel_id']]['polygon'])
        external_checks=[]
        for sid,site in sites.items():
            pid=site.get('placement_id');pose=poses.get(pid);parcel_id=site['parcel_id'];parcel=parcels[parcel_id]
            if pose is None or pose.get('site_id')!=sid:raise ValueError('대지·배치 참조가 끊어졌습니다: '+sid+' / '+str(pid))
            if any(site[k]!=parcel[k] or pose[k]!=parcel[k] for k in ('frame_id','owner_id')) or site['ground_id']!=parcel['ground_id']:raise ValueError('필지·대지·배치 참조 불일치: '+sid+' / '+pid)
            old=environment.data['sites'][sid];shape=shapes[pose['design_id']]
            from building_creator.core.road_frontage import KEY,CURVED_VERSION
            original_front=environment.data['parcels'][parcel_id].get('extensions',{}).get(KEY,{})
            _,canonical,_=placement_connection(environment,city,pid,shape,site['ground_id'],site.get('margin',3),False,parcel_id,preserve_road=original_front.get('version')==CURVED_VERSION)
            proof=old.get('extensions',{}).get(KEY_MOVE)
            generated=(isinstance(proof,dict) and proof.get('version')==VERSION and proof.get('access_hash')==digest(old.get('access',[]))) if proof is not None else close(old.get('access',[]),canonical.get('access',[]))
            if not generated:raise ValueError('직접 편집 진입로를 자동 생성으로 바꾸지 않습니다: '+sid)
            pose['position'][:2]=[pose['position'][i]+local[i] for i in (0,1)];site['polygon']=shifted(site['polygon'],local)
            if site.get('access'):
                from building_creator.core.road_frontage import KEY,resolve
                oldfront=environment.data['parcels'][parcel_id].get('extensions',{}).get(KEY)
                if not oldfront or math.dist(old['access'][0][:2],oldfront['entry']['road_edge'])>.05:raise ValueError('명시적인 도로→진입 참조가 필요합니다. 도로·진입 재연결을 먼저 수행하세요: '+parcel_id+' / '+sid)
                site['access']=shifted(site['access'],local);site['access'][0][:2]=parcel['extensions'][KEY]['entry']['road_edge']
                front=parcel['extensions'][KEY];road=d['roads'][front['road_id']];index=resolve(road,front)
                if front['version']==CURVED_VERSION:
                    from building_creator.core.road_junctions import project
                    from building_creator.core.roads import support
                    gap,level=support(project(d)[front['road_id']],*site['access'][0][:2])
                    if gap>1e-6:raise ValueError('이동한 진입점이 선택 곡선 도로의 실제 표면 밖입니다: '+sid+' / '+front['road_id'])
                else:
                    a,b=road['points'][index:index+2];_,t=segment_distance(*site['access'][0][:2],a,b);level=a[2]+t*(b[2]-a[2])
                if abs(site['access'][0][2]-level-.15)>.001:raise ValueError('선택 도로의 종단 높이와 보호 진입 높이를 함께 유지할 수 없습니다: '+sid+' / '+front['road_id'])
                if front['version']==CURVED_VERSION and front.get('entry_target',{}).get('external_prefix'):
                    external_checks.append((sid,parcel_id,front['road_id']))
            site.setdefault('extensions',{})[KEY_MOVE]={**deepcopy(proof or {}),'version':VERSION,'access_hash':digest(site.get('access',[]))}
            from building_creator.core.access import translated
            translated(site)
            body=placed(shape['body'],pose['position'][:2],pose['yaw']) if shape.get('body') else [list(q[:2]) for q in corners({**pose,'clearance':0},shape)]
            if not contains_polygon(parcel['polygon'],body):raise ValueError('실제 건물·출입 여유가 필지 밖입니다: '+pid)
            r['bodies'].append({'placement_id':pid,'parcel_id':parcel_id,'body':body,'site':deepcopy(site),'reasons':[]})
        for sid,parcel_id,road_id in external_checks:external_access_safety(d,c,shapes,sid,parcel_id,road_id)
        for fid,f in d.get('fences',{}).items():
            token=support_token(d,f)
            if token!=f['support_token']:
                if joint and fid not in fences:
                    members=[m['parcel_id'] for m in f['shared']['members']] if f.get('shared') else [f['parcel_id']]
                    raise ValueError('선택하지 않은 이웃 담장의 지면 의존성이 달라집니다. 해당 필지도 명시적으로 선택하세요: '+fid+' / '+' / '.join(members))
                protected([(fid,f)])
                if f['owner_id']!=origin['owner_id']:raise ValueError('다른 소유자의 담장 지면 의존성을 변경할 수 없습니다: '+fid)
                f['support_token']=token;r['revalidated_fences'].append(fid)
        for fid,f in fences.items():
            parts=layout(d,f);access(d,f,parts)
            if old_parts[fid]!={p['part_id'] for p in parts}:raise ValueError('이동 중 담장 부품 ID가 바뀝니다: '+fid)
        from building_creator.core.yards import refresh as refresh_yards
        refresh_yards(environment.data,d,r,moving=ids,delta=local)
        r['after']={'parcel':deepcopy(parcels[first]),'parcels':deepcopy(parcels),'sites':deepcopy(sites),'placements':deepcopy(poses),'fences':deepcopy(fences)}
        r['road_ids']=sorted(set(r['road_ids']));r['shared_relations']=[{'fence_id':fid,'members':deepcopy(f['shared']['members']),'part_ids':sorted(old_parts[fid])} for fid,f in fences.items() if f.get('shared')]
        d['version']=latest_version(d['version'],'1.12.0');d['revision']+=1;c['revision']+=1
        desired=validate_change(environment,EnvironmentDocument(d));town=CityDocument(c)
        result.update(environment=desired,city=town,blocked=False)
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:r['reasons'].append(str(exc))
    return result
