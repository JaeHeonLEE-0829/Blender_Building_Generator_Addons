"""Environment-owned fixed living props and captured mounting support.

No implicit parcel ownership, terrain alteration, nearest-road binding or resizing.
The prop's Asset anchor is mounted on the explicitly captured shallow plinth.
"""
import math
from functools import cache
from building_creator.assets.living import resolve,PROFILES,BINDING_FIELDS
from building_creator.core.values import digest,validate_id
from building_creator.core.frames import point,forward_projection
from building_creator.core.parcels import root,contains_polygon
from building_creator.core.regions import polygon,overlap,triangles,cross
from building_creator.core.yards import capture
from building_creator.core.facility_surface import known as known_surface
from building_creator.assets.road_signs import PROFILES as SIGN_PROFILES

VERSION='1.0.0'
LIGHT_FIELDS={'version','enabled','energy','color'}
FIELDS={'facility_schema_version','facility_id','asset_kind','asset_binding','asset_copy','owner_id','frame_id','ground_id','region_id','position','yaw','support','support_hash','extensions','locked','detached','user_modified','overrides','attachments'}

def known(v):
    if not isinstance(v,dict):return False
    copied=v.get('asset_copy')
    if copied is not None:
        # Connection-bearing lights, signs and poles require their own exact
        # emitter/terminal mapping before they can use a copied Asset.
        if v.get('asset_kind') not in ('BENCH','BIN','VENDING_DRINK','VENDING_CUP','STREETLIGHT','POLE_KR','POLE_JP',*SIGN_PROFILES):return False
        try:
            from building_creator.application.commands.facility_asset_candidates import candidate
            valid=candidate(copied,v.get('asset_kind'))['binding']==v.get('asset_binding')
        except (ValueError,KeyError,TypeError):return False
    else:valid=v.get('asset_binding',{}).get('asset_version') in (('1.0.0','1.0.1','1.0.2') if v.get('asset_kind','').startswith('POLE_') else ('1.0.0','1.0.1') if v.get('asset_kind') in ('VENDING_DRINK','BENCH') or v.get('asset_kind') in SIGN_PROFILES else ('1.0.0',))
    return (v.get('facility_schema_version')==VERSION and v.get('asset_kind') in PROFILES and valid
        and (v['asset_kind']!='STREETLIGHT' or isinstance(v.get('lighting'),dict) and v['lighting'].get('version')=='1.0.0')
        and (v['asset_kind'] not in SIGN_PROFILES or isinstance(v.get('road_sign'),dict) and v['road_sign'].get('version')=='1.0.0')
        and ('surface_binding' not in v or known_surface(v['surface_binding'])))


def fields(v):return FIELDS|{'surface_binding'}|({'lighting'} if v['asset_kind']=='STREETLIGHT' else set())|({'road_sign'} if v['asset_kind'] in SIGN_PROFILES else set())


def default_light():return {'version':'1.0.0','enabled':True,'energy':150.,'color':[1.,.72,.42]}


def areas(v):
    angle=v['yaw'];c,s=math.cos(angle),math.sin(angle);x,y=v['position'][:2]
    def pose(poly):return [[x+c*u-s*z,y+s*u+c*z] for u,z in poly]
    if v.get('asset_copy'):
        from building_creator.application.commands.facility_asset_candidates import candidate
        return [pose(poly) for poly in candidate(v['asset_copy'],v['asset_kind'])['footprints']]
    a=resolve(v['asset_kind'],v.get('asset_binding'));w,d,h=a['dimensions']
    rect=[[-w/2,-d/2],[w/2,-d/2],[w/2,d/2],[-w/2,d/2]]
    q=a['clearance'][0];cx,cy=q['transform']['position'][:2];cw,cd=q['dimensions'][:2]
    return [pose(rect),pose([[cx-cw/2,cy-cd/2],[cx+cw/2,cy-cd/2],[cx+cw/2,cy+cd/2],[cx-cw/2,cy+cd/2]])]

def mount(value,surface_triangles):
    value['support']=capture(areas(value)[0],surface_triangles)
    heights=[p[2] for t in value['support'] for p in t]
    if max(heights)-min(heights)>.02+1e-9:raise ValueError('생활시설의 얕은 고정 받침은 바닥 높이 차이 2cm 이하를 지원합니다. 지형을 자동 변경하지 않습니다.')
    value['position'][2]=max(heights)+.03;value['support_hash']=digest(value['support'])

