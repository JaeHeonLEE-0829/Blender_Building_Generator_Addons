"""Replace one explicitly selected physical panel in the Environment authority."""
from copy import deepcopy
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.fences import layout,FLAGS
from building_creator.core.fence_assets import assign,checked,ENVIRONMENT_VERSION


def propose(environment,city,fence_id,part_id,record,*,confirmed_parcels=()):
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 환경·도시가 필요합니다.')
    d=environment.to_dict();fence=d.get('fences',{}).get(fence_id)
    if fence is None:raise ValueError('기존 담장을 명시적으로 선택하세요: '+fence_id)
    owners={fence['parcel_id']}
    if fence.get('shared'):owners={m['parcel_id'] for m in fence['shared']['members']}
    if fence.get('shared') and set(confirmed_parcels)!=owners:
        raise ValueError('공유 담장의 모든 필지를 명시적으로 확인하세요: '+fence_id+' / '+', '.join(sorted(owners)))
    protected=[fence,d['regions'][fence['region_id']],d['grounds'][fence['ground_id']],d['villages'][fence['owner_id']]]+[d['parcels'][pid] for pid in owners]
    if any(item.get(k) for item in protected for k in FLAGS):raise ValueError('잠금·분리·사용자 수정된 담장 또는 소속 대상을 변경하지 않습니다: '+fence_id)
    before=deepcopy(fence);parts=layout(d,fence)
    part=next((p for p in parts if p['part_id']==part_id and p['role'] in ('PANEL','POST','END','CORNER','SWING','SLIDE')),None)
    if part is None:raise ValueError('기존 패널을 명시적으로 선택하세요: '+part_id)
    edge=fence.get('edges',{}).get(part['edge_id'],{})
    if any(edge.get(k) for k in FLAGS):raise ValueError('잠금·분리·사용자 수정된 담장 경계를 변경하지 않습니다: '+part['edge_id'])
    samples=fence['samples'][part_id]
    slope_mode=part['mode'] if record is not None and part['role']=='PANEL' and max(samples)-min(samples)>1e-4 else None
    candidate=assign(fence,part_id,record,role=part['role'],slope_mode=slope_mode)
    if record is not None and part.get('boundary_clips'):
        from building_creator.core.fence_assets import KEY
        from building_creator.generators.fence_assets import panel
        from building_creator.core.fence_seams import distance
        geometry=panel(record,part,samples,fence_id,slope_mode)
        crosses=any(distance(clip,vertex)<0 for clip in part['boundary_clips'] for vertex in geometry['vertices'])
        asset_record=candidate['extensions'][KEY];asset_record.setdefault('history',{});asset_record.setdefault('modes',{})
        if crosses and asset_record['version']!='1.9.0':asset_record['version']='1.8.0'
        elif asset_record['version'] not in ('1.8.0','1.9.0'):asset_record['version']='1.7.0'
    checked(candidate,parts)
    from building_creator.core.fences import access
    access(d,candidate,parts)
    d['fences'][fence_id]=candidate;d['version']=latest_version(d['version'],ENVIRONMENT_VERSION);d['revision']+=1
    references=[]
    for pid in sorted(owners):
        sites=[sid for sid,v in d['sites'].items() if v.get('parcel_id')==pid]
        references.append({'parcel_id':pid,'site_ids':sites,'placement_ids':[k for k,v in city.data['placements'].items() if v.get('site_id') in sites]})
    result={'environment':environment,'city':city,'blocked':False,'report':{'action':'RESET_PANEL' if record is None else 'REPLACE_PANEL','fence_id':fence_id,'part_id':part_id,'before':before,'after':candidate,'parcel_id':fence['parcel_id'],'references':references,'parts':parts,'edge_ids':[part['edge_id']],'reasons':[],'shared':bool(fence.get('shared')),'members':deepcopy(fence.get('shared',{}).get('members',[])),'related':[]}}
    try:result['environment']=EnvironmentDocument(d)
    except (ValueError,KeyError,TypeError) as exc:result['blocked']=True;result['report']['reasons'].append(str(exc))
    return result


def propose_pair(environment,city,fence_id,part_id,record,*,confirmed_parcels=()):
    """Apply one explicitly selected original to both reciprocal seam ends."""
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 환경·도시가 필요합니다.')
    if record is None:raise ValueError('양쪽에 적용할 사용자 자산을 명시적으로 선택하세요.')
    from building_creator.core.fence_asset_seams import pair
    from building_creator.core.fence_assets import KEY
    from building_creator.core.parcels import root
    d=environment.to_dict();members=pair(d,fence_id,part_id);pids={f['parcel_id'] for f,p in members}
    if len(confirmed_parcels)!=len(set(confirmed_parcels)) or set(confirmed_parcels)!=pids:
        raise ValueError('자산을 적용할 접합 양쪽 필지를 명시적으로 확인하세요: '+', '.join(sorted(pids)))
    references=[];before=[deepcopy(f) for f,p in members]
    for f,p in members:
        parcel=d['parcels'][f['parcel_id']];sites=[sid for sid,s in d['sites'].items() if s.get('parcel_id')==f['parcel_id']]
        placements=[pid for pid,v in city.data['placements'].items() if v.get('site_id') in sites]
        deps=[f,f['edges'][p['edge_id']],parcel,d['regions'][f['region_id']],d['grounds'][f['ground_id']],d['grounds'][root(d,f['ground_id'])],d['villages'][f['owner_id']]]
        deps.extend(d['sites'][sid] for sid in sites);deps.extend(city.data['placements'][pid] for pid in placements)
        if any(v.get(k) for v in deps for k in FLAGS) or f.get('attachments'):raise ValueError('접합 양쪽의 잠금·분리·사용자 수정·부착물을 보존합니다: '+f['fence_id'])
        candidate=assign(f,p['part_id'],record,role=p['role'])
        value=candidate['extensions'][KEY];value.setdefault('history',{});value.setdefault('modes',{});value['version']='1.9.0'
        d['fences'][f['fence_id']]=candidate
        references.append({'parcel_id':f['parcel_id'],'site_ids':sites,'placement_ids':placements})
    for f,p in members:
        candidate=d['fences'][f['fence_id']];checked(candidate,layout(d,candidate),allow_seam=True)
    d['version']=latest_version(d['version'],ENVIRONMENT_VERSION);d['revision']+=1;desired=EnvironmentDocument(d)
    after=[deepcopy(desired.data['fences'][f['fence_id']]) for f,p in members]
    return {'environment':desired,'city':city,'blocked':False,'report':{'action':'REPLACE_SEAM_PARTS','fence_id':fence_id,'part_id':part_id,'parcel_id':members[0][0]['parcel_id'],
        'before':before[0],'after':after[0],'before_fences':before,'after_fences':after,'fence_ids':[f['fence_id'] for f in after],
        'references':references,'parts':[part for f in after for part in layout(desired.data,f)],'edge_ids':[p['edge_id'] for f,p in members],
        'asset_part_ids':[p['part_id'] for f,p in members],'reasons':[]}}
