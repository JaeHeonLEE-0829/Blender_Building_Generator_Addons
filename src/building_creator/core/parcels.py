"""Authored buildable areas. Sites remain the protected ground authority."""
from building_creator.core.regions import validate_polygon,polygon,area,overlap,triangles
from building_creator.core.values import validate_id
from building_creator.core.frames import point

VERSION='1.5.0'

def contains_polygon(container,inside):
    # Area coverage also checks edges crossing the notch of a concave region.
    return abs(area(inside))-overlap(container,inside)<=1e-7

def world_polygon(d,item):
    return [point(d['frames'][item['frame_id']],p) for p in item['polygon']]

def root(d,gid):
    seen=set()
    while d['grounds'][gid]['kind']=='LINK':
        if gid in seen:raise ValueError('순환 지면 참조입니다.')
        seen.add(gid);gid=d['grounds'][gid]['target_ground_id']
    return gid

def editable(d,item):
    region=d['regions'].get(item.get('region_id'),{})
    village=d.get('villages',{}).get(item.get('owner_id'),{})
    ground=d['grounds'].get(item.get('ground_id'),{})
    target=d['grounds'].get(root(d,item['ground_id']),{})
    if any(x.get('locked') or x.get('detached') for x in (item,region,village,ground,target)):
        raise ValueError('잠금·분리·보호된 필지·구역·지면·소유자입니다.')

def validate(document):
    d=document.data;parcels=d.get('parcels',{});seen=set()
    if parcels and d['version'] not in (VERSION,'1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not document._local:raise ValueError('필지는 명시적인 Environment 1.5 전환이 필요합니다.')
    for pid,p in parcels.items():
        validate_id(pid,'parcel');validate_polygon(p['polygon'])
        if not document._local:
            from building_creator.core.road_frontage import validate_reference
            validate_reference(d,p)
            from building_creator.core.water_frontage import validate_reference as validate_water_frontage
            validate_water_frontage(d,p)
        ids=p.get('point_ids',[])
        if len(ids)!=len(p['polygon']) or len(set(ids))!=len(ids):raise ValueError('필지 경계 점 ID가 누락·중복됐습니다.')
        for key in ids:
            validate_id(key,'ppt')
            if key in seen:raise ValueError('필지 경계 점 ID는 독립적이어야 합니다.')
            seen.add(key)
        r=d['regions'].get(p.get('region_id'));g=d['grounds'].get(p.get('ground_id'))
        if not r or not g:raise ValueError('필지의 구역·지면 참조가 끊어졌습니다.')
        if any(p.get(k)!=r.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('필지의 구역·지면·소유권·좌표계가 일치하지 않습니다.')
        if not contains_polygon(polygon(r),p['polygon']):raise ValueError('필지가 선택한 구역 범위 밖입니다.')
        from building_creator.core.environment import contains
        if not all(contains(g['bounds'],*v) for v in p['polygon']):raise ValueError('필지가 지정 지면 범위 밖입니다.')
        if g['kind']=='MESH':
            from building_creator.core.ground_surface import uncovered_area
            surface=[[g['mesh']['vertices'][i] for i in t] for t in g['mesh']['triangles']]
            if any(uncovered_area(t,surface)>1e-8 for t in triangles(p['polygon'])):raise ValueError('필지 지면에 빈 공간이 있습니다.')
    if document._local:return  # Cross-frame spatial checks use authority, never a partial projection.
    items=list(parcels.items())
    for i,(pid,p) in enumerate(items):
        poly=world_polygon(d,p)
        for oid,other in items[i+1:]:
            if root(d,p['ground_id'])==root(d,other['ground_id']) and overlap(poly,world_polygon(d,other))>1e-7:raise ValueError('필지 내부가 중첩됩니다: '+pid+' / '+oid)
        for sid,s in d['sites'].items():
            if root(d,p['ground_id'])==root(d,s['ground_id']) and s.get('parcel_id')!=pid and overlap(poly,world_polygon(d,s))>1e-7:raise ValueError('필지가 기존 보호 대지와 겹칩니다: '+sid)
        from building_creator.core.environment import road_strips
        for rid,r in d['roads'].items():
            if root(d,p['ground_id'])!=root(d,r['ground_id']):continue
            frame=d['frames'][r['frame_id']]
            if any(overlap(poly,[point(frame,v) for v in strip])>1e-7 for strip in road_strips(r)):raise ValueError('필지가 도로·보도와 겹칩니다: '+rid)
    for sid,s in d['sites'].items():
        if 'parcel_id' not in s:continue
        p=parcels.get(s['parcel_id'])
        if not p or any(s.get(k)!=p.get(k) for k in ('ground_id','frame_id','owner_id')):raise ValueError('대지의 필지 참조·소유권이 일치하지 않습니다: '+sid)
        if not contains_polygon(p['polygon'],s['polygon']):raise ValueError('건물의 보호 대지가 필지 범위 밖입니다. 건물을 축소하지 않습니다.')

def available(d,pid,site_id=None):
    p=d.get('parcels',{}).get(pid)
    if p is None:raise ValueError('필지 참조가 끊어졌습니다. 사용할 필지를 명시적으로 선택하세요.')
    editable(d,p)
    from building_creator.core.cultivation import record
    if record(p) is not None:raise ValueError('경작 중인 필지입니다. 작물·둑을 건물로 덮어쓰지 않습니다. 명시적 용도 전환이 필요합니다: '+pid)
    # A merge may preserve multiple existing sites. Their ordinary edits retain
    # their own binding; new occupancy still requires an unused parcel.
    if site_id and d['sites'].get(site_id,{}).get('parcel_id')==pid:return p
    if any(s.get('parcel_id')==pid and sid!=site_id for sid,s in d['sites'].items()):raise ValueError('이미 대지가 참조하는 필지입니다. 기존 참조를 보존합니다.')
    return p
