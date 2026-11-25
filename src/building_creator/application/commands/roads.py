from building_creator.core.environment import latest_version
"""Explicit creation/editing through the existing road authority. No scene mutation."""
from copy import deepcopy
import math
from building_creator.application.commands.village import upgrade
from building_creator.core.environment import EnvironmentDocument,road_strips,conflicts
from building_creator.core.city import CityDocument
from building_creator.core.frames import point
from building_creator.core.roads import VERSION,KEY,promote,validate_shape,support
from building_creator.core.values import new_id,digest
from building_creator.core.regions import overlap,meet
from building_creator.core.road_frontage import KEY as FRONTAGE,resolve,bind

def propose(environment,city,road_id,region_id,action,*,point_id=None,segment_id=None,position=None,end_position=None,width=None,sidewalk=None,insertion='SEGMENT',connection=None,lane_count=2,lane_forward=1,lane_side='RIGHT',handle_start=None,handle_end=None,via_points=None):
    if environment.read_only:raise ValueError('지원하지 않는 도로·환경 형식입니다. 원본을 유지합니다.')
    env,town=upgrade(environment,city or CityDocument());d=env.to_dict()
    linked=[jid for jid,j in d.get('road_junctions',{}).items() if any(m['road_id']==road_id for m in j['members'])]
    if linked and action not in ('LANES','CURVE','LINEARIZE'):raise ValueError('연결된 도로는 교차로 패널에서 공동 폭·접합 높이를 편집하세요. 제어점 재연결은 후속입니다.')
    before=d['roads'].get(road_id);region=d['regions'].get(region_id)
    creating=action=='CREATE'
    if connection is not None and not creating:raise ValueError('새 도로의 연결만 함께 작성합니다. 기존 연결 편집은 교차로 도구를 사용하세요.')
    if region is None or before is None and not creating:raise ValueError('기존 도로와 소유 구역을 명시적으로 선택하세요.')
    if creating and road_id:raise ValueError('새 도로는 기존 도로 ID를 덮어쓰지 않습니다. 신규 작성 범위를 명시하세요.')
    if linked and action=='LANES' and (width!=before['width'] or sidewalk!=before.get('sidewalk',0)):raise ValueError('연결 차로의 도로·보도 폭 변경은 교차로 도구에서 먼저 공동 편집하세요: '+', '.join(linked))
    context=region if creating else before
    if context.get('region_id',region_id)!=region_id or any(context.get(k)!=region.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('도로·구역의 지면·소유자·프레임이 다릅니다.')
    from building_creator.core.parcels import root
    target=d['grounds'][root(d,context['ground_id'])]
    for value in (before or {},region,d['grounds'][context['ground_id']],target,d.get('villages',{}).get(context['owner_id'],{})):
        if any(value.get(k) for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·사용자 수정된 도로·구역·지면·소유자입니다.')
    if target.get('applications') or d['grounds'][context['ground_id']].get('application_target'):raise ValueError('적용 지형의 도로 편집은 적용을 Undo한 뒤 수행하세요. 기존 0.8.11 제한을 유지합니다.')
    if creating:
        extras=list(via_points or ())
        world_points=[position,*extras,end_position]
        if any(not isinstance(p,(list,tuple)) or len(p)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p) for p in world_points):raise ValueError('새 도로의 시작·끝 월드 XYZ를 명시적으로 지정하세요.')
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (width,sidewalk)):raise ValueError('유한한 도로·보도 폭을 지정하세요.')
        road_id=new_id('road');frame=d['frames'][region['frame_id']]
        road={k:region[k] for k in ('ground_id','owner_id','frame_id')}
        road.update(points=[point(frame,p,inverse=True) for p in world_points],width=width,sidewalk=sidewalk,blend=3.,locked=False,extensions={})
    else:road=deepcopy(before)
    promote(road,road_id,region_id);original_ids=[] if creating else list(road['point_ids']);original_segments=[] if creating else list(road['segment_ids'])
    history=road['extensions'][KEY];retired_points=history['retired_points'];retired_segments=history['retired_segments']
    if creating:pass  # Same candidate validation below; no provisional road is published.
    elif action in ('DIMENSIONS','LANES'):
        if type(width) not in (int,float) or type(sidewalk) not in (int,float) or not math.isfinite(width) or not math.isfinite(sidewalk):raise ValueError('유한한 도로·보도 폭을 지정하세요.')
        road.update(width=width,sidewalk=sidewalk)
        if action=='LANES':
            from building_creator.core.road_lanes import edit
            edit(road,lane_count,lane_forward,lane_side)
    elif action in ('CURVE','LINEARIZE'):
        from building_creator.core.road_curves import edit
        for jid in linked:
            if any(m['road_id']==road_id and m['segment_id']==segment_id for m in d['road_junctions'][jid]['members']):raise ValueError('교차로 접근 구간의 곡선 변경은 연결을 보존할 수 없습니다: '+jid+' / '+str(segment_id))
        if action=='CURVE' and any(not isinstance(v,(list,tuple)) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in (handle_start,handle_end)):raise ValueError('유한한 두 월드 XYZ 곡선 핸들을 명시하세요.')
        frame=d['frames'][road['frame_id']]
        start=point(frame,handle_start,inverse=True) if handle_start is not None else []
        end=point(frame,handle_end,inverse=True) if handle_end is not None else []
        edit(road,segment_id,start,end,linear=action=='LINEARIZE')
    elif action in ('MOVE','GRADE','DELETE'):
        if point_id not in road['point_ids']:raise ValueError('편집할 기존 제어점을 명시적으로 선택하세요.')
        i=road['point_ids'].index(point_id)
        if action=='DELETE':
            if len(road['points'])<=2:raise ValueError('도로의 마지막 두 제어점은 삭제할 수 없습니다.')
            from building_creator.core.road_curves import curved
            touched=road['segment_ids'][max(0,i-1):i+1]
            if any(curved(road,sid) for sid in touched):raise ValueError('곡선이 붙은 점 삭제의 부착물·구간 ID 대응을 자동 추측하지 않습니다. 해당 곡선을 명시적으로 직선화한 뒤 삭제하세요: '+', '.join(touched))
            retired_points[point_id]={'position':deepcopy(road['points'][i])};road['point_ids'].pop(i);road['points'].pop(i)
            j=min(i,len(road['segment_ids'])-1);sid=road['segment_ids'].pop(j);retired_segments[sid]={'point_ids':original_ids[j:j+2]}
        else:
            if not position or len(position)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in position):raise ValueError('유한한 월드 XYZ 위치를 지정하세요.')
            p=point(d['frames'][road['frame_id']],position,inverse=True)
            previous=road['points'][i];target=[previous[0],previous[1],p[2]] if action=='GRADE' else p
            from building_creator.core.road_curves import moved
            moved(road,point_id,[target[k]-previous[k] for k in range(3)])
            road['points'][i]=target
    elif action=='ADD':
        if not position or len(position)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in position):raise ValueError('유한한 월드 XYZ 위치를 지정하세요.')
        p=point(d['frames'][road['frame_id']],position,inverse=True);pid=new_id('rdpt');sid=new_id('rdseg')
        if insertion=='START':road['points'].insert(0,p);road['point_ids'].insert(0,pid);road['segment_ids'].insert(0,sid)
        elif insertion=='END':road['points'].append(p);road['point_ids'].append(pid);road['segment_ids'].append(sid)
        else:
            if insertion!='SEGMENT' or segment_id not in road['segment_ids']:raise ValueError('점을 추가할 기존 구간 또는 시작/끝을 명시적으로 선택하세요.')
            from building_creator.core.road_curves import curved
            if curved(road,segment_id):raise ValueError('곡선 구간 분할의 핸들·ID 대응을 자동 추측하지 않습니다. 명시적으로 직선화한 뒤 점을 추가하세요: '+segment_id)
            i=road['segment_ids'].index(segment_id)+1;road['points'].insert(i,p);road['point_ids'].insert(i,pid);road['segment_ids'].insert(i,sid)
    else:raise ValueError('지원하지 않는 도로 편집입니다.')
    report={'road_id':road_id,'action':action,'before':before,'after':road,'point_ids_added':[x for x in road['point_ids'] if x not in original_ids],'point_ids_removed':[x for x in original_ids if x not in road['point_ids']],'segment_ids_added':[x for x in road['segment_ids'] if x not in original_segments],'segment_ids_removed':[x for x in original_segments if x not in road['segment_ids']],'references':[],'reasons':[]}
    reasons=report['reasons'];trial=deepcopy(d);trial['version']=latest_version(VERSION,d['version']);trial['roads'][road_id]=road
    if action=='LANES':
        from building_creator.core.road_lanes import ENVIRONMENT_VERSION,layout
        trial['version']=latest_version(trial['version'],ENVIRONMENT_VERSION)
        report.update(lane_before=deepcopy(layout(before)),lane_after=deepcopy(layout(road)),lane_width=road['width']/lane_count,retained_junction_ids=linked)
        if linked:report['road_ids']=[road_id]  # Native contact uses the existing junction-projected grade.
    if action in ('CURVE','LINEARIZE'):
        from building_creator.core.road_curves import ENVIRONMENT_VERSION,data,evaluated
        trial['version']=latest_version(trial['version'],ENVIRONMENT_VERSION)
        report.update(curve_before=deepcopy(data(before)),curve_after=deepcopy(data(road)),curve_segment_id=segment_id,realized_curve_steps=len(evaluated(road)['points'])-1,retained_junction_ids=linked)
        if linked:report['road_ids']=[road_id]
    try:validate_shape(road)
    except (ValueError,KeyError,TypeError) as exc:reasons.append(str(exc));return {'environment':env,'city':town,'report':report,'blocked':True}
    if connection is not None:
        if not isinstance(connection,dict) or connection.get('kind') not in ('T','CROSS'):raise ValueError('새 도로의 T자·십자 연결 방식을 명시하세요.')
        target_id=connection.get('road_id');target_segment=connection.get('segment_id')
        if target_id not in d['roads']:raise ValueError('연결할 기존 도로 참조가 끊어졌습니다. 가까운 도로로 대체하지 않습니다: '+str(target_id))
        endpoint=connection.get('endpoint')
        if connection['kind']=='T' and endpoint not in ('START','END'):raise ValueError('연결할 새 도로의 시작 또는 끝을 명시하세요.')
        from building_creator.application.commands.road_junctions import propose as junction
        # This document is an unpublished value candidate, never an overlapping
        # intermediate Blender road. The existing junction command checks the
        # complete connected network, masks, height, references and ownership.
        try:
            if connection['kind']=='T':
                seg_idx=0 if endpoint=='START' else len(road['segment_ids'])-1
                seg_b=road['segment_ids'][seg_idx]
                pt_b=road['point_ids'][0 if endpoint=='START' else -1]
            else:
                seg_idx=int(connection.get('segment_b_index',0))
                if not 0<=seg_idx<len(road['segment_ids']):seg_idx=0
                seg_b=road['segment_ids'][seg_idx]
                pt_b=''
            # Recover exact float64 orthogonality when Blender FloatVectorProperty (float32)
            # rounds a 90-degree segment by ~1e-6 (sub-millimeter ULP drift at 50m+).
            target_r=d['roads'][target_id]
            t_sids=target_r.get('segment_ids') or [f'rdseg_{i}' for i in range(len(target_r['points'])-1)]
            if target_segment in t_sids:
                ti=t_sids.index(target_segment);ta,tb=target_r['points'][ti:ti+2];tlen=math.dist(ta[:2],tb[:2])
                if tlen>1e-6:
                    tu=[(tb[0]-ta[0])/tlen,(tb[1]-ta[1])/tlen];tv=[-tu[1],tu[0]]
                    pa,pb=road['points'][seg_idx],road['points'][seg_idx+1];blen=math.dist(pa[:2],pb[:2])
                    if blen>1e-6:
                        dot=abs((pb[0]-pa[0])*tu[0]+(pb[1]-pa[1])*tu[1])/blen
                        if 0<dot<1e-4:
                            if connection['kind']=='T':
                                anchor=pa if endpoint=='START' else pb
                                free=pb if endpoint=='START' else pa
                                proj=(free[0]-anchor[0])*tv[0]+(free[1]-anchor[1])*tv[1]
                                free[0]=anchor[0]+tv[0]*proj;free[1]=anchor[1]+tv[1]*proj
                            else:
                                mid=[(pa[0]+pb[0])/2,(pa[1]+pb[1])/2]
                                for pt in (pa,pb):
                                    proj=(pt[0]-mid[0])*tv[0]+(pt[1]-mid[1])*tv[1]
                                    pt[0]=mid[0]+tv[0]*proj;pt[1]=mid[1]+tv[1]*proj
            connected=junction(EnvironmentDocument(trial),town,kind=connection['kind'],road_a=target_id,segment_a=target_segment,
                road_b=road_id,segment_b=seg_b,point_b=pt_b,
                region_id=region_id,height=connection.get('height'))
        except (ValueError,KeyError,TypeError) as exc:
            reasons.append('교차 연결 '+str(target_id)+' / '+str(target_segment)+' · '+str(exc))
            return {'environment':env,'city':town,'report':report,'blocked':True}
        joined=connected['report'];report.update({k:v for k,v in joined.items() if k not in ('action','reasons')})
        report['before_roads']={rid:deepcopy(d['roads'][rid]) for rid in joined['road_ids'] if rid in d['roads']}
        report['new_road_ids']=[road_id];report['connection']=deepcopy(connection)
        if connected['blocked']:
            reasons.extend(joined['reasons']);return {'environment':env,'city':town,'report':report,'blocked':True}
        trial=connected['environment'].to_dict();road=trial['roads'][road_id];report['after']=road
    # Bind only fully validated old references. Historical snapshots remain intact.
    for pid,parcel in d.get('parcels',{}).items():
        front=parcel.get('extensions',{}).get(FRONTAGE,{})
        if front.get('road_id')!=road_id:continue
        ref={'parcel_id':pid,'site_ids':[k for k,v in d['sites'].items() if v.get('parcel_id')==pid]};ref['placement_ids']=[k for k,v in town.data['placements'].items() if v.get('site_id') in ref['site_ids']];report['references'].append(ref)
        try:
            if any(parcel.get(k) for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·사용자 수정 필지 참조')
            i=resolve(before,front);bound=bind(front,{**before,'point_ids':original_ids,'segment_ids':original_segments},i);resolve(road,bound)
            trial['parcels'][pid]['extensions'][FRONTAGE]=bound
        except (ValueError,KeyError,TypeError) as exc:reasons.append('필지 '+pid+' · '+str(exc))
    from building_creator.core.road_curves import transform
    world=lambda value:transform(value,lambda p:point(d['frames'][value['frame_id']],p))
    old_world,new_world=world(before) if before is not None else None,world(road);new_strips=list(road_strips(new_world))
    from building_creator.core.vegetation import rows,plant_radius
    from building_creator.core.environment import polygon_distance
    old_strips=list(road_strips(old_world)) if old_world else []
    for settings in d['vegetation'].values():
        frame=d['frames'][settings['frame_id']]
        for kind,p in rows(settings):
            xy=point(frame,p[:3])[:2];radius=plant_radius(kind,p[3]);old_gap=min((polygon_distance(*xy,s) for s in old_strips),default=math.inf);new_gap=min(polygon_distance(*xy,s) for s in new_strips)
            if new_gap<radius-1e-7 and new_gap<old_gap-1e-7:reasons.append('기존 식생 '+str(p[6] if len(p)>6 else digest([kind,p]))+'의 여유 영역을 침범합니다. 브러시로 명시적으로 편집하세요.')
    # The connected proposal already checked EVERY affected road pair and only
    # permits overlap inside the explicit junction patch. Unconnected creation
    # and ordinary point editing keep their previous strict no-contact rule.
    paint_only=action=='LANES' and all(road.get(k)==before.get(k) for k in ('points','width','sidewalk'))
    curve_network=bool(linked and action in ('CURVE','LINEARIZE'))
    if curve_network:
        from building_creator.core.road_junctions import road_contact_reasons
        reasons.extend(road_contact_reasons(trial,{road_id}))
    for oid,other in (d['roads'].items() if connection is None and not paint_only and not curve_network else ()):
        if oid==road_id:continue
        for a in new_strips:
            if any(overlap(a,b)>1e-7 or any(meet(x,y,v,w) for x,y in zip(a,a[1:]+a[:1]) for v,w in zip(b,b[1:]+b[:1])) for b in road_strips(world(other))):reasons.append('다른 도로 '+oid+'와 교차·접촉합니다. 새 도로는 연결 대상을 함께 명시하고, 기존 도로는 교차로 도구를 사용하세요.');break
    for sid,site in d['sites'].items():
        access=site.get('access',[])
        if not access or old_world is None:continue
        anchor=point(d['frames'][site['frame_id']],access[0]);distance,old_z=support(old_world,*anchor[:2])
        if distance<=1e-6:
            ref={'site_id':sid,'placement_ids':[k for k,v in town.data['placements'].items() if v.get('site_id')==sid]};report['references'].append(ref)
            gap,new_z=support(new_world,*anchor[:2])
            if gap>1e-6 or abs(new_z-old_z)>1e-6:reasons.append('기존 진입로 '+sid+'의 도로 접속·높이를 보존할 수 없습니다.')
    try:
        desired=EnvironmentDocument(trial)
        for issue in conflicts(desired):reasons.append(issue['reason']+' · '+', '.join(issue['ids']))
    except (ValueError,KeyError,TypeError) as exc:reasons.append(str(exc));desired=env
    report['reasons']=list(dict.fromkeys(reasons))
    if report['reasons']:return {'environment':env,'city':town,'report':report,'blocked':True}
    trial['revision']=env.data['revision']+1
    return {'environment':EnvironmentDocument(trial),'city':town,'report':report,'blocked':False}
