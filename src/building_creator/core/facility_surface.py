"""Explicit sidewalk/roadside attachment. Values only; no closest-road query."""
from copy import deepcopy
import math
from building_creator.core.roads import normals
from building_creator.core.parcels import contains_polygon

VERSION='1.0.0'
ROADSIDE_VERSION='1.1.0'
ROADSIDE_ENVIRONMENT_VERSION='1.48.0'
ROADSIDE_EXTENT=8.
FIELDS={'version','mode','road_id','segment_id','point_ids','points','width','sidewalk','side','station','inset','facing'}
FACING=('ALONG','OPPOSITE','TOWARD_ROAD','AWAY_ROAD')


def known(value):
    return isinstance(value,dict) and (value.get('version'),value.get('mode')) in ((VERSION,'SIDEWALK'),(ROADSIDE_VERSION,'ROADSIDE'))


def road(document,binding,facility=None):
    rid=binding.get('road_id','');sid=binding.get('segment_id','');r=document['roads'].get(rid)
    tag=rid+' / '+sid+(' / '+facility['facility_id'] if facility else '')
    if r is None or r.get('surface_version',0)<3 or sid not in r.get('segment_ids',[]):raise ValueError('명시한 보도 도로·구간 참조가 없거나 안정적 상면 버전 3이 아닙니다: '+tag)
    if facility and any(r.get(k)!=facility.get(k) for k in ('owner_id','frame_id','ground_id','region_id')):raise ValueError('보도 시설과 도로의 소유자·프레임·지면·구역이 다릅니다: '+tag)
    i=r['segment_ids'].index(sid)
    return r,i


def bind(document,region,road_id,segment_id,*,side,station,inset,facing,previous=None,mode='SIDEWALK'):
    b={'road_id':road_id,'segment_id':segment_id};r,i=road(document,b)
    if any(r.get(k)!=region.get(k) for k in ('owner_id','frame_id','ground_id')) or r.get('region_id') not in document['regions'] or document['regions'][r['region_id']]!=region:raise ValueError('명시한 도로와 시설 구역의 소유자·프레임·지면이 다릅니다: '+road_id)
    if mode not in ('SIDEWALK','ROADSIDE'):raise ValueError('보도 또는 기존 도로변 지면 연결을 명시적으로 선택하세요: '+road_id)
    b.update(version=ROADSIDE_VERSION if mode=='ROADSIDE' else VERSION,mode=mode,point_ids=deepcopy(r['point_ids'][i:i+2]),points=deepcopy(r['points'][i:i+2]),width=r['width'],sidewalk=r.get('sidewalk',0),side=side,station=station,inset=inset,facing=facing)
    if previous:
        if not known(previous):raise ValueError('미지원 보도 연결 기록을 덮어쓰지 않습니다.')
        # Reconnection may preserve opaque metadata only when it still describes
        # the exact same host, rather than pretending it applies to another road.
        extra=set(previous)-FIELDS
        if extra and any(previous.get(k)!=b.get(k) for k in FIELDS):raise ValueError('보도 연결의 중첩 미지 데이터를 먼저 보존하세요: '+road_id+' / '+segment_id)
        b={**deepcopy(previous),**b}
    resolve(document,b)
    return b


def resolve(document,binding,facility=None):
    if not known(binding):raise ValueError('지원하지 않는 도로 표면 연결 버전·모드입니다.')
    r,i=road(document,binding,facility);tag=binding['road_id']+' / '+binding['segment_id']+(' / '+facility['facility_id'] if facility else '')
    if any(binding.get(k)!=v for k,v in (('point_ids',r['point_ids'][i:i+2]),('points',r['points'][i:i+2]),('width',r['width']),('sidewalk',r.get('sidewalk',0)))):raise ValueError('시설이 참조하는 도로 구간·폭·높이가 변경됐습니다. 기존 시설을 명시적으로 해제·재연결하세요: '+tag)
    if binding.get('side') not in ('LEFT','RIGHT') or binding.get('facing') not in FACING:raise ValueError('보도 좌우·정면 방향을 명시적으로 선택하세요: '+tag)
    if any(type(binding.get(k)) not in (int,float) or not math.isfinite(binding[k]) for k in ('station','inset')):raise ValueError('보도 구간 거리·이격은 유한한 미터 값입니다: '+tag)
    a,b=r['points'][i:i+2];length=math.dist(a[:2],b[:2]);station=binding['station'];inset=binding['inset'];walk=r.get('sidewalk',0)
    if binding['mode']=='ROADSIDE':
        from building_creator.core.road_curves import data as curve
        if len(r['points'])!=2 or curve(r) is not None or walk!=0:raise ValueError('도로변 연결은 보도 없는 단일 직선 도로를 지원합니다. 기존 보도·꺾임·곡선을 추측해 대체하지 않습니다: '+tag)
        if any(m.get('road_id')==binding['road_id'] for junction in document.get('road_junctions',{}).values() for m in junction.get('members',[])):raise ValueError('이 도로변 연결은 교차로 없는 서비스 도로를 지원합니다. 교차부 여유를 추측하지 않습니다: '+tag)
        if length<=1e-8:raise ValueError('도로변 연결의 도로 구간이 퇴화했습니다: '+tag)
        walk=ROADSIDE_EXTENT
    if not 0<=station<=length or not 0<inset<walk:raise ValueError('보도 구간 거리 또는 아스팔트 경계부터의 이격이 범위 밖입니다: '+tag)
    sign=1 if binding['side']=='LEFT' else -1;theta=math.atan2(b[1]-a[1],b[0]-a[0]);nx,ny=-math.sin(theta),math.cos(theta);t=station/length;offset=sign*(r['width']/2+inset)
    position=[a[0]+t*(b[0]-a[0])+nx*offset,a[1]+t*(b[1]-a[1])+ny*offset,0]
    yaw=theta+{'ALONG':math.pi/2,'OPPOSITE':-math.pi/2,'TOWARD_ROAD':(0 if sign==1 else math.pi),'AWAY_ROAD':(math.pi if sign==1 else 0)}[binding['facing']]
    n=normals(r['points']);lo,hi=sorted((sign*r['width']/2,sign*(r['width']/2+walk)))
    quad=[[p[0]+n[j][0]*o,p[1]+n[j][1]*o] for p,j,o in ((a,i,hi),(a,i,lo),(b,i+1,lo),(b,i+1,hi))]
    if facility:
        from building_creator.core.facilities import areas
        if math.dist(position[:2],facility['position'][:2])>1e-8 or abs(math.atan2(math.sin(yaw-facility['yaw']),math.cos(yaw-facility['yaw'])))>1e-8:raise ValueError('시설 위치·회전이 명시한 보도 연결과 다릅니다: '+tag)
        if any(not contains_polygon(quad,p) for p in areas(facility)):raise ValueError('고정 치수 시설·전면 사용/정비 여유가 선택한 '+('도로변 8m 범위 또는 차도 바깥' if binding['mode']=='ROADSIDE' else '보도 구간')+' 밖입니다. 자산을 축소하지 않습니다: '+tag)
    return position,yaw,quad
