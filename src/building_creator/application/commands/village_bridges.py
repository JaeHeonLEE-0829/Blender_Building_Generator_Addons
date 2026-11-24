"""Explicit bridge closure in the existing village coordinate/identity lifecycle.

No soil sampling or new foundation decisions occur here. Local bottom levels,
authored shape and unknown metadata travel with the selected village.
"""
from copy import deepcopy

from building_creator.core.bridges import FIELDS,FLAGS,shape,validate_record,road_bindings
from building_creator.core.frames import point


def selected(data,vid=None,*,changing=False):
    result={k:b for k,b in data.get('bridges',{}).items() if vid is None or b.get('owner_id')==vid}
    for bid,b in result.items():
        validate_record(b)
        related=[(bid,b),*b.get('foundations',{}).items(),*[(str(r.get('road_id')),r) for r in b.get('road_binding',[])]]
        for ref in b.get('road_endpoints',[]):
            rid=ref['road_id'];road=data.get('roads',{}).get(rid)
            if road is None or any(road.get(k)!=b.get(k) for k in FIELDS):raise ValueError('마을 교량의 도로 참조를 함께 보존할 수 없습니다: '+bid+' / '+rid)
            related.append((rid,road))
        for wid in b.get('water_ids',[]):
            water=data.get('water_nodes',{}).get(wid) or data.get('water_edges',{}).get(wid)
            if water is None or any(water.get(k)!=b.get(k) for k in FIELDS):raise ValueError('마을 교량의 수계 참조를 함께 보존할 수 없습니다: '+bid+' / '+wid)
            related.append((wid,water))
        if changing:
            for identity,record in related:
                if any(record.get(k) for k in FLAGS) or record.get('attachments'):raise ValueError('마을과 함께 바꿀 교량·기초·진입·수계의 보호 대상을 먼저 확인하세요: '+bid+' / '+identity)
    return result


def refresh(data,vid=None,*,rebased=False):
    """Refresh only known captured road fields after explicit frame/ID changes."""
    from building_creator.application.commands.bridges import _capture_bindings
    for b in selected(data,vid).values():
        previous=b.get('road_binding',[])
        if rebased:
            # A new explicitly placed independent copy inherits protection.
            # The source remains untouched; changing existing protected records
            # is still refused by selected(..., changing=True).
            portable=[{k:deepcopy(v) for k,v in r.items() if k not in FLAGS} for r in previous]
            copied=_capture_bindings(portable,road_bindings(data,b))
            for old,new in zip(previous,copied):new.update({k:deepcopy(old[k]) for k in FLAGS if k in old})
            b['road_binding']=copied
        else:b['road_binding']=_capture_bindings(previous,road_bindings(data,b))


def group(data,frame,owner):
    """Called after the selected roads, water and soil have been reframed."""
    for b in data.get('bridges',{}).values():
        b.update(owner_id=owner,frame_id=next(k for k,v in data['frames'].items() if v is frame))
        b['points']=[point(frame,p,inverse=True) for p in b['points']]
        b['deck_height']-=frame['origin'][2]
        geometry=shape(b)
        for p in geometry['supports']:
            f=b['foundations'][p['part_id']];f['position']=p['position'][:2];f['bottom']-=frame['origin'][2]
    refresh(data,owner)


def allocate(data,mapping):
    from building_creator.core.values import new_id
    for bid,b in data.get('bridges',{}).items():
        mapping[bid]=new_id('brdg')
        for pid in b['point_ids']:mapping[pid]=new_id('brpt')
        projected={**b,'bridge_id':mapping[bid]}
        for old,new in zip(shape(b)['part_ids'],shape(projected)['part_ids']):mapping[old]=new


def _opaque(value,mapping,subject):
    """Unknown fields survive unchanged; never guess how opaque refs are bound."""
    from building_creator.application.commands.road_connections import mentions
    if mentions(value,set(mapping)):raise ValueError('교량 미지 데이터의 기존 ID 참조는 명시적 매핑 없이 복제하지 않습니다: '+subject)
    return deepcopy(value)


def remap(records,mapping):
    """Map only declared instance references, keeping provider data opaque."""
    from building_creator.application.commands.bridges import PARAMETERS
    from building_creator.core.road_connections import binding
    result={}
    known={'bridge_version','bridge_id',*FIELDS,'kind','points','point_ids','road_endpoints','road_binding','water_ids','foundations',*PARAMETERS,*FLAGS}
    for bid,b in records.items():
        v=deepcopy(b)
        for key in set(v)-known:v[key]=_opaque(v[key],mapping,bid+' / '+key)
        for key in FLAGS:
            if key in v:_opaque(v[key],mapping,bid+' / '+key)
        for key in ('bridge_id',*FIELDS):v[key]=mapping.get(v[key],v[key])
        v['point_ids']=[mapping[k] for k in v['point_ids']];v['water_ids']=[mapping[k] for k in v['water_ids']]
        for ref in v['road_endpoints']:
            for key in set(ref)-{'road_id','point_id'}:_opaque(ref[key],mapping,bid+' / '+key)
            for key in ('road_id','point_id'):ref[key]=mapping[ref[key]]
        for ref in v['road_binding']:
            fields=set(binding(ref))
            for key in set(ref)-fields:_opaque(ref[key],mapping,bid+' / binding / '+key)
            lanes=ref.get('lanes') or {}
            for key in set(lanes)-{'version','count','forward','forward_side'}:_opaque(lanes[key],mapping,bid+' / lanes / '+key)
            for key in ('road_id','segment_id','point_id','adjacent_point_id',*FIELDS):
                if key in ref:ref[key]=mapping.get(ref[key],ref[key])
            frame=ref.get('frame',{})
            for key in set(frame)-{'origin','yaw','scale','owner_id'}:_opaque(frame[key],mapping,bid+' / frame / '+key)
            if 'owner_id' in frame:frame['owner_id']=mapping.get(frame['owner_id'],frame['owner_id'])
        foundations={}
        for pid,f in v['foundations'].items():
            for key in set(f)-{'position','bottom',*FLAGS}:_opaque(f[key],mapping,pid+' / '+key)
            for key in FLAGS:
                if key in f:_opaque(f[key],mapping,pid+' / '+key)
            foundations[mapping[pid]]=f
        v['foundations']=foundations;result[mapping[bid]]=v
    return result


def remove(environment,city,vid):
    from building_creator.application.commands.bridges import propose
    result=environment
    for bid,b in sorted(selected(environment.data,vid,changing=True).items()):
        q=propose(result,city,b['region_id'],'REMOVE',bridge_id=bid)
        if q['blocked']:raise ValueError(' / '.join(q['report']['reasons']))
        result=q['environment']
    return result