def world_areas(d,v):return [[point(d['frames'][v['frame_id']],p)[:2] for p in poly] for poly in areas(v)]

def validate(document):
    d=document.data
    collisions = None
    for fid,v in d.get('facilities',{}).items():
        if not known(v):continue
        if not document._local and tuple(map(int,d['version'].split('.')))<(1,16,0):raise ValueError('실제 생활시설에는 명시적 Environment 1.16 전환이 필요합니다: '+fid)
        if 'surface_binding' in v:
            if not document._local and tuple(map(int,d['version'].split('.')))<(1,17,0):raise ValueError('보도 부착에는 명시적 Environment 1.17 전환이 필요합니다: '+fid)
            from building_creator.core.facility_surface import resolve as resolve_surface
            if not document._local and v['surface_binding'].get('mode')=='ROADSIDE' and tuple(map(int,d['version'].split('.')))<(1,48,0):raise ValueError('명시 도로변 지면 연결에는 Environment1.48이 필요합니다: '+fid)
            resolve_surface(d,v['surface_binding'],v)
        if v['asset_kind'] in SIGN_PROFILES:
            if not document._local and tuple(map(int,d['version'].split('.')))<(1,19,0):raise ValueError('진행 방향 도로 표지에는 명시적 Environment 1.19 전환이 필요합니다: '+fid)
            from building_creator.core.road_signs import validate as validate_sign
            validate_sign(d,v)
        if v['asset_kind']=='STREETLIGHT':
            light=v['lighting']
            if type(light.get('enabled')) is not bool or type(light.get('energy')) not in (int,float) or not math.isfinite(light['energy']) or not 0<=light['energy']<=10000:raise ValueError('가로등 출력은 0..10000W와 명시적 켜짐/꺼짐 값이어야 합니다: '+fid)
            if len(light.get('color',[]))!=3 or any(type(n) not in (int,float) or not math.isfinite(n) or not 0<=n<=1 for n in light['color']):raise ValueError('가로등의 선형 RGB 색이 유효하지 않습니다: '+fid)
        validate_id(fid,'fac')
        if v.get('facility_id')!=fid:raise ValueError('생활시설 ID와 문서 참조가 다릅니다: '+fid)
        if len(v['position'])!=3 or any(type(n) not in (int,float) or not math.isfinite(n) for n in [*v['position'],v['yaw']]):raise ValueError('생활시설의 위치·회전은 유한한 미터·라디안 값이어야 합니다: '+fid)
        if v.get('asset_copy'):
            if not document._local and tuple(map(int,d['version'].split('.')))<(1,33,0):raise ValueError('사용자 시설 자산에는 명시적 Environment 1.33 전환이 필요합니다: '+fid)
        elif resolve(v['asset_kind'],v.get('asset_binding'))['binding']!={k:x for k,x in v['asset_binding'].items() if k in BINDING_FIELDS}:raise ValueError('정확한 생활시설 자산 버전·내용 바인딩이 다릅니다: '+fid)
        r=d['regions'].get(v['region_id']);g=d['grounds'].get(v['ground_id'])
        if not r or not g or any(v.get(k)!=r.get(k) for k in ('owner_id','frame_id','ground_id')):raise ValueError('생활시설의 구역·지면·소유자·프레임 참조가 끊어졌습니다: '+fid)
        for poly in areas(v):
            if not contains_polygon(polygon(r),poly):raise ValueError('생활시설 또는 전면 사용·정비 여유가 구역 범위 밖입니다: '+fid)
        if digest(v['support'])!=v['support_hash']:raise ValueError('생활시설 받침의 실측 표면 해시가 다릅니다: '+fid)
        check={'asset_kind':v['asset_kind'],'position':list(v['position']),'yaw':v['yaw']}
        if v.get('asset_copy'):check['asset_copy']=v['asset_copy']
        mount(check,v['support'])
        if abs(check['position'][2]-v['position'][2])>1e-9:raise ValueError('생활시설 높이가 명시적 받침과 다릅니다: '+fid)
        if document._local:continue
        if collisions is None:
            collisions = _collision_check(d)
        collisions(fid, v)

