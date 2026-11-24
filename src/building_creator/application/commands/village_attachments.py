"""Typed bundle reference mapping. Asset IDs and opaque user data are not IDs.

This extends Environment's existing attachment authority; it does not own a
second fence, parcel or utility model. Only explicitly included internal scene
connections can be copied into a new scene-owned connection on import.
"""
from copy import deepcopy
from building_creator.core.values import new_id,stable_id

VERSION='1.1.0'

def capture_connections(document,owner,include,*,include_cross=False):
    d=document.data;out={}
    for sid,span in d.get('utility_spans',{}).items():
        ends=[d['facilities'].get(span[k],{}).get('owner_id') for k in ('source_facility_id','target_facility_id')]
        if owner not in ends:continue
        if not include:raise ValueError('장면 소유 전선은 저장 옵션에서 명시적으로 포함하세요: '+sid)
        if ends!=[owner,owner]:
            if include_cross:continue
            raise ValueError('선택하지 않은 마을의 전신주로 연결된 전선은 단독 묶음으로 저장하지 않습니다: '+sid)
        if span.get('attachments'):raise ValueError('전선 부착물의 명시적 자원 매핑이 필요합니다: '+sid)
        out[sid]=deepcopy(span)
    return out

def capture_fences(document,owner,parcels):
    out={}
    for fid,f in document.data.get('fences',{}).items():
        members=[m['parcel_id'] for m in f.get('shared',{}).get('members',[])] or [f['parcel_id']]
        touches=any(p in parcels for p in members)
        if f.get('owner_id')!=owner and not touches:continue
        if f.get('owner_id')!=owner or any(p not in parcels for p in members):raise ValueError('공유 담장의 양쪽 필지를 함께 명시적으로 저장해야 합니다: '+fid+' / '+', '.join(members))
        if f.get('attachments'):raise ValueError('담장 부착물의 명시적 자원 매핑이 필요합니다: '+fid)
        out[fid]=deepcopy(f)
    return out

def allocate(d,mapping):
    for fid,f in d.get('fences',{}).items():
        mapping[fid]=new_id('fenc')
        for eid in f['edges']:mapping[eid]=new_id('fed')
        for member in f.get('shared',{}).get('members',[]):
            if 'member_id' in member:mapping[member['member_id']]=stable_id('fmem',mapping[fid],member['member_id'])
        if f.get('gate'):mapping[f['gate']['gate_id']]=new_id('gate')
    from building_creator.core.fence_topology import KEY
    for fid in d.get('extensions',{}).get(KEY,{}).get('namespaces',{}):mapping.setdefault(fid,new_id('fenc'))
    from building_creator.core.fence_seams import joins
    for f in d.get('fences',{}).values():
        for join in joins(f).values():mapping.setdefault(join['source_edge_id'],new_id('fed'))
    for sid,s in d.get('utility_spans',{}).items():
        mapping[sid]=new_id('span')
        for channel,v in s['channels'].items():mapping[v['wire_id']]=stable_id('wire',mapping[sid],channel)

def remap_fences(values,mapping):
    result={}
    def ref(row,keys):
        for k in keys:
            if k in row:row[k]=mapping.get(row[k],row[k])
    def snapshot(s):s['point_ids']=[mapping[p] for p in s['point_ids']]
    for key,original in values.items():
        f=deepcopy(original);ref(f,('fence_id','parcel_id','region_id','ground_id','owner_id','frame_id'));snapshot(f['boundary_snapshot'])
        f['edges']={mapping[k]:deepcopy(v) for k,v in f['edges'].items()}
        for e in f['edges'].values():
            e['points']=[mapping[k] for k in e['points']]
            if 'identity_fence_id' in e:e['identity_fence_id']=mapping[e['identity_fence_id']]
        from building_creator.core.fence_topology import KEY
        if KEY in f.get('extensions',{}):
            f['extensions'][KEY]['routes']={}
            if 'joins' in f['extensions'][KEY]:
                paired={}
                for pid,value in f['extensions'][KEY]['joins'].items():
                    ref(value,('other_fence_id','other_point_id','edge_id','other_edge_id','source_fence_id','source_edge_id'));paired[mapping[pid]]=value
                f['extensions'][KEY]['joins']=paired
        if f.get('gate'):ref(f['gate'],('gate_id','edge_id','site_id'))
        for m in f.get('shared',{}).get('members',[]):
            ref(m,('parcel_id','member_id'));m['points']=[mapping[k] for k in m['points']];snapshot(m['boundary_snapshot']);m['boundary_id']=stable_id('pedge',m['parcel_id'],*m['points'])
        if f.get('shared',{}).get('version')=='1.1.0':
            for endpoint in ('start','end'):ref(f['shared']['spine'][endpoint],('member_id',))
        result[mapping[key]]=f
    return result

