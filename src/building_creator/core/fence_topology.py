"""Explicit parcel topology attachment mapping; plain values, no scene authority."""
from copy import deepcopy
import math
from building_creator.core.values import canonical_json,digest,new_id,validate_id

KEY='org.buildingcreator.fence_topology'
VERSION='1.0.0'
ENVIRONMENT_VERSION='1.24.0'
FIELDS=('region_id','ground_id','owner_id','frame_id')
FLAGS=('locked','detached','user_modified','overrides')


def namespace(fence,part):return part.get('identity_fence_id',fence['fence_id'])


def semantic(fence,part):return 'fence:'+namespace(fence,part)+':'+part['part_id']


def identities(fence,parts):return {semantic(fence,p) for p in parts}


def apply_routes(fence,parts):
    routes=fence.get('extensions',{}).get(KEY,{}).get('routes',{})
    for part in parts:
        route=routes.get(part['part_id'])
        if route:
            part['part_id']=route['part_id'];part['identity_fence_id']=route['fence_id']
    return parts


def known(value):return isinstance(value,dict) and value.get('version') in (VERSION,'1.1.0')


def validate(document):
    d=document.data;ledger=d.get('extensions',{}).get(KEY);fences=d.get('fences',{})
    routed=any(KEY in f.get('extensions',{}) or any('identity_fence_id' in e for e in f.get('edges',{}).values()) for f in fences.values())
    if ledger is None and not routed:return
    if d['version'] not in (ENVIRONMENT_VERSION,'1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not document._local:raise ValueError('담장 부착물 대응에는 Environment1.24가 필요합니다.')
    if not known(ledger):raise ValueError('미지원 담장 부착물 대응 기록은 읽기 전용입니다.')
    namespaces=ledger['namespaces'];seen=set()
    from building_creator.core.fence_seams import joins
    if any(joins(f) for f in fences.values()) and ((d['version'] not in ('1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not document._local) or ledger['version']!='1.1.0' or any(joins(f) and f['extensions'][KEY]['version']!='1.1.0' for f in fences.values())):raise ValueError('절단 담장 접합에는 명시적인 Environment1.26과 대응1.1이 필요합니다.')
    from building_creator.core.fence_seams import validate as validate_seams
    validate_seams(d)
    from building_creator.core.fences import layout
    for fid,fence in fences.items():
        route=fence.get('extensions',{}).get(KEY)
        if route is not None and not known(route):raise ValueError('미지원 담장 부품 대응입니다: '+fid)
        for edge in fence['edges'].values():
            if 'identity_fence_id' in edge:validate_id(edge['identity_fence_id'],'fenc')
        for part in layout(d,fence):
            source=namespace(fence,part);validate_id(part['part_id'],'fpart');validate_id(source,'fenc')
            if source!=fid:
                origin=namespaces.get(source)
                if origin is None or any(origin[k]!=fence[k] for k in FIELDS):raise ValueError('담장 부품의 원래 소유권·좌표계 대응이 없습니다: '+fid+' / '+part['part_id'])
            key=semantic(fence,part)
            if key in seen:raise ValueError('담장 실제 부품 ID를 중복 대응할 수 없습니다: '+key)
            seen.add(key)


def _record(d):
    extensions=d.setdefault('extensions',{})
    if KEY in extensions and not known(extensions[KEY]):raise ValueError('미지원 담장 재편집 기록을 덮어쓰지 않습니다.')
    return extensions.setdefault(KEY,{'version':VERSION,'namespaces':{},'history':[]})


def _edge_sources(before,sources):
    from building_creator.core.fences import ordered_edges
    result=[]
    for fid,f in sources.items():
        p=before['parcels'][f['parcel_id']]
        for index,(eid,e) in enumerate(ordered_edges(p,f)):
            result.append((fid,eid,e,p['polygon'][index],p['polygon'][(index+1)%len(p['polygon'])]))
    return result


def _within(a,b,p):
    from building_creator.core.regions import on
    return on(a,b,p)


def map_fences(before,desired,source_parcels,result_ids,*,sample=None,_mapped_shared_ids=()):
    """Map independent boundaries, preserving unchanged physical part identities.

    Shared neighbors and multiple gates need an explicit joint mapping and stay
    blocked with IDs. No attached object is moved merely to make topology fit.
    """
    from building_creator.core.fences import layout,ordered_edges,offset_ring,support_token,access,sample_points
    affected={fid:deepcopy(f) for fid,f in before.get('fences',{}).items() if fid not in _mapped_shared_ids and (f['parcel_id'] in source_parcels or any(m['parcel_id'] in source_parcels for m in f.get('shared',{}).get('members',[])))}
    if not affected:return None
    for fid,f in affected.items():
        from building_creator.core.fence_seams import joins
        if any(v['other_fence_id'] not in affected for v in joins(f).values()):raise ValueError('절단 접합 담장의 양쪽 경계 재대응이 필요합니다: '+fid+' / '+' / '.join(sorted(v['other_fence_id'] for v in joins(f).values())))
        if any(set(v)-{'other_fence_id','other_point_id','edge_id','other_edge_id','source_fence_id','source_edge_id'} for v in joins(f).values()):raise ValueError('절단 접합의 미지 데이터·잠금·부착물을 먼저 보존하세요: '+fid)
        if f.get('shared'):raise ValueError('공유 담장의 양쪽 필지·경계 대응이 필요합니다. 한쪽 재편집으로 변경하지 않습니다: '+fid+' / '+' / '.join(m['parcel_id'] for m in f['shared']['members']))
        if any(v.get(k) for v in [f,*f['edges'].values(),f.get('gate',{})] for k in FLAGS):raise ValueError('잠금·분리·직접 수정된 담장·경계·대문의 재편집입니다: '+fid)
        if f.get('attachments'):raise ValueError('담장의 사용자 부착물을 추측하여 재연결하지 않습니다: '+fid+' / '+str(f['attachments']))
    if any(any(f[k]!=next(iter(affected.values()))[k] for k in FIELDS) for f in affected.values()):raise ValueError('담장 소유자·좌표계·구역·지면이 다릅니다: '+' / '.join(affected))
    from building_creator.application.commands.parcels import _metadata
    structural={'fence_id','parcel_id',*FIELDS,'boundary_snapshot','edges','gate','samples','support_token','extensions'}
    extras={};extensions={}
    for f in affected.values():
        extras=_metadata(extras,{k:v for k,v in f.items() if k not in structural},'fence')
        extensions=_metadata(extensions,{k:v for k,v in f.get('extensions',{}).items() if k!=KEY},'fence.extensions')
    ledger=_record(desired);oldparts=[]
    for fid,f in affected.items():
        ledger['namespaces'].setdefault(fid,{k:f[k] for k in FIELDS})
        for part in layout(before,f):oldparts.append((fid,f,part,f['samples'][part['part_id']]))
    originals=_edge_sources(before,affected);used_edges=set();results={};origins={};gate_sources=[]
    for fid,f in affected.items():
        if f.get('gate'):
            gate=f['gate'];p=before['parcels'][f['parcel_id']];ring,_=offset_ring(p,f);index=next(i for i,(eid,_) in enumerate(ordered_edges(p,f)) if eid==gate['edge_id'])
            a,b=ring[index],ring[(index+1)%len(ring)]
            gate_sources.append((fid,deepcopy(gate),[a[i]+gate['position']*(b[i]-a[i]) for i in (0,1)],deepcopy([a,b])))
    for pid in result_ids:
        parcel=desired['parcels'][pid];selected=[(fid,f) for fid,f in affected.items() if f['parcel_id']==pid]
        origin,base=selected[0] if selected else next(iter(affected.items()))
        fid=origin if origin not in results else new_id('fenc');f=deepcopy(base)
        f.update(fence_id=fid,parcel_id=pid,boundary_snapshot={k:deepcopy(parcel[k]) for k in ('polygon','point_ids')},edges={});f.pop('gate',None)
        f.update(deepcopy(extras));f['extensions']=deepcopy(extensions);origins[fid]=origin
        for index,(a,b) in enumerate(zip(parcel['polygon'],parcel['polygon'][1:]+parcel['polygon'][:1])):
            candidates=[s for s in originals if _within(s[3],s[4],a) and _within(s[3],s[4],b)]
            if candidates:
                source,eid,edge,_,_=candidates[0]
                if len(candidates)>1 and any(canonical_json({k:v for k,v in s[2].items() if k not in ('points','identity_fence_id')})!=canonical_json({k:v for k,v in edge.items() if k not in ('points','identity_fence_id')}) for s in candidates[1:]):raise ValueError('같은 결과 경계의 담장 설정·미지 데이터가 충돌합니다: '+pid+' / '+' / '.join(s[1] for s in candidates))
                e=deepcopy(edge);e['identity_fence_id']=edge.get('identity_fence_id',source)
            else:
                source=origin;eid=None;e={'kit':'CONCRETE','material':'LIGHT','height':1.2,'inset':.3,'mode':'FOLLOW','omitted':True,'identity_fence_id':origin}
            if eid is None or eid in used_edges:eid=new_id('fed')
            used_edges.add(eid);e['points']=[parcel['point_ids'][index],parcel['point_ids'][(index+1)%len(parcel['polygon'])]];f['edges'][eid]=e
        results[fid]=f
    for source,gate,center,original_edge in gate_sources:
        site=desired['sites'].get(gate['site_id']);candidates=[f for f in results.values() if site and f['parcel_id']==site.get('parcel_id')]
        if len(candidates)!=1:raise ValueError('대문·진입로의 유일한 결과 필지를 보존할 수 없습니다: '+gate['gate_id']+' / '+gate['site_id'])
        f=candidates[0]
        if f.get('gate'):raise ValueError('두 대문을 한 담장에 안전하게 대응할 수 없습니다. 대문을 먼저 명시적으로 처리하세요: '+f['gate']['gate_id']+' / '+gate['gate_id'])
        p=desired['parcels'][f['parcel_id']];ring,_=offset_ring(p,f);choices=[]
        for i,(eid,e) in enumerate(ordered_edges(p,f)):
            if e['omitted']:continue
            a,b=ring[i],ring[(i+1)%len(ring)];length=math.dist(a,b);u=[(b[k]-a[k])/length for k in (0,1)];t=sum((center[k]-a[k])*u[k] for k in (0,1))
            projected=[a[k]+u[k]*t for k in (0,1)]
            if math.dist(center,projected)<=1e-7 and gate['width']/2+.6<=t<=length-gate['width']/2-.6:
                # An unchanged edge has the same parameter space. Keep the
                # authoritative scalar exactly rather than round-tripping its
                # center through floating point projection and division.
                position=gate['position'] if [a,b]==original_edge else t/length
                choices.append((eid,position))
        if len(choices)!=1:raise ValueError('분할·병합 경계가 대문·기둥·통과 여유를 가릅니다: '+gate['gate_id'])
        gate.update(edge_id=choices[0][0],position=choices[0][1]);f['gate']=gate
    from building_creator.core.fence_seams import create as create_seams
    seams=create_seams(before,desired,results,originals)
    if seams:ledger['version']='1.1.0'
    from building_creator.generators.fences import geometry
    def shape(part,samples):
        g=geometry(part,samples);g.pop('fence_part',None);return canonical_json(g)
    by_shape={};by_description={}
    def description(part):return canonical_json({k:v for k,v in part.items() if k not in ('part_id','edge_id','identity_fence_id')})
    for fid,f,part,values in oldparts:
        by_shape.setdefault(shape(part,values),[]).append((f,part,values));by_description.setdefault(description(part),[]).append(values)
    # This is still an unvalidated value proposal. Publish both result records
    # in this value graph so final layout can derive a shared post support
    # envelope from their measured samples, without a parallel height authority.
    desired['fences']={fid:f for fid,f in desired.get('fences',{}).items() if fid not in affected};desired['fences'].update(results)
    used_parts=set();routes_report=[]
    for fid,f in results.items():
        parts=layout(desired,f);access(desired,f,parts);routes={};samples={}
        for part in parts:
            previous=by_description.get(description(part));values=deepcopy(previous[0]) if previous else None
            if values is None:
                if sample is None:raise ValueError('새 담장 부품의 실제 접지 측정이 필요합니다: '+fid+' / '+part['part_id'])
                probes=sample_points(part)
                values=sample.many(f,probes) if hasattr(sample,'many') else [sample(f,q) for q in probes]
            options=[v for v in by_shape.get(shape(part,values),[]) if v[1]['part_id'] not in used_parts]
            if len(options)>1:raise ValueError('동일 위치 담장 부품의 ID 대응이 모호합니다: '+fid+' / '+part['part_id'])
            provisional=part['part_id']
            if options:
                old_f,old_part,_=options[0];part['part_id']=old_part['part_id'];part['identity_fence_id']=namespace(old_f,old_part)
                routes[provisional]={'part_id':part['part_id'],'fence_id':part['identity_fence_id']}
            if part['part_id'] in used_parts:raise ValueError('결과 담장 부품 ID가 중복됩니다: '+part['part_id'])
            used_parts.add(part['part_id']);samples[part['part_id']]=values
            routes_report.append({'fence_id':fid,'parcel_id':f['parcel_id'],'part_id':part['part_id'],'semantic':semantic(f,part),'retained_exact_geometry':bool(options),'edge_id':part['edge_id']})
        extension=f.setdefault('extensions',{}).setdefault(KEY,{'version':VERSION});extension['routes']=routes
        f['samples']=samples;f['support_token']=support_token(desired,f)
    from building_creator.core.environment import latest_version
    desired['version']=latest_version(desired['version'],ENVIRONMENT_VERSION)
    if seams:desired['version']=latest_version(desired['version'],'1.26.0')
    history={'source_records_json':canonical_json(affected),'source_parcels':list(source_parcels),'result_parcels':list(result_ids),'fence_ids':list(results),'parts':deepcopy(routes_report)}
    ledger['history'].append(history)
    old_semantics={semantic(f,p) for _,f,p,_ in oldparts};new_semantics={r['semantic'] for r in routes_report}
    return {'before_fence_ids':list(affected),'after_fence_ids':list(results),'affected_parcel_ids':list(dict.fromkeys([*source_parcels,*result_ids])),'parts':routes_report,'retained_components':sorted(old_semantics&new_semantics),'removed_components':sorted(old_semantics-new_semantics),'new_components':sorted(new_semantics-old_semantics),'source_records_archived':True,'boundary_joins':seams}