def _apart(a, b):
    return (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


class _Footprints:
    """Projected geometry private to one validation. Preserve polygon evaluation order."""
    def __init__(self, polys):
        self.polys = polys
        self.boxes = {}
        self.envelope = None

    def _box(self, index):
        if index not in self.boxes:
            poly = self.polys[index]
            parts = triangles(poly)
            # Invalid ear clipping must still raise. Degenerate clipping triangles
            # use the original narrow phase even when their bounds are disjoint.
            regular = all(len(t) == 3 and math.isfinite(cross(*t)) and cross(*t) > 0
                          for t in parts)
            box = None
            if regular:
                xs, ys = zip(*poly)
                box = min(xs), min(ys), max(xs), max(ys)
            self.boxes[index] = box
            if len(self.boxes) == len(self.polys) and all(self.boxes.values()):
                left, bottom, right, top = zip(*self.boxes.values())
                self.envelope = min(left), min(bottom), max(right), max(top)
        return self.boxes[index]

    def ensure_envelope(self):
        if self.envelope is None and self.polys and len(self.boxes) < len(self.polys):
            for i in range(len(self.polys)):
                self._box(i)
        return self.envelope

    def intersects(self, other):
        if self.envelope and other.envelope and _apart(self.envelope, other.envelope):
            return False
        for i, a in enumerate(self.polys):
            for j, b in enumerate(other.polys):
                left, right = self._box(i), other._box(j)
                if left and right and _apart(left, right):
                    continue
                if overlap(a, b) > 1e-7:
                    return True
        return False


def _collision_check(d):
    """Reuse only projections observed during this single synchronous document read."""
    from building_creator.core.environment import road_strips, SpatialIndex
    from building_creator.core.fences import layout
    from building_creator.core.access import clearance
    from building_creator.core.yards import patches

    @cache
    def ground_of(gid):
        return root(d, gid)

    @cache
    def projector(frame_id):
        return forward_projection(d['frames'][frame_id])

    def pose(item, polys):
        fwd = projector(item['frame_id'])
        return _Footprints([[fwd(p)[:2] for p in poly] for poly in polys])

    def vertical(item):
        level = projector(item['frame_id'])(item['position'])[2]
        if item.get('asset_copy'):
            from building_creator.application.commands.facility_asset_candidates import candidate
            height = candidate(item['asset_copy'], item['asset_kind'])['bounds'][1][2]
        else:
            height = PROFILES[item['asset_kind']]['dimensions'][2]
        return level, level + max(height, 2.)

    @cache
    def facility(fid):
        item = d['facilities'][fid]
        return _Footprints(world_areas(d, item))

    @cache
    def height(fid):
        return vertical(d['facilities'][fid])

    @cache
    def recognized(fid):
        return known(d['facilities'][fid])

    @cache
    def site_shape(sid):
        site = d['sites'][sid]
        polys = [site['polygon']]
        path = site.get('access', [])
        if len(path) > 1:
            try:
                polys += clearance(site)
            except ValueError:
                # Protect the existing landing of an opaque older access path.
                x = [p[0] for p in path]
                y = [p[1] for p in path]
                polys.append([[min(x)-1.05,min(y)-1.05],[max(x)+1.05,min(y)-1.05],
                              [max(x)+1.05,max(y)+1.05],[min(x)-1.05,max(y)+1.05]])
        return pose(site, polys)

    @cache
    def road_shape(rid):
        road = d['roads'][rid]
        return pose(road, road_strips(road))

    @cache
    def fence_shape(fid):
        fence = d['fences'][fid]
        return pose(fence, [p.get('clearance_polygon', p['footprint']) for p in layout(d, fence)])

    @cache
    def yard_shape(pid):
        parcel = d['parcels'][pid]
        return pose(parcel, [p['polygon'] for p in patches(parcel['yard'])])

    def build_index(ids, shape_fn):
        index = SpatialIndex()
        unbounded = []
        for key in ids:
            fp = shape_fn(key)
            if not fp.polys:
                continue
            env = fp.ensure_envelope()
            if env is not None:
                index.insert(key, env)
            else:
                unbounded.append(key)
        return index, tuple(unbounded), tuple(sorted(ids))

    def query_index(bundle, env):
        index, unbounded, all_ids = bundle
        if env is None:
            return all_ids
        hits = index.query(env)
        if unbounded:
            return sorted(set(hits) | set(unbounded))
        return hits

    fac_bundle = None
    unrecognized_facilities = None
    site_bundles = {}
    road_bundles = {}
    fence_bundles = {}
    yard_bundles = {}

    def get_facilities():
        nonlocal fac_bundle, unrecognized_facilities
        if fac_bundle is None:
            unrecognized_facilities = tuple(oid for oid in d.get('facilities', {}) if not recognized(oid))
            ok_ids = [oid for oid in d.get('facilities', {}) if recognized(oid)]
            fac_bundle = build_index(ok_ids, facility)
        return fac_bundle, unrecognized_facilities

    def get_sites(gid):
        bundle = site_bundles.get(gid)
        if bundle is None:
            ids = [sid for sid, site in d['sites'].items() if ground_of(site['ground_id']) == gid]
            bundle = build_index(ids, site_shape)
            site_bundles[gid] = bundle
        return bundle

    def get_roads(gid, exclude=None):
        if exclude is None:
            bundle = road_bundles.get(gid)
            if bundle is None:
                ids = [rid for rid, road in d['roads'].items() if ground_of(road['ground_id']) == gid]
                bundle = build_index(ids, road_shape)
                road_bundles[gid] = bundle
            return bundle
        cache_key = (gid, exclude)
        bundle = road_bundles.get(cache_key)
        if bundle is None:
            ids = [rid for rid, road in d['roads'].items() if rid != exclude and ground_of(road['ground_id']) == gid]
            bundle = build_index(ids, road_shape)
            road_bundles[cache_key] = bundle
        return bundle

    def get_fences(gid):
        bundle = fence_bundles.get(gid)
        if bundle is None:
            ids = [fence_id for fence_id, fence in d.get('fences', {}).items() if ground_of(fence['ground_id']) == gid]
            bundle = build_index(ids, fence_shape)
            fence_bundles[gid] = bundle
        return bundle

    def get_yards(gid):
        bundle = yard_bundles.get(gid)
        if bundle is None:
            ids = [pid for pid, parcel in d.get('parcels', {}).items() if parcel.get('yard') and ground_of(parcel['ground_id']) == gid]
            bundle = build_index(ids, yard_shape)
            yard_bundles[gid] = bundle
        return bundle

    def check(fid, v):
        stored = d.get('facilities', {}).get(fid) is v
        world = facility(fid) if stored else _Footprints(world_areas(d, v))
        wenv = world.ensure_envelope()
        gid = ground_of(v['ground_id'])
        current_height = None
        bundle, unrecognized = get_facilities()
        for oid in query_index(bundle, wenv):
            if oid == fid:
                continue
            if current_height is None:
                current_height = height(fid) if stored else vertical(v)
            other_height = height(oid)
            if current_height[1] <= other_height[0]+1e-7 or other_height[1] <= current_height[0]+1e-7:
                continue
            if world.intersects(facility(oid)):
                raise ValueError('생활시설·전면 사용/정비 여유가 겹칩니다: ' + fid + ' / ' + oid)
        for oid in unrecognized:
            if oid != fid:
                raise ValueError('미지원 생활시설의 물리 여유를 자동 해석하지 않습니다: ' + oid)
        for sid in query_index(get_sites(gid), wenv):
            if world.intersects(site_shape(sid)):
                raise ValueError('생활시설·사용 여유가 보호 대지·진입로와 충돌합니다: ' + fid + ' / ' + sid)
        bound_road = v.get('surface_binding', {}).get('road_id')
        for rid in query_index(get_roads(gid, bound_road), wenv):
            if bound_road == rid:
                continue
            if world.intersects(road_shape(rid)):
                raise ValueError('지면 위 생활시설이 도로·보도를 침범합니다. 도로 표면 부착은 별도 명시적 기능이 필요합니다: ' + fid + ' / ' + rid)
        for fence_id in query_index(get_fences(gid), wenv):
            if world.intersects(fence_shape(fence_id)):
                raise ValueError('생활시설·사용 여유가 담장·대문 통과/동작과 충돌합니다: ' + fid + ' / ' + fence_id)
        for pid in query_index(get_yards(gid), wenv):
            if world.intersects(yard_shape(pid)):
                raise ValueError('기존 마당 위 부착은 마당 표면을 명시적으로 연결해야 합니다. 지면 시설로 대체하지 않습니다: ' + fid + ' / ' + pid)
    return check


def check_collisions(d, fid, v):
    _collision_check(d)(fid, v)
