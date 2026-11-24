"""Prepare explicit joint edits to already connected parcel-cut fence edges."""
from copy import deepcopy

from building_creator.core.environment import EnvironmentDocument
from building_creator.core.fences import FLAGS, access, layout, ordered_edges, support_token, sample_points
from building_creator.core.fence_seams import joins
from building_creator.core.parcels import root


def targets(d, parcel_id, edge_index):
    """Resolve the full connected edge set using only stored reciprocal joins."""
    parcel=d.get('parcels',{}).get(parcel_id)
    if not parcel:raise ValueError('기존 필지를 선택하세요: '+parcel_id)
    fences=[v for v in d.get('fences',{}).values() if v['parcel_id']==parcel_id and not v.get('shared')]
    if len(fences)!=1:raise ValueError('편집할 독립 담장을 하나 선택하세요: '+parcel_id)
    first=fences[0]; edges=ordered_edges(parcel,first)
    if not 0<=edge_index<len(edges):raise ValueError('기존 경계 구간을 선택하세요: '+parcel_id)
    pending=[(first['fence_id'],edges[edge_index][0])]; selected=set()
    known_join={'other_fence_id','other_point_id','edge_id','other_edge_id','source_fence_id','source_edge_id'}
    while pending:
        fid,eid=pending.pop()
        if (fid,eid) in selected:continue
        fence=d['fences'].get(fid)
        if not fence or eid not in fence['edges']:raise ValueError('접합 담장 참조가 끊어졌습니다: '+fid+' / '+eid)
        selected.add((fid,eid))
        for j in joins(fence).values():
            if j.get('edge_id')!=eid:continue
            if set(j)!=known_join:raise ValueError('접합의 잠금·부착물·미지 데이터를 보존합니다: '+fid+' / '+eid)
            pending.append((j['other_fence_id'],j['other_edge_id']))
    if len(selected)<2:raise ValueError('선택한 구간에 공동 편집할 절단 접합이 없습니다: '+parcel_id)
    return selected


def propose(environment, city, parcel_id, edge_index, confirmed_parcels, *,
            kit, material, height, inset, mode, sample):
    """Change only the selected edge and edges connected to it by cut joins."""
    if environment.read_only or city is None or city.read_only:
        raise ValueError('편집 가능한 환경·도시가 필요합니다.')
    d=environment.to_dict(); selected=targets(d,parcel_id,edge_index)
    fids={fid for fid,_ in selected}; pids={d['fences'][fid]['parcel_id'] for fid in fids}
    if len(confirmed_parcels)!=len(set(confirmed_parcels)) or set(confirmed_parcels)!=pids:
        raise ValueError('모든 접합 필지를 명시적으로 확인하세요: '+', '.join(sorted(pids)))
    refs=[]
    for pid in sorted(pids):
        p=d['parcels'][pid]; sites=[sid for sid,s in d['sites'].items() if s.get('parcel_id')==pid]
        placements=[key for key,v in city.data['placements'].items() if v.get('site_id') in sites]
        deps=[p,d['regions'][p['region_id']],d['grounds'][p['ground_id']],d['grounds'][root(d,p['ground_id'])],d.get('villages',{}).get(p['owner_id'],{})]
        deps.extend(d['sites'][sid] for sid in sites);deps.extend(city.data['placements'][key] for key in placements)
        deps.extend(d['fences'][fid] for fid in fids if d['fences'][fid]['parcel_id']==pid)
        deps.extend(d['fences'][fid]['edges'][eid] for fid,eid in selected if d['fences'][fid]['parcel_id']==pid)
        deps.extend(d['fences'][fid].get('gate',{}) for fid in fids if d['fences'][fid]['parcel_id']==pid)
        if any(v.get(k) for v in deps for k in FLAGS):raise ValueError('잠금·분리·사용자 수정된 접합 대상입니다: '+pid)
        refs.append({'parcel_id':pid,'site_ids':sites,'placement_ids':placements})
    if sample is None:raise ValueError('실제 지면 접지 확인이 필요합니다.')
    for fid in fids:
        fence=d['fences'][fid]
        if fence.get('attachments'):raise ValueError('사용자 담장 부착물은 공동 편집에서 보존합니다: '+fid)
    before=[deepcopy(d['fences'][fid]) for fid in sorted(fids)]
    for fid,eid in selected:
        edge=d['fences'][fid]['edges'][eid]
        if edge.get('omitted'):raise ValueError('생략된 접합 구간은 공동 편집할 수 없습니다: '+fid+' / '+eid)
        edge.update(kit=kit,material=material,height=height,inset=inset,mode=mode)
    for fid in sorted(fids):
        f=d['fences'][fid]; parts=layout(d,f); access(d,f,parts,measure=False)
        f['samples']={v['part_id']:[sample(q) for q in sample_points(v)] for v in parts}
        f['support_token']=support_token(d,f)
        # Validate the complete copied-asset ledger against the proposed real
        # parts, including history IDs, geometry, anchors, ports and samples.
        from building_creator.core.fence_assets import checked
        checked(f,parts,allow_seam=True)
    d['revision']+=1; desired=EnvironmentDocument(d)
    after=[deepcopy(desired.data['fences'][fid]) for fid in sorted(fids)]
    return {'environment':desired,'city':city,'blocked':False,'report':{'action':'SEAM_EDIT',
        'parcel_id':parcel_id,'fence_id':first_id if (first_id:=next(fid for fid in sorted(fids) if d['fences'][fid]['parcel_id']==parcel_id)) else '',
        'fence_ids':sorted(fids),'edge_ids':[eid for _,eid in sorted(selected)],'edge_pairs':[list(v) for v in sorted(selected)],
        'references':refs,'before':before[0],'after':after[0],'before_fences':before,'after_fences':after,
        'parts':[part for f in after for part in layout(desired.data,f)],'reasons':[]}}
