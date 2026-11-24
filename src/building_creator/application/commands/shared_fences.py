"""Explicit two-parcel joint edits on the existing fence authority."""
from copy import deepcopy
from building_creator.core.values import new_id
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.fences import FLAGS,layout,support_token
from building_creator.core.shared_fences import VERSION,FIELDS,member,adjacency
from building_creator.application.commands.village import upgrade

def references(d,city,pids):
    result=[]
    for pid in pids:
        sites=[k for k,s in d['sites'].items() if s.get('parcel_id')==pid]
        result.append({'parcel_id':pid,'site_ids':sites,'placement_ids':[k for k,p in city.data['placements'].items() if p.get('site_id') in sites]})
    return result

def propose(environment,city,parcel_a,edge_a,parcel_b,edge_b,action,*,fence_id='',kit='METAL',material='DARK',height=1.2,inset=0.,mode='FOLLOW',omitted=False,gate_kind='NONE',sample=None,joint_parcel_ids=()):
    env,town=upgrade(environment,city);d=env.to_dict();before=d.get('fences',{}).get(fence_id) if fence_id else None
    fid=fence_id or new_id('fenc');pids=[parcel_a,parcel_b]
    report={'fence_id':fid,'parcel_id':parcel_a,'action':action,'before':before,'after':None,'references':references(d,town,pids),'reasons':[],'parts':[],'parts_before':[],'edge_ids':[],'members':[],'related':[],'shared':True}
    result={'environment':env,'city':town,'report':report,'blocked':True};reasons=report['reasons']
    try:
        if action not in ('CREATE','EDIT','REMOVE'):raise ValueError('공유 담장 생성·공동 편집·제거를 명시적으로 선택하세요.')
        if action=='CREATE' and before:raise ValueError('기존 담장을 신규 생성으로 덮어쓰지 않습니다: '+fid)
        if action!='CREATE' and (not before or not before.get('shared')):raise ValueError('기존 공유 담장을 명시적으로 선택하세요: '+fid)
        from building_creator.core.shared_boundary_spans import extended,validate as validate_span
        expanded=bool(before and extended(before))
        anchors=[member(d,parcel_a,edge_a),member(d,parcel_b,edge_b)]
        if expanded:
            rows=validate_span(d,before);required={m['parcel_id'] for m in before['shared']['members']};chosen=set(joint_parcel_ids)
            if chosen!=required or len(chosen)!=len(joint_parcel_ids):raise ValueError('이 공유 담장의 모든 필지를 공동 편집 대상으로 명시적으로 확인하세요: '+' / '.join(sorted(required))+' / '+fid)
            eid,edge=next(iter(before['edges'].items()));by_id={m['member_id']:m for m in before['shared']['members']};opposite={r['member_id'] for r in rows if r['side']!=before['shared']['spine']['normal_sign']}
            if parcel_a!=before['parcel_id'] or anchors[0]['points']!=edge['points'] or not any(by_id[mid]['parcel_id']==parcel_b and by_id[mid]['points']==anchors[1]['points'] for mid in opposite):raise ValueError('공유 담장의 기준·반대쪽 경계 값이 달라졌습니다. 기존 값을 다시 읽으세요: '+fid)
            members=deepcopy(before['shared']['members']);pids=sorted(required);report['references']=references(d,town,pids)
        else:
            members=anchors;adjacency(d,members)
            if before and [(m['parcel_id'],m['points']) for m in before['shared']['members']]!=[(m['parcel_id'],m['points']) for m in members]:raise ValueError('선택한 두 필지·구간이 기존 공동 편집 대상과 다릅니다. 값 읽기로 대상을 확인하세요: '+fid)
        report['members']=members
        if gate_kind not in ('NONE','KEEP'):raise ValueError('공유 구간 대문은 지원하지 않습니다: '+fid+' / '+' / '.join(pids))
        from building_creator.core.parcels import root
        deps=[before or {}]
        for pid in pids:
            p=d['parcels'][pid];deps.extend((p,d['regions'][p['region_id']],d['grounds'][p['ground_id']],d['grounds'][root(d,p['ground_id'])],d.get('villages',{}).get(p['owner_id'],{})))
        for ref in report['references']:
            deps.extend(d['sites'][sid] for sid in ref['site_ids']);deps.extend(town.data['placements'][pid] for pid in ref['placement_ids'])
        if before:deps.extend([*before['edges'].values(),*before['shared']['members']])
        if any(v.get(k) for v in deps for k in FLAGS):raise ValueError('양쪽 잠금·분리·사용자 수정·오버라이드를 보존합니다: '+' / '.join(pids)+' / '+fid)
        if before and before.get('attachments'):raise ValueError('공유 담장 부착물을 자동 재연결하지 않습니다: '+fid+' / '+str(before['attachments']))
        a=d['parcels'][parcel_a]
        f=deepcopy(before) if before else {'fence_id':fid,'parcel_id':parcel_a,**{k:a[k] for k in FIELDS},'boundary_snapshot':deepcopy(members[0]['boundary_snapshot']),'shared':{'members':members},'edges':{new_id('fed'):{'points':list(members[0]['points'])}},'extensions':{}}
        if before:report['parts_before']=layout(d,before)
        eid,e=next(iter(f['edges'].items()));report['edge_ids']=[eid]
        for oid,other in d.get('fences',{}).items():
            affected={m['parcel_id'] for m in other['shared']['members']} if other.get('shared') else {other['parcel_id']}
            if not affected.intersection(pids):continue
            related_parts=layout(d,other)
            report['related'].append({'fence_id':oid,'parcel_ids':sorted(affected),'edge_ids':list(other['edges']),'part_ids':[p['part_id'] for p in related_parts],'roles':{p['part_id']:p['role'] for p in related_parts},'gate_id':other.get('gate',{}).get('gate_id'),'attachments':deepcopy(other.get('attachments')),'changed':oid==fid})
        trial=deepcopy(d);trial['version']=latest_version(d['version'],VERSION);trial.setdefault('fences',{})
        if action=='REMOVE':
            known={'fence_id','parcel_id',*FIELDS,'boundary_snapshot','shared','edges','samples','support_token','extensions',*FLAGS}
            shared_known={'members','version','spine'} if expanded else {'members'}
            spine=f['shared'].get('spine',{});unknown_spine=bool(set(spine)-{'start','end','normal_sign'} or any(set(spine.get(k,{}))-{'member_id','fraction'} for k in ('start','end')))
            from building_creator.core.fence_assets import KEY as FENCE_ASSETS,known as known_assets
            asset_record=f.get('extensions',{}).get(FENCE_ASSETS)
            if asset_record is not None and (not known_assets(asset_record) or set(joint_parcel_ids)!=set(pids) or len(set(joint_parcel_ids))!=len(joint_parcel_ids)):raise ValueError('공유 담장 자산 보존에는 모든 소속 필지를 명시적으로 확인하세요: '+fid+' / '+', '.join(sorted(pids)))
            if set(f)-known or {k:v for k,v in f.get('extensions',{}).items() if k!=FENCE_ASSETS} or set(f['shared'])-shared_known or unknown_spine or any(set(m)-{'parcel_id','points','boundary_id','boundary_snapshot','member_id'} for m in f['shared']['members']) or any(set(v)-{'points','kit','material','height','inset','mode','omitted'} for v in f['edges'].values()):raise ValueError('공유 담장 미지 데이터·부착물을 먼저 보존하세요: '+fid)
            if asset_record is not None:
                from building_creator.core.fence_archive import retain,ENVIRONMENT_VERSION
                owner=f['owner_id'];village=trial.get('villages',{}).get(owner)
                if village is None:raise ValueError('공유 담장을 보존할 소유 마을이 없습니다: '+fid)
                retain(village,owner,f);trial['version']=latest_version(trial['version'],ENVIRONMENT_VERSION);report['retained_fence_id']=fid
            del trial['fences'][fid]
        else:
            e.update(kit=kit,material=material,height=height,inset=inset,mode=mode,omitted=omitted);report['after']=f
            parts=layout(trial,f);report['parts']=parts
            if sample is None:raise ValueError('공유 경계 양쪽의 실제 지면 접지 확인이 필요합니다.')
            f['samples']={p['part_id']:[sample(q) for q in (p['a'],[(p['a'][i]+p['b'][i])/2 for i in (0,1)],p['b'],*p['footprint'])] for p in parts}
            f['support_token']=support_token(trial,f);trial['fences'][fid]=f
        trial['revision']=env.data['revision']+1;desired=EnvironmentDocument(trial)
        result.update(environment=desired,blocked=False)
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:reasons.append(str(exc))
    report['reasons']=list(dict.fromkeys(reasons));return result
