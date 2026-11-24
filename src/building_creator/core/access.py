"""Identity/protection metadata for the existing site.access polyline.

Coordinates remain solely in site.access. This extension never stores a second
path, infers another road, or moves the existing endpoint anchors.
"""
from copy import deepcopy
import math
from building_creator.core.values import digest,stable_id,validate_id

KEY='org.buildingcreator.access_edit'
VERSION='1.0.0'
MAX_SLOPE=.15

def metadata(site):return site.get('extensions',{}).get(KEY,{})

def known(site):
    e=metadata(site)
    return (isinstance(e,dict) and e.get('version')==VERSION and
            e.get('access_hash')==digest(site.get('access',[])) and
            len(e.get('point_ids',[]))==len(site.get('access',[])))

def clearance(site):
    """Match the existing connected exterior landing and internal-ramp split."""
    from building_creator.core.roads import validate_shape
    from building_creator.core.regions import meet
    path=site.get('access',[]);start=site.get('access_terrain_start',0)
    if type(start) is not int or not 0<=start<=len(path)-2:raise ValueError('진입로 지면 영향 구간 참조가 잘못됐습니다.')
    for i,(a,b) in enumerate(zip(path,path[1:])):
        for j,(c,d) in enumerate(zip(path,path[1:])):
            if j>i+1 and meet(a,b,c,d):raise ValueError('진입로 제어선이 자기 교차·접촉합니다.')
    from building_creator.core.access_surface import profile,end_index
    drive=profile(site)
    if drive is not None:
        if start:raise ValueError('외부 분할 통로의 차량 폭은 명시적으로 지원하지 않습니다.')
        end=end_index(site);sections=[(0,path[:end+1]),(end,path[end:])]
    else:sections=[(0,path)] if not start else [(start,path[start:]),(0,path[:start+1])]
    result={}
    for offset,points in sections:
        width=drive['width']+.3 if drive is not None and offset==0 else 2.1
        strips=validate_shape({'points':points,'width':width,'sidewalk':0})
        result.update({offset+i:value for i,value in enumerate(strips)})
    return [result[i] for i in range(len(path)-1)]

def validate(site):
    e=metadata(site)
    if not e:return
    if e.get('version')!=VERSION:raise ValueError('지원하지 않는 진입로 편집 기록입니다.')
    if site.get('access_manual') is not True:raise ValueError('명시적 진입로 제어점 기록의 수동 편집 소유권이 없습니다.')
    path=site.get('access',[]);ids=e.get('point_ids',[])
    if not 2<=len(path)<=128 or len(ids)!=len(path) or len(set(ids))!=len(ids):raise ValueError('진입로 제어점 ID가 누락·중복됐습니다.')
    if any(len(p)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in p) for p in path):raise ValueError('진입로는 유한한 XYZ 좌표입니다.')
    for key in ids:validate_id(key,'apt')
    clearance(site)
    if any(math.dist(a[:2],b[:2])<.10 or abs(b[2]-a[2])/math.dist(a[:2],b[:2])>MAX_SLOPE for a,b in zip(path,path[1:])):raise ValueError('진입로 점 간격 10cm·종단 경사 15% 제한을 벗어납니다.')
    if e.get('access_hash')!=digest(path):raise ValueError('진입로 제어점 기록과 실제 경로 해시가 다릅니다. 직접 편집을 자동 덮어쓰지 않습니다.')
    retired=e.get('retired_points',{})
    for key,value in retired.items():
        validate_id(key,'apt')
        if key in ids:raise ValueError('삭제 기록의 진입로 점 ID를 재사용할 수 없습니다: '+key)
        p=value['position']
        if len(p)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in p):raise ValueError('삭제한 진입로 제어점 기록이 잘못됐습니다: '+key)
    if set(e.get('point_state',{}))-set(ids):raise ValueError('진입로 제어점의 보호·부착물 참조가 끊어졌습니다.')
    if any(not isinstance(value,dict) for value in e.get('point_state',{}).values()):raise ValueError('진입로 제어점 보호 기록이 잘못됐습니다.')

def validate_document(document):
    seen=set()
    for sid,site in document.data['sites'].items():
        e=metadata(site)
        if not e:continue
        if not document._local and tuple(map(int,document.data['version'].split('.')))<(1,15,0):raise ValueError('명시적 진입로 편집에는 Environment 1.15가 필요합니다: '+sid)
        validate(site)
        for key in [*e['point_ids'],*e.get('retired_points',{})]:
            if key in seen:raise ValueError('진입로 제어점 ID가 다른 경로와 중복됐습니다: '+key)
            seen.add(key)

def initialize(site,site_id):
    """Called only inside an explicit edit proposal, never during load/diagnostics."""
    e=metadata(site)
    if KEY in site.get('extensions',{}) and (not isinstance(e,dict) or e.get('version')!=VERSION):raise ValueError('미지원 진입로 기록을 조용히 변환하지 않습니다.')
    if e:
        validate(site);return site['extensions'][KEY]
    e={'version':VERSION,'point_ids':[stable_id('apt',site_id,'legacy:'+str(i)) for i in range(len(site.get('access',[])))],
       'point_state':{},'retired_points':{},'access_hash':digest(site.get('access',[])),'extensions':{}}
    site.setdefault('extensions',{})[KEY]=e
    return e

def protect_points(site,indices):
    e=metadata(site)
    if not e:return
    from building_creator.core.fences import FLAGS
    for index in indices:
        key=e['point_ids'][index];state=e.get('point_state',{}).get(key,{})
        if any(state.get(flag) for flag in FLAGS):raise ValueError('잠금·분리·사용자 수정된 진입로 제어점을 보존합니다: '+key)
        if state.get('attachments'):raise ValueError('진입로 제어점 부착물의 안전한 매핑이 필요합니다: '+key)

def translated(site):
    """Explicit rigid movement retains authored IDs and all point metadata."""
    e=metadata(site)
    if not e:return
    if e.get('version')!=VERSION:raise ValueError('지원하지 않는 진입로 이동 기록입니다.')
    protect_points(site,range(len(e['point_ids'])))
    e['access_hash']=digest(site.get('access',[]))
    validate(site)
