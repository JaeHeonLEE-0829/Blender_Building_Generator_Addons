"""Explicit parcel attachments; all mutations remain proposals."""
from copy import deepcopy
from building_creator.core.values import new_id
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.fences import VERSION,INTEGRAL_VERSION,FLAGS,edges,ordered_edges,layout,access,support_token,sample_points
from building_creator.application.commands.village import upgrade

def _protect_joint_bindings(document, before, parts, changed_edges):
    from building_creator.core.fence_assets import KEY as ASSETS
    from building_creator.core.fence_topology import KEY as TOPOLOGY
    extensions = before.get('extensions', {})
    assets = extensions.get(ASSETS, {})
    bound_ids = set(assets.get('panels', {})) | set(assets.get('history', {}))
    routes = extensions.get(TOPOLOGY, {}).get('routes', {})
    routed_ids = {route['part_id'] for route in routes.values()}
    if not bound_ids and not routed_ids and not any('identity_fence_id' in before['edges'][eid] for eid in changed_edges):
        return
    after = {part['part_id']: part for part in parts}
    for part in layout(document, before):
        part_id = part['part_id']
        if part['edge_id'] not in changed_edges or part['role'] not in ('PANEL', 'POST'):
            continue
        if part_id in bound_ids or part_id in routed_ids or 'identity_fence_id' in part:
            if after.get(part_id) != part:
                raise ValueError('이음 변경이 자산·이력 또는 분할/병합 대응 부품을 변경합니다: '
                                 + part['edge_id'] + ' / ' + part_id)


