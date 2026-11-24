"""Map existing paving attachments through parcel split/merge.

The parcel owns each patch, including a versioned multiple-patch container.
Whole patches retain their exact bytes. Crossed patches use only their saved
surface triangles, with explicit boundary/point identity correspondence.
"""
from copy import deepcopy
from building_creator.core.parcels import contains_polygon
from building_creator.core.yards import known,token,patches,collection,assign,ENVIRONMENT_VERSION,COLLECTION_FIELDS,FIELDS,capture
from building_creator.core.fences import FLAGS
from building_creator.core.values import new_id,digest


def cut_patch(yard,desired,result_ids):
    """Map an actual saved patch, retaining every captured height breakpoint."""
    import math
    from building_creator.core.regions import EPS
    from building_creator.core.polygon_intersection import intersection,contains
    from building_creator.core.parcel_topology import coverage
    if set(yard)-FIELDS or yard.get('extensions'):
        raise ValueError('절단할 마당의 미지 데이터·부착물은 여러 영역으로 추측해 복제하지 않습니다: '+yard['yard_id'])
    pieces=[(pid,ring) for pid in result_ids for ring in intersection(yard['polygon'],desired['parcels'][pid]['polygon'])]
    coverage([yard['polygon']],[ring for _,ring in pieces])
    if len(pieces)<2:raise ValueError('마당 절단 결과를 유효한 복수 영역으로 대응할 수 없습니다: '+yard['yard_id'])
    primary=next((i for i,(_,ring) in enumerate(pieces) if contains(ring,yard['polygon'][0])),0)
    order=[primary]+[i for i in range(len(pieces)) if i!=primary];retained=set();result=[]
    for i in order:
        pid,ring=pieces[i];value=deepcopy(yard);value['yard_id']=yard['yard_id'] if i==primary else new_id('yard')
        point_ids=[];mapping=[]
        for point in ring:
            old=next((key for key,p in zip(yard['point_ids'],yard['polygon']) if math.dist(p,point)<=EPS),None)
            key=old if old is not None and old not in retained else new_id('ypt')
            if key==old:retained.add(old)
            point_ids.append(key);mapping.append({'point_id':key,'source_point_id':old})
        value.update(polygon=deepcopy(ring),point_ids=point_ids,surface=capture(ring,yard['surface']))
        value['surface_hash']=digest(value['surface'])
        result.append((pid,value,mapping))
    return result,sorted(set(yard['point_ids'])-retained)


def map_yards(before, desired, source_parcels, result_ids):
    sources = [(pid, p['yard']) for pid, p in source_parcels.items() if p.get('yard')]
    if not sources:
        return None
    for pid, value in sources:
        if not known(value):
            raise ValueError('미지 마당 데이터를 자동 대응하지 않습니다: '+pid)
        for key,item in [(pid,source_parcels[pid]),(pid+' / 마당 묶음',value)]+[(v['yard_id'],v) for v in patches(value)]:
            if any(item.get(flag) for flag in FLAGS):
                raise ValueError('잠금·분리·사용자 수정 마당/필지를 먼저 보존하세요: '+key)
    # A false/opaque legacy field cannot silently lose its place to a known yard.
    for pid, p in source_parcels.items():
        if 'yard' in p and not known(p['yard']):
            raise ValueError('알 수 없는 기존 마당 필드를 덮어쓰지 않습니다: '+pid)
    assigned = {}
    changes = []
    templates=[value for _,value in sources if collection(value)]
    if len(templates)>1 and any(set(v)-COLLECTION_FIELDS or v.get('extensions') for v in templates):
        raise ValueError('서로 다른 마당 묶음의 미지 데이터·부착물을 합치지 않습니다: '+', '.join(pid for pid,_ in sources))
    for old, yard in [(pid,y) for pid,value in sources for y in patches(value)]:
        fits = [pid for pid in result_ids if contains_polygon(desired['parcels'][pid]['polygon'], yard['polygon'])]
        source=source_parcels[old]
        for target in result_ids:
            dest=desired['parcels'][target]
            if any(source.get(k)!=dest.get(k) for k in ('owner_id','frame_id','ground_id','region_id')):raise ValueError('마당 대응의 소유자·프레임·지면·구역 불일치: '+old+' / '+target)
        clipped=len(fits)!=1
        if clipped:values,retired=cut_patch(yard,desired,result_ids)
        else:values=[(fits[0],deepcopy(yard),[{'point_id':k,'source_point_id':k} for k in yard['point_ids']])];retired=[]
        for target,value,mapping in values:
            assigned.setdefault(target,[]).append(value)
            changes.append({'yard_id':value['yard_id'],'source_yard_id':yard['yard_id'],'before_parcel_id':old,'after_parcel_id':target,
                            'point_ids':list(value['point_ids']),'source_point_correspondence':mapping,'retired_point_ids':retired,
                            'semantic':'yard:'+value['yard_id'],'source_semantic':'yard:'+yard['yard_id'],
                            'before_polygon':deepcopy(yard['polygon']),'after_polygon':deepcopy(value['polygon']),'frame_id':desired['parcels'][target]['frame_id'],
                            'support_token_before':yard['support_token'],'geometry_material_unknown_values_preserved':not clipped,
                            'clipped_captured_surface':clipped,'material_preserved':True,'no_support_resampling':True})
    if len(assigned)>1 and any(set(v)-COLLECTION_FIELDS or v.get('extensions') for v in templates):
        raise ValueError('마당 묶음의 미지 부착물을 여러 결과 필지에 복제하지 않습니다: '+', '.join(assigned))
    for pid in result_ids:
        desired['parcels'][pid].pop('yard', None)
    for pid, values in assigned.items():
        for yard in values:yard['support_token'] = token(desired,pid)
        assign(desired['parcels'][pid],values,template=templates[0] if templates else None)
        if collection(desired['parcels'][pid]['yard']):
            from building_creator.core.environment import latest_version
            desired['version']=latest_version(desired['version'],ENVIRONMENT_VERSION)
    for change in changes:
        change['support_token_after'] = token(desired,change['after_parcel_id'])
    return changes
