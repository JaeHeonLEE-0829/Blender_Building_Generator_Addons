"""Explicit member correspondence; one physical shared fence is never cloned."""
from copy import deepcopy
import math
from building_creator.core.values import stable_id,canonical_json
from building_creator.core.regions import cross,on,area
from building_creator.core.shared_boundary_spans import upgrade,basis,validate,ENVIRONMENT_VERSION

FLAGS=('locked','detached','user_modified','overrides')
MEMBER_FIELDS={'parcel_id','points','boundary_id','boundary_snapshot','member_id',*FLAGS}


def joint_neighbors(data,source_ids):
    selected=set(source_ids);result={}
    for fid,fence in sorted(data.get('fences',{}).items()):
        members={m['parcel_id'] for m in fence.get('shared',{}).get('members',[])}
        if not selected.intersection(members):continue
        for pid in sorted(members-selected):result.setdefault(pid,[]).append(fid)
    return result


def _parameter(a,b,q):
    if q==a:return 0
    if q==b:return 1
    v=[b[k]-a[k] for k in (0,1)];return sum((q[k]-a[k])*v[k] for k in (0,1))/sum(x*x for x in v)


def remap(before,desired,source_parcels,result_ids,*,joint_parcel_ids=()):
    from building_creator.core.shared_fences import segment,member
    from building_creator.core.fences import layout,support_token
    from building_creator.core.parcels import editable,root
    from building_creator.core.fence_topology import semantic
    affected={fid:f for fid,f in before.get('fences',{}).items() if f.get('shared') and any(m['parcel_id'] in source_parcels for m in f['shared']['members'])}
    if not affected:return None
    explicit=set(source_parcels)|set(joint_parcel_ids);required={m['parcel_id'] for f in affected.values() for m in f['shared']['members']}
    if set(joint_parcel_ids)-set(before['parcels']):raise ValueError('명시한 공동 대응 필지 참조가 끊어졌습니다: '+' / '.join(sorted(set(joint_parcel_ids)-set(before['parcels']))))
    if set(joint_parcel_ids)-required:raise ValueError('현재 공유 담장과 관계없는 공동 대상은 먼저 제외하세요: '+' / '.join(sorted(set(joint_parcel_ids)-required)))
    if required-explicit:raise ValueError('공유 담장 이웃을 공동 대응 대상으로 명시하세요: '+' / '.join(sorted(required-explicit))+' / '+' / '.join(sorted(affected)))
    for pid in required:
        p=before['parcels'][pid];editable(before,p)
        deps=[p,before['regions'][p['region_id']],before['grounds'][p['ground_id']],before['grounds'][root(before,p['ground_id'])],before.get('villages',{}).get(p['owner_id'],{})]
        if any(v.get(flag) for v in deps for flag in FLAGS):raise ValueError('공동 대응 이웃의 잠금·분리·직접 수정·오버라이드를 보존합니다: '+pid)
    results={};correspondence=[];part_rows=[]
    for fid,original in affected.items():
        if any(v.get(flag) for v in [original,*original['edges'].values(),*original['shared']['members']] for flag in FLAGS) or original.get('attachments'):raise ValueError('공유 담장·부착물의 잠금·분리·직접 수정을 보존합니다: '+fid)
        f=upgrade(before,original);a,b,n=basis(before,f);old_members=f['shared']['members'];members={};aliases={};old_side=f['shared']['spine']['normal_sign']
        for old in old_members:
            source_a,source_b=segment(before,old);candidates=[]
            if old['parcel_id'] not in source_parcels:candidates=[deepcopy(old)]
            else:
                for pid in result_ids:
                    p=desired['parcels'][pid]
                    if any(p[k]!=original[k] for k in ('ground_id','frame_id','owner_id','region_id')):raise ValueError('공유 담장 결과의 소유자·좌표계·지면·구역이 다릅니다: '+pid)
                    for i,(x,y) in enumerate(zip(p['polygon'],p['polygon'][1:]+p['polygon'][:1])):
                        if max(abs(cross(a,b,q)) for q in (x,y))>1e-7:continue
                        values=[_parameter(a,b,q) for q in (x,y)]
                        if min(1,max(values))-max(0,min(values))<=.01/math.dist(a,b):continue
                        old_direction=1 if _parameter(a,b,source_b)>_parameter(a,b,source_a) else -1
                        old_winding=1 if area(before['parcels'][old['parcel_id']]['polygon'])>0 else -1
                        new_direction=1 if values[1]>values[0] else -1;new_winding=1 if area(p['polygon'])>0 else -1
                        if old_direction*old_winding!=new_direction*new_winding:continue
                        # Multiple old members on this side must not all claim
                        # every new edge. Match actual positive source overlap.
                        t=[_parameter(source_a,source_b,q) for q in (x,y)]
                        if min(1,max(t))-max(0,min(t))<=.01/math.dist(source_a,source_b):continue
                        candidates.append(member(desired,pid,i))
                candidates.sort(key=lambda m:(min(_parameter(source_a,source_b,q) for q in segment(desired,m)),m['boundary_id']))
            if not candidates:raise ValueError('공유 담장의 원래 경계를 결과 필지에 대응할 수 없습니다: '+fid+' / '+old['member_id'])
            extras={k:deepcopy(v) for k,v in old.items() if k not in MEMBER_FIELDS}
            if len(candidates)!=1 and extras:raise ValueError('공유 경계의 미지 부착물을 여러 결과에 복제하지 않습니다: '+old['member_id'])
            if extras and any(m['boundary_id']!=old['boundary_id'] for m in candidates):raise ValueError('공유 경계의 미지 부착물을 변경된 구간으로 추측 대응하지 않습니다: '+old['member_id'])
            aliases[old['member_id']]=[]
            for index,m in enumerate(candidates):
                m={**deepcopy(extras),**m};m['member_id']=old['member_id'] if index==0 else stable_id('fmem',fid,old['member_id'],m['boundary_id'])
                for flag in FLAGS:
                    if flag in old:m[flag]=deepcopy(old[flag])
                key=(m['parcel_id'],tuple(m['points']))
                if key in members:
                    existing=members[key]
                    if canonical_json({k:v for k,v in existing.items() if k not in ('member_id',)})!=canonical_json({k:v for k,v in m.items() if k not in ('member_id',)}):raise ValueError('합쳐질 공유 경계의 미지 데이터가 충돌합니다: '+fid)
                    if m['member_id']<existing['member_id']:
                        retired=existing['member_id'];members[key]=m
                        for values in aliases.values():
                            for j,value in enumerate(values):
                                if value==retired:values[j]=m['member_id']
                    else:m=existing
                else:members[key]=m
                aliases[old['member_id']].append(m['member_id'])
        values=list(members.values())
        def side(m):
            x,y=segment(desired,m);return (1 if area(desired['parcels'][m['parcel_id']]['polygon'])>0 else -1)*(1 if _parameter(a,b,y)>_parameter(a,b,x) else -1)
        values.sort(key=lambda m:(side(m)!=old_side,min(_parameter(a,b,q) for q in segment(desired,m)),m['member_id']))
        def endpoint(q,old_ref):
            choices=[]
            for m in values:
                if side(m)!=old_side:continue
                x,y=segment(desired,m)
                if not on(x,y,q):continue
                t=_parameter(x,y,q)
                if 0<=t<=1:choices.append((m,t))
            if not choices:raise ValueError('공유 담장 끝점의 정확한 경계 대응이 없습니다: '+fid)
            prior=next(((m,t) for m,t in choices if m['member_id']==old_ref['member_id'] and segment(desired,m)==segment(before,next(v for v in old_members if v['member_id']==old_ref['member_id']))),None)
            if prior:return deepcopy(old_ref)
            if set(old_ref)-{'member_id','fraction'}:raise ValueError('공유 담장 끝점의 미지 부착물을 새 경계로 추측 대응하지 않습니다: '+fid)
            m,t=choices[0];return {'member_id':m['member_id'],'fraction':t}
        spine=f['shared']['spine'];f['shared'].update(members=values,spine={**deepcopy(spine),'start':endpoint(a,spine['start']),'end':endpoint(b,spine['end'])})
        carrier=values[0];f['parcel_id']=carrier['parcel_id'];f['boundary_snapshot']=deepcopy(carrier['boundary_snapshot']);next(iter(f['edges'].values()))['points']=list(carrier['points'])
        validate(desired,f);after_a,after_b,_=basis(desired,f)
        if max(math.dist(a,after_a),math.dist(b,after_b))>1e-7:raise ValueError('공유 담장의 물리 끝점을 보존할 수 없습니다: '+fid)
        f['support_token']=support_token(desired,f);results[fid]=f
        correspondence.append({'fence_id':fid,'before_members':deepcopy(original['shared']['members']),'after_members':deepcopy(values),'member_id_correspondence':aliases,'before_spine':deepcopy(spine),'after_spine':deepcopy(f['shared']['spine']),'before_physical_segment':[a,b],'after_physical_segment':[after_a,after_b]})
        from building_creator.generators.fences import geometry
        old_parts=layout(before,original);new_parts={v['part_id']:v for v in layout(desired,f)}
        if set(new_parts)!={v['part_id'] for v in old_parts}:raise ValueError('공유 담장 부품 ID를 보존할 수 없습니다: '+fid)
        for part in old_parts:
            same=canonical_json(geometry(part,original['samples'][part['part_id']]))==canonical_json(geometry(new_parts[part['part_id']],f['samples'][part['part_id']]))
            part_rows.append({'fence_id':fid,'part_id':part['part_id'],'semantic':semantic(original,part),'retained_exact_geometry':same,'shared_member_correspondence':True})
    desired.setdefault('fences',{}).update(results)
    from building_creator.core.environment import latest_version
    desired['version']=latest_version(desired['version'],ENVIRONMENT_VERSION)
    from building_creator.core.fence_topology import _record,FIELDS
    ledger=_record(desired);ledger['version']='1.1.0'
    for fid,f in affected.items():ledger['namespaces'].setdefault(fid,{k:f[k] for k in FIELDS})
    ledger['history'].append({'shared_source_records_json':canonical_json(affected),'source_parcels':list(source_parcels),'result_parcels':list(result_ids),'explicit_joint_parcel_ids':sorted(explicit),'shared_correspondence':deepcopy(correspondence)})
    semantics=[v['semantic'] for v in part_rows]
    return {'before_fence_ids':list(affected),'after_fence_ids':list(results),'affected_parcel_ids':sorted(required|set(result_ids)),'parts':part_rows,'retained_components':semantics,'removed_components':[],'new_components':[],'source_records_archived':True,'shared_correspondence':correspondence,'explicit_joint_parcel_ids':sorted(explicit)}