def propose(environment,city,parcel_id,action,*,edge=0,scope='ALL',kit='CONCRETE',material='LIGHT',height=1.2,inset=.3,mode='FOLLOW',omitted=False,gate_kind='NONE',gate_width=3.,gate_position=.5,site_id='',opened=True,sample=None,joint_style='KEEP'):
    env,town=upgrade(environment,city);d=env.to_dict();p=d.get('parcels',{}).get(parcel_id)
    if p is None:raise ValueError('기존 필지를 명시적으로 선택하세요.')
    before=next((f for f in d.get('fences',{}).values() if f['parcel_id']==parcel_id and not f.get('shared')),None)
    from building_creator.core.fence_seams import joins
    if before and joins(before):raise ValueError('절단 접합 담장은 반대쪽 담장과 함께 편집해야 합니다. 한쪽 편집/제거는 차단합니다: '+before['fence_id']+' / '+' / '.join(sorted(v['other_fence_id'] for v in joins(before).values())))
    if action=='CREATE' and before:raise ValueError('이미 담장이 있는 필지입니다. 기존 담장 편집/제거를 명시적으로 선택하세요: '+before['fence_id'])
    if action not in ('CREATE','EDIT','REMOVE') or action!='CREATE' and not before:raise ValueError('편집/제거할 기존 담장이 없습니다.')
    if not 0<=edge<len(p['polygon']):raise ValueError('기존 경계 구간을 명시적으로 선택하세요.')
    if joint_style not in ('KEEP','SEPARATE','INTEGRAL'):raise ValueError('지원하지 않는 담장 패널 이음 방식입니다: '+str(joint_style))
    references=[{'parcel_id':parcel_id,'site_ids':[sid for sid,s in d['sites'].items() if s.get('parcel_id')==parcel_id]}]
    references[0]['placement_ids']=[pid for pid,v in town.data['placements'].items() if v.get('site_id') in references[0]['site_ids']]
    from building_creator.core.parcels import root
    gid=root(d,p['ground_id'])
    protected=[p,d['regions'][p['region_id']],d['grounds'][p['ground_id']],d['grounds'][gid],d.get('villages',{}).get(p['owner_id'],{}),before or {}]
    protected.extend(d['sites'][s] for s in references[0]['site_ids']);protected.extend(town.data['placements'][v] for v in references[0]['placement_ids'])
    if any(v.get(k) for v in protected for k in FLAGS):raise ValueError('잠금·분리·사용자 수정·오버라이드된 필지/대지/배치/담장입니다. 먼저 명시적으로 보존·해제하세요.')
    f=deepcopy(before) if before else {'fence_id':new_id('fenc'),'parcel_id':parcel_id,**{k:p[k] for k in ('region_id','ground_id','owner_id','frame_id')},'boundary_snapshot':{k:deepcopy(p[k]) for k in ('polygon','point_ids')},'edges':{new_id('fed'):{'points':list(pair)} for pair in edges(p)},'extensions':{}}
    fid=f['fence_id'];report={'fence_id':fid,'parcel_id':parcel_id,'action':action,'before':before,'after':None,'references':references,'reasons':[],'parts':[],'edge_ids':[]}
    trial=deepcopy(d);trial['version']=latest_version(d['version'],VERSION);trial.setdefault('fences',{})
    if action=='REMOVE':
        # Unknown authored records/attachments must never be discarded by removal.
        known={'fence_id','parcel_id','region_id','ground_id','owner_id','frame_id','boundary_snapshot','edges','gate','samples','support_token','extensions',*FLAGS}
        gate_known={'gate_id','edge_id','kind','width','position','site_id','opened','level'}
        from building_creator.core.fence_topology import KEY as TOPOLOGY
        from building_creator.core.fence_assets import KEY as FENCE_ASSETS,known as known_assets
        asset_record=f.get('extensions',{}).get(FENCE_ASSETS)
        if asset_record is not None and not known_assets(asset_record):raise ValueError('미지원 담장 자산 기록을 보존합니다: '+fid)
        if set(f)-known or {k:v for k,v in f.get('extensions',{}).items() if k not in (TOPOLOGY,FENCE_ASSETS)} or any(set(v)-{'part_id','fence_id'} for v in f.get('extensions',{}).get(TOPOLOGY,{}).get('routes',{}).values()) or set(f.get('gate',{}))-gate_known or any(set(v)-{'points','kit','material','height','inset','mode','omitted','identity_fence_id','joint_style'} or v.get('joint_style','SEPARATE') not in ('SEPARATE','INTEGRAL') for v in f['edges'].values()):raise ValueError('담장 미지 데이터·부착물을 먼저 명시적으로 보존하세요: '+fid)
        if asset_record is not None:
            from building_creator.core.fence_archive import retain,ENVIRONMENT_VERSION
            owner=f['owner_id'];village=trial.get('villages',{}).get(owner)
            if village is None:raise ValueError('담장 자산을 보존할 소유 마을이 없습니다: '+fid)
            retain(village,owner,f);trial['version']=latest_version(trial['version'],ENVIRONMENT_VERSION)
            report['retained_fence_id']=fid
        del trial['fences'][fid]
    else:
        selected=ordered_edges(p,f)
        joint_changes={}
        for i,(eid,e) in enumerate(selected):
            if action=='CREATE' or scope=='ALL' or i==edge:
                if any(e.get(k) for k in FLAGS):raise ValueError('잠금·분리·사용자 수정된 담장 경계입니다: '+eid)
                previous=e.get('joint_style','SEPARATE')
                if joint_style!='KEEP' and joint_style!=previous:
                    if previous not in ('SEPARATE','INTEGRAL'):raise ValueError('기존 미지원 이음 방식을 보존합니다: '+eid)
                    joint_changes[eid]=(previous,joint_style)
                    if joint_style=='INTEGRAL':
                        e['joint_style']='INTEGRAL'
                        trial['version']=latest_version(trial['version'],INTEGRAL_VERSION)
                    else:
                        e.pop('joint_style',None)
                e.update(kit=kit,material=material,height=height,inset=inset,mode=mode,omitted=omitted)
                report['edge_ids'].append(eid)
        gate=f.get('gate')
        if gate_kind=='KEEP':
            if action=='CREATE':raise ValueError('신규 담장의 대문 종류 또는 없음을 명시적으로 선택하세요.')
        elif gate_kind=='NONE':
            if gate and set(gate)-{'gate_id','edge_id','kind','width','position','site_id','opened','level'}:raise ValueError('대문 미지 데이터를 먼저 보존하세요.')
            f.pop('gate',None)
        else:
            if gate and any(gate.get(k) for k in FLAGS):raise ValueError('잠금·분리·사용자 수정된 대문입니다: '+gate['gate_id'])
            gate=gate or {'gate_id':new_id('gate')};gate.update(edge_id=selected[edge][0],kind=gate_kind,width=gate_width,position=gate_position,site_id=site_id,opened=opened);f['gate']=gate
        report['after']=f
        if joint_changes:report['joint_changes']=joint_changes
        try:
            parts=layout(trial,f);access(trial,f,parts,measure=True)
            if before and joint_changes:_protect_joint_bindings(d,before,parts,joint_changes)
            if sample is None:raise ValueError('실제 지면 접지 확인이 필요합니다.')
            f['samples']={v['part_id']:[sample(q) for q in sample_points(v)] for v in parts}
            f['support_token']=support_token(trial,f);report['parts']=parts
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:report['reasons'].append(str(exc))
        trial['fences'][fid]=f
    try:
        desired=EnvironmentDocument(trial)
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:report['reasons'].append(str(exc));desired=env
    if report['reasons']:return {'environment':env,'city':town,'report':report,'blocked':True}
    trial['revision']=env.data['revision']+1
    return {'environment':EnvironmentDocument(trial),'city':town,'report':report,'blocked':False}


