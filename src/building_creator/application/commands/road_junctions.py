"""Atomic proposals for explicitly selected planar road connections."""
from copy import deepcopy
from building_creator.core.environment import latest_version
import math
from building_creator.application.commands.village import upgrade
from building_creator.core.environment import EnvironmentDocument,road_strips,conflicts,polygon_distance
from building_creator.core.city import CityDocument
from building_creator.core.values import new_id,digest
from building_creator.core.frames import point
from building_creator.core.roads import promote,validate_shape,support
from building_creator.core.road_junctions import VERSION,shape,project
from building_creator.core.regions import overlap,meet

def propose(environment,city,*,junction_id='',kind='T',road_a='',segment_a='',road_b='',segment_b='',point_b='',region_id='',height=None,width_a=None,walk_a=None,width_b=None,walk_b=None,coedit_crossings=False):
    env,town=upgrade(environment,city or CityDocument());d=env.to_dict();trial=deepcopy(d)
    old=d.get('road_junctions',{}).get(junction_id)
    if junction_id and not old:raise ValueError('선택한 기존 교차로 참조가 끊어졌습니다.')
    if old:
        kind=old['kind'];road_a,road_b=[m['road_id'] for m in old['members']];segment_a,segment_b=[m['segment_id'] for m in old['members']];point_b=old['members'][1].get('point_id','');region_id=old['region_id']
    if kind not in ('T','CROSS'):raise ValueError('T자 또는 십자를 선택하세요.')
    region=d['regions'].get(region_id);ids=[road_a,road_b]
    if not region or road_a==road_b or any(k not in d['roads'] for k in ids):raise ValueError('기존 구역과 서로 다른 두 도로·연결 구간을 명시적으로 선택하세요.')
    from building_creator.core.parcels import root
    ground=d['grounds'][root(d,region['ground_id'])]
    for value in (region,ground,d['grounds'][region['ground_id']],d.get('villages',{}).get(region['owner_id'],{}),old or {},*[d['roads'][k] for k in ids]):
        if any(value.get(k) for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·사용자 수정된 교차로·도로·구역·지면·소유자입니다.')
    if ground.get('applications') or d['grounds'][region['ground_id']].get('application_target'):raise ValueError('적용 지형은 먼저 적용을 Undo해야 합니다. 0.8.11 제한을 유지합니다.')
    for rid in ids:
        r=trial['roads'][rid]
        if any(r.get(k)!=region.get(k) for k in ('owner_id','frame_id','ground_id')) or r.get('region_id',region_id)!=region_id:raise ValueError('두 도로의 구역·지면·소유자·프레임이 다릅니다. 공동 편집은 후속입니다: '+rid)
        promote(r,rid,region_id)
    a,b=[trial['roads'][k] for k in ids]
    if segment_a not in a['segment_ids'] or segment_b not in b['segment_ids']:raise ValueError('연결할 두 기존 구간을 명시적으로 선택하세요.')
    from building_creator.core.road_curves import curved
    for road,sid,rid in ((a,segment_a,road_a),(b,segment_b,road_b)):
        if curved(road,sid):raise ValueError('교차로의 선택 접근 구간은 직선이어야 합니다. 곡선 핸들을 자동 변경하지 않습니다: '+rid+' / '+sid)
    ai=a['segment_ids'].index(segment_a);bi=b['segment_ids'].index(segment_b);ap,aq=a['points'][ai:ai+2];bp,bq=b['points'][bi:bi+2]
    ad=[aq[k]-ap[k] for k in (0,1)];bd=[bq[k]-bp[k] for k in (0,1)];den=ad[0]*bd[1]-ad[1]*bd[0]
    if abs(den)<1e-8:raise ValueError('평행·퇴화 도로는 T자·십자로 연결할 수 없습니다.')
    delta=[bp[k]-ap[k] for k in (0,1)];t=(delta[0]*bd[1]-delta[1]*bd[0])/den;xy=[ap[k]+t*ad[k] for k in (0,1)]
    if type(height) not in (float,int) or not math.isfinite(height):raise ValueError('접합 월드 높이를 명시하세요.')
    z=height-d['frames'][region['frame_id']]['origin'][2]
    # Blender's FloatProperty stores float32. Reading and confirming the same
    # authored level must not introduce a tiny grade on protected frontages.
    import struct
    original_z=old['center'][2] if old else ap[2]+t*(aq[2]-ap[2])
    original_world=original_z+d['frames'][region['frame_id']]['origin'][2]
    if struct.pack('f',height)==struct.pack('f',original_world):z=original_z
    j=deepcopy(old) if old else {k:region[k] for k in ('owner_id','frame_id','ground_id')}
    j.update(kind=kind,center=[*xy,z],region_id=region_id,members=[{'road_id':road_a,'segment_id':segment_a},{'road_id':road_b,'segment_id':segment_b}])
    if old:
        for m,previous in zip(j['members'],old['members']):m.update({k:v for k,v in previous.items() if k not in m})
    if kind=='T':
        if point_b not in b['point_ids'] or b['point_ids'].index(point_b) not in (0,len(b['points'])-1):raise ValueError('T자 가지 도로의 시작 또는 끝 제어점을 명시하세요.')
        pi=b['point_ids'].index(point_b)
        if pi not in (bi,bi+1):raise ValueError('선택 끝점과 가지 구간이 연결되지 않았습니다.')
        b['points'][pi]=[*xy,z];j['members'][1]['point_id']=point_b
    for r,w,s in ((a,width_a,walk_a),(b,width_b,walk_b)):
        if w is not None:r['width']=w
        if s is not None:r['sidewalk']=s
    jid=junction_id or new_id('rjct');trial['version']=latest_version(d['version'],VERSION);trial.setdefault('road_junctions',{})[jid]=j
    selected_ids=list(ids);affected=set(ids);junction_ids=set()
    while True:
        previous=set(affected)
        for key,value in trial['road_junctions'].items():
            members={m['road_id'] for m in value['members']}
            if members & affected:affected.update(members);junction_ids.add(key)
        if previous==affected:break
    ids=sorted(affected);junction_ids=sorted(junction_ids)
    report={'junction_id':jid,'kind':kind,'action':'EDIT' if old else 'CONNECT','selected_road_ids':selected_ids,'road_ids':ids,'junction_ids':junction_ids,'before_junction':old,'after_junction':j,'before_junctions':{k:d.get('road_junctions',{})[k] for k in junction_ids if k in d.get('road_junctions',{})},'after_junctions':{k:trial['road_junctions'][k] for k in junction_ids},'before_roads':{k:d['roads'][k] for k in ids},'after_roads':{k:trial['roads'][k] for k in ids},'references':[],'reasons':[]}
    reasons=report['reasons']
    def result(desired=env):return {'environment':desired,'city':town,'report':report,'blocked':bool(reasons)}
    from building_creator.core.road_crossings import coedit
    report['crossing_coedit_requested']=coedit_crossings
    report['crossing_changes'],crossing_reasons=coedit(d,trial,enabled=coedit_crossings)
    reasons.extend(crossing_reasons)
    if reasons:return result()
    try:
        for key in [*ids,*junction_ids]:
            value=trial['roads'].get(key) or trial['road_junctions'][key]
            if any(value.get(k) for k in ('locked','detached','user_modified','overrides')):raise ValueError('연결망의 잠금·분리·사용자 수정을 먼저 보존하세요: '+key)
        for rid in ids:validate_shape(trial['roads'][rid])
        desired=EnvironmentDocument(trial)
    except (ValueError,KeyError,TypeError) as exc:reasons.append(str(exc));return result()
    from building_creator.core.road_frontage import KEY,resolve,bind
    projected=project(trial);before_projected=project(d)
    masks=lambda rid:[shape(trial,value)[4] for value in trial['road_junctions'].values() if any(m['road_id']==rid for m in value['members'])]
    for pid,parcel in d.get('parcels',{}).items():
        front=parcel.get('extensions',{}).get(KEY,{})
        if front.get('road_id') not in ids:continue
        rid=front['road_id'];ref={'parcel_id':pid,'site_ids':[k for k,v in d['sites'].items() if v.get('parcel_id')==pid]};ref['placement_ids']=[k for k,v in town.data['placements'].items() if v.get('site_id') in ref['site_ids']];report['references'].append(ref)
        try:
            if any(parcel.get(k) for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·사용자 수정 필지 참조')
            previous=deepcopy(d['roads'][rid]);promote(previous,rid,region_id);index=resolve(d['roads'][rid],front);bound=bind(front,previous,index);resolve(trial['roads'][rid],bound)
            if any(polygon_distance(*front['entry']['road_edge'],mask)<.01 for mask in masks(rid)):raise ValueError('교차부가 기존 필지의 전면·진입 접속을 차지합니다.')
            p=front['entry']['road_edge'];_,z0=support(before_projected[rid],*p);_,z1=support(projected[rid],*p)
            if abs(z0-z1)>1e-6:raise ValueError('기존 필지 전면의 보호 접합 높이가 달라집니다.')
            trial['parcels'][pid]['extensions'][KEY]=bound
        except (ValueError,KeyError,TypeError) as exc:reasons.append('필지 '+pid+' · '+str(exc))
    from building_creator.core.road_curves import transform
    world=lambda r:transform(r,lambda p:point(d['frames'][r['frame_id']],p))
    from building_creator.core.vegetation import rows,plant_radius
    for rid in ids:
        old_strips=list(road_strips(world(d['roads'][rid])));new_strips=list(road_strips(world(trial['roads'][rid])))
        for settings in d['vegetation'].values():
            for kind,p in rows(settings):
                xy=point(d['frames'][settings['frame_id']],p[:3])[:2];radius=plant_radius(kind,p[3]);old_gap=min(polygon_distance(*xy,s) for s in old_strips);gap=min(polygon_distance(*xy,s) for s in new_strips)
                if gap<radius-1e-7 and gap<old_gap-1e-7:reasons.append('기존 식생 '+str(p[6] if len(p)>6 else digest([kind,p]))+'의 여유를 침범합니다.')
    # Reuse the same complete mask-aware check for junction and curve edits.
    from building_creator.core.road_junctions import road_contact_reasons
    reasons.extend(road_contact_reasons(trial,affected))
    for sid,site in d['sites'].items():
        if not site.get('access'):continue
        anchor=point(d['frames'][site['frame_id']],site['access'][0])
        for rid in ids:
            r=d['roads'][rid];local=point(d['frames'][r['frame_id']],anchor,inverse=True);gap,z0=support(before_projected[rid],*local[:2])
            if gap>1e-6:continue
            report['references'].append({'site_id':sid,'placement_ids':[k for k,v in town.data['placements'].items() if v.get('site_id')==sid]})
            gap,z1=support(projected[rid],*local[:2])
            if gap>1e-6 or abs(z0-z1)>1e-6 or any(polygon_distance(*local[:2],mask)<.01 for mask in masks(rid)):reasons.append('기존 진입로 '+sid+'의 접속·보호 높이를 보존할 수 없습니다.')
    try:
        desired=EnvironmentDocument(trial)
        for issue in conflicts(desired):reasons.append(issue['reason']+' · '+', '.join(issue['ids']))
    except ValueError as exc:reasons.append(str(exc))
    report['reasons']=list(dict.fromkeys(reasons))
    if report['reasons']:return result()
    trial['revision']=env.data['revision']+1
    return result(EnvironmentDocument(trial))
