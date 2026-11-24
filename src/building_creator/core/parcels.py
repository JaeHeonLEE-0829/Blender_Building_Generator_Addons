"""Authored buildable areas. Sites remain the protected ground authority."""
from building_creator.core.regions import validate_polygon,polygon,area,overlap,triangles
from building_creator.core.values import validate_id
from building_creator.core.frames import point,forward_projection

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
    from building_creator.core.environment import version_at_least,bounds_of,road_strips,SpatialIndex
    d=document.data;parcels=d.get('parcels',{});seen=set()
    if parcels and not version_at_least(d['version'],VERSION) and not document._local:raise ValueError('필지는 명시적인 Environment 1.5 전환이 필요합니다.')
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
    if parcels:
        roots={};fwd_map={};parcel_shapes={};site_shapes={};road_shapes={}
        parcel_indices={};site_indices={};road_indices={}
        def ground(item):
            gid=item['ground_id']
            if gid not in roots:roots[gid]=root(d,gid)
            return roots[gid]
        def fwd_of(fid):
            fn=fwd_map.get(fid)
            if fn is None:fn=forward_projection(d['frames'][fid]);fwd_map[fid]=fn
            return fn
        def bounded(poly):return bounds_of(poly),poly
        def collides(left,right):
            a,p=left;b,q=right
            if a[2]<b[0] or b[2]<a[0] or a[3]<b[1] or b[3]<a[1]:return False
            return overlap(p,q)>1e-7
        items=list(parcels.items())
        parcel_pos={pid:idx for idx,(pid,_) in enumerate(items)}
        active_grounds=set()
        for pid,p in items:
            gid=ground(p);active_grounds.add(gid)
            proj=fwd_of(p['frame_id'])
            shape_val=bounded([proj(v) for v in p['polygon']])
            parcel_shapes[pid]=shape_val
            parcel_indices.setdefault(gid,SpatialIndex()).insert(pid,shape_val[0])
        for sid,s in d['sites'].items():
            gid=ground(s)
            if gid not in active_grounds:continue
            proj=fwd_of(s['frame_id'])
            shape_val=bounded([proj(v) for v in s['polygon']])
            site_shapes[sid]=shape_val
            site_indices.setdefault(gid,SpatialIndex()).insert(sid,shape_val[0])
        for rid,r in d['roads'].items():
            gid=ground(r)
            if gid not in active_grounds:continue
            proj=fwd_of(r['frame_id'])
            strips=[bounded([proj(v) for v in strip]) for strip in road_strips(r)]
            road_shapes[rid]=strips
            if strips:
                rbox=(min(s[0][0] for s in strips),min(s[0][1] for s in strips),
                      max(s[0][2] for s in strips),max(s[0][3] for s in strips))
                road_indices.setdefault(gid,SpatialIndex()).insert(rid,rbox)
        for i,(pid,p) in enumerate(items):
            poly=parcel_shapes[pid];box=poly[0];gid=ground(p)
            for oid in parcel_indices[gid].query(box):
                if parcel_pos[oid]>i and collides(poly,parcel_shapes[oid]):raise ValueError('필지 내부가 중첩됩니다: '+pid+' / '+oid)
            sidx=site_indices.get(gid)
            if sidx is not None:
                for sid in sidx.query(box):
                    if d['sites'][sid].get('parcel_id')!=pid and collides(poly,site_shapes[sid]):raise ValueError('필지가 기존 보호 대지와 겹칩니다: '+sid)
            ridx=road_indices.get(gid)
            if ridx is not None:
                for rid in ridx.query(box):
                    if any(collides(poly,strip) for strip in road_shapes[rid]):raise ValueError('필지가 도로·보도와 겹칩니다: '+rid)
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