def remap_connections(values,mapping):
    result={}
    for key,original in values.items():
        v=deepcopy(original)
        for k in ('span_id','frame_id','source_facility_id','target_facility_id'):v[k]=mapping[v[k]]
        for channel in v['channels'].values():channel['wire_id']=mapping[channel['wire_id']]
        # Exact endpoints are refreshed after the new frame is placed. Unknown
        # fields stay here; no recursive replacement inside provider metadata.
        result[mapping[key]]=v
    return result

def finalize(source,target,mapping):
    from building_creator.core.fences import layout,support_token
    for key,old in source.get('fences',{}).items():
        f=target['fences'][mapping[key]];a,b=layout(source,old),layout(target,f)
        from building_creator.core.fence_topology import KEY
        if KEY in old.get('extensions',{}):
            raw=deepcopy(old);raw['extensions'][KEY]['routes']={};original=layout(source,raw);routes={}
            for x,y in zip(original,b):
                route=old['extensions'][KEY]['routes'].get(x['part_id'])
                if route:routes[y['part_id']]={**deepcopy(route),'part_id':y['part_id'],'fence_id':y.get('identity_fence_id',f['fence_id'])}
            f['extensions'][KEY]['routes']=routes;b=layout(target,f)
        if len(a)!=len(b) or any((x['role'],x['a'],x['b'])!=(y['role'],y['a'],y['b']) for x,y in zip(a,b)):raise ValueError('담장 묶음의 로컬 부품 대응이 달라졌습니다: '+key)
        from building_creator.core.fence_assets import KEY as PANEL_ASSETS,known as known_panel_assets
        if PANEL_ASSETS in old.get('extensions',{}):
            saved=old['extensions'][PANEL_ASSETS]
            if not known_panel_assets(saved):raise ValueError('미지원 담장 자산 기록을 추측해 가져오지 않습니다: '+key)
            part_map={x['part_id']:y['part_id'] for x,y in zip(a,b)}
            if len(part_map)!=len(a) or len(set(part_map.values()))!=len(b) or any(pid not in part_map for pid in set(saved['panels'])|set(saved.get('history',{}))):
                raise ValueError('담장 자산의 명시적 부품 대응이 누락되거나 중복됐습니다: '+key)
            f['extensions'][PANEL_ASSETS]={'version':saved['version'],'panels':{part_map[pid]:deepcopy(record) for pid,record in saved['panels'].items()}}
            if saved['version'] in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):f['extensions'][PANEL_ASSETS]['history']={part_map[pid]:deepcopy(records) for pid,records in saved['history'].items()}
            if saved['version'] in ('1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):f['extensions'][PANEL_ASSETS]['modes']={part_map[pid]:mode for pid,mode in saved['modes'].items()}
        f['samples']={y['part_id']:deepcopy(old['samples'][x['part_id']]) for x,y in zip(a,b)}
        f['support_token']=support_token(target,f)
    from building_creator.core.utility_connections import endpoint
    for key,old in source.get('utility_spans',{}).items():
        v=target['utility_spans'][mapping[key]]
        for value,fid in zip(v['endpoint_binding'],(v['source_facility_id'],v['target_facility_id'])):
            current=endpoint(target,fid)
            for k,new in current.items():
                if k=='ports':
                    by_channel={p['channel']:p for p in new}
                    for p in value[k]:p.update(deepcopy(by_channel[p['channel']]))
                elif isinstance(new,dict) and isinstance(value.get(k),dict):value[k].update(deepcopy(new))
                else:value[k]=deepcopy(new)


def archived_fences(document,owner):
    """Only remap known snapshots with still-identical dependencies."""
    from building_creator.core.fence_archive import KEY,known
    from building_creator.core.fence_assets import KEY as ASSETS,checked
    from building_creator.core.fences import FLAGS,layout,support_token
    archive=document['villages'][owner].get('extensions',{}).get(KEY)
    if archive is None:return {}
    if not known(archive):raise ValueError('미지원 담장 보존 기록은 가져오지 않습니다: '+owner)
    result=deepcopy(archive['fences'])
    for fid,f in result.items():
        p=document.get('parcels',{}).get(f.get('parcel_id'))
        fields={'fence_id','parcel_id','region_id','ground_id','owner_id','frame_id','boundary_snapshot','edges','gate','samples','support_token','extensions','shared',*FLAGS}
        edge_fields={'points','kit','material','height','inset','mode','omitted','joint_style'}
        gate_fields={'gate_id','edge_id','kind','width','position','site_id','opened','level'}
        shared=f.get('shared');spine=shared.get('spine',{}) if shared else {}
        unsupported_shared=bool(shared and (set(shared)-{'members','version','spine'} or
            any(set(member)-{'parcel_id','points','boundary_id','boundary_snapshot','member_id'} for member in shared.get('members',[])) or
            set(spine)-{'start','end','normal_sign'} or any(set(spine.get(k,{}))-{'member_id','fraction'} for k in ('start','end'))))
        if (unsupported_shared or set(f)-fields or set(f.get('extensions',{}))-{ASSETS} or
            any(set(edge)-edge_fields for edge in f['edges'].values()) or set(f.get('gate',{}))-gate_fields):
            raise ValueError('보존 담장의 공유 관계·미지 데이터 매핑은 지원하지 않습니다: '+fid)
        if not p or f['boundary_snapshot']!={'polygon':p['polygon'],'point_ids':p['point_ids']} or any(f[k]!=p[k] for k in ('owner_id','frame_id','ground_id','region_id')):
            raise ValueError('보존 담장의 원래 필지·경계가 달라 묶음에서 매핑할 수 없습니다: '+fid)
        if f['support_token']!=support_token(document,f):raise ValueError('보존 담장 접지 의존성이 변경됐습니다: '+fid)
        if f.get('gate') and f['gate']['site_id'] not in document.get('sites',{}):raise ValueError('보존 대문의 원래 진입 대지가 없습니다: '+fid)
        if shared:
            from building_creator.core.shared_fences import validate as validate_shared
            validate_shared(document,fid,f)
        checked(f,layout(document,f))
    return result


def remap_archived(source,target,owner,new_owner,mapping,values):
    """Map only documented instance IDs; preserve copied assets verbatim."""
    from building_creator.core.fence_archive import KEY
    if not values:return
    try:
        mapped=remap_fences(values,mapping)
        source_copy={**source,'fences':values,'utility_spans':{}}
        target_copy={**target,'fences':{**target.get('fences',{}),**mapped},'utility_spans':{}}
        finalize(source_copy,target_copy,mapping)
        from building_creator.core.shared_fences import validate as validate_shared
        for fid,fence in mapped.items():
            if fence.get('shared'):validate_shared(target_copy,fid,fence)
        target['villages'][new_owner]['extensions'][KEY]={'version':'1.0.0','fences':mapped}
    except (KeyError,TypeError) as exc:
        raise ValueError('보존 담장의 명시적 ID·부품 매핑이 누락됐습니다: '+str(exc)) from exc