def restore(environment,city,parcel_id,fence_id,*,confirmed_parcels=()):
    """Propose restoration of an exact archived independent fence, or block."""
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 기존 환경·도시가 필요합니다.')
    d=environment.to_dict();parcel=d.get('parcels',{}).get(parcel_id)
    if not parcel:raise ValueError('복원할 기존 필지를 명시적으로 선택하세요: '+parcel_id)
    owner=parcel['owner_id'];village=d.get('villages',{}).get(owner)
    from building_creator.core.fence_archive import KEY,known
    archive=(village or {}).get('extensions',{}).get(KEY)
    if not known(archive) or fence_id not in archive['fences']:raise ValueError('보존된 담장을 명시적으로 선택하세요: '+fence_id)
    fence=deepcopy(archive['fences'][fence_id])
    shared=bool(fence.get('shared'));members=deepcopy(fence.get('shared',{}).get('members',[]))
    owners={m['parcel_id'] for m in members} if shared else {fence['parcel_id']}
    if fence['parcel_id']!=parcel_id or fence['owner_id']!=owner:raise ValueError('보존 담장의 원래 소유 필지가 다릅니다: '+fence_id+' / '+parcel_id)
    if shared and (set(confirmed_parcels)!=owners or len(set(confirmed_parcels))!=len(confirmed_parcels)):
        raise ValueError('공유 담장 복원에는 모든 소속 필지를 명시적으로 확인하세요: '+fence_id+' / '+', '.join(sorted(owners)))
    if fence_id in d.get('fences',{}) or not shared and any(f.get('parcel_id')==parcel_id and not f.get('shared') for f in d.get('fences',{}).values()):raise ValueError('기존 담장과 중복 복원하지 않습니다: '+fence_id+' / '+parcel_id)
    from building_creator.core.parcels import root
    deps=[village,fence,*fence['edges'].values(),*members];references=[]
    for pid in sorted(owners):
        p=d.get('parcels',{}).get(pid)
        if not p or any(p[k]!=parcel[k] for k in ('owner_id','frame_id','ground_id','region_id')):raise ValueError('공유 필지 소유자·프레임·지면·구역을 보존할 수 없습니다: '+fence_id+' / '+pid)
        deps.extend([p,d['regions'][p['region_id']],d['grounds'][p['ground_id']],d['grounds'][root(d,p['ground_id'])]])
        sites=[sid for sid,v in d['sites'].items() if v.get('parcel_id')==pid]
        placements=[key for key,v in city.data['placements'].items() if v.get('site_id') in sites]
        deps.extend(d['sites'][sid] for sid in sites);deps.extend(city.data['placements'][key] for key in placements)
        references.append({'parcel_id':pid,'site_ids':sites,'placement_ids':placements})
    if any(v.get(k) for v in deps for k in FLAGS):raise ValueError('잠금·분리·사용자 수정된 담장 또는 참조 대상을 보존합니다: '+fence_id)
    report={'fence_id':fence_id,'parcel_id':parcel_id,'action':'RESTORE','before':None,'after':fence,
            'references':references,'reasons':[],'parts':[],'edge_ids':list(fence['edges']),
            'retained_fence_id':None,'shared':shared,'members':members,'related':[]}
    result={'environment':environment,'city':city,'report':report,'blocked':True}
    try:
        d.setdefault('fences',{})[fence_id]=fence
        del d['villages'][owner]['extensions'][KEY]['fences'][fence_id]
        if not d['villages'][owner]['extensions'][KEY]['fences']:del d['villages'][owner]['extensions'][KEY]
        d['revision']+=1;desired=EnvironmentDocument(d);report['parts']=layout(d,fence)
        result.update(environment=desired,blocked=False)
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:report['reasons'].append(str(exc))
    return result
