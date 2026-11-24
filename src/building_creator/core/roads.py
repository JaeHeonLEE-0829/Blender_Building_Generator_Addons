"""Authored polyline road identity, miter footprint and grade. No Blender API."""
from copy import deepcopy
import math
from building_creator.core.values import stable_id,validate_id
from building_creator.core.regions import validate_polygon,overlap,meet

VERSION='1.7.0'
KEY='org.buildingcreator.road_edit'
EDIT_VERSION='1.0.0'

def identities(road,rid):
    return (list(road.get('point_ids',[stable_id('rdpt',rid,str(i)) for i in range(len(road['points']))])),
            list(road.get('segment_ids',[stable_id('rdseg',rid,str(i)) for i in range(len(road['points'])-1)])))

def promote(road,rid,region_id):
    road['point_ids'],road['segment_ids']=identities(road,rid)
    road['region_id']=region_id;road['surface_version']=3
    road.setdefault('extensions',{}).setdefault(KEY,{'version':EDIT_VERSION,'retired_points':{},'retired_segments':{}})

def normals(points):
    values=[]
    for a,b in zip(points,points[1:]):
        length=math.dist(a[:2],b[:2])
        if length<.01:raise ValueError('퇴화 도로 구간: 점 간격은 1cm 이상이어야 합니다.')
        values.append((-(b[1]-a[1])/length,(b[0]-a[0])/length))
    result=[]
    for i in range(len(points)):
        a,b=values[max(0,i-1)],values[min(i,len(values)-1)];nx,ny=a[0]+b[0],a[1]+b[1];denom=nx*b[0]+ny*b[1]
        if denom<.25:raise ValueError('도로 꺾임이 너무 급하거나 되접힙니다. 제어점을 명시적으로 완화하세요.')
        result.append((nx/denom,ny/denom))
    return result

def strip_polygons(road,extra=0):
    from building_creator.core.road_curves import evaluated
    road=evaluated(road)
    half=road['width']/2+road.get('sidewalk',0)+extra;n=normals(road['points'])
    for i,(a,b) in enumerate(zip(road['points'],road['points'][1:])):
        yield [[p[0]+n[j][0]*offset,p[1]+n[j][1]*offset] for p,j,offset in ((a,i,half),(a,i,-half),(b,i+1,-half),(b,i+1,half))]

def bands(road):
    from building_creator.core.road_junctions import surface_road
    road=surface_road(road)
    from building_creator.core.road_curves import evaluated
    road=evaluated(road)
    n=normals(road['points']);half=road['width']/2;edge=half+road.get('sidewalk',0)
    offsets=[(-edge,-half),(-half,half),(half,edge)] if edge>half else [(-half,half)]
    for i,(a,b) in enumerate(zip(road['points'],road['points'][1:])):
        for lo,hi in offsets:
            yield [[p[0]+n[j][0]*o,p[1]+n[j][1]*o,p[2]] for p,j,o in ((a,i,hi),(a,i,lo),(b,i+1,lo),(b,i+1,hi))]

def influence_bounds(road):
    from building_creator.core.environment import bounds_of
    margin=max(road.get('blend',3.),2.)
    if road.get('surface_version',1)<3:return bounds_of(road['points'],road['width']/2+road.get('sidewalk',0)+margin)
    return bounds_of([p for strip in strip_polygons(road) for p in strip],margin)

def support(road,x,y):
    """Distance to footprint and base road elevation using explicit top triangles."""
    from building_creator.core.road_curves import segments
    if segments(road) or road.get('_curve_surface'):
        from building_creator.core.road_support import support as indexed_support
        return indexed_support(road,x,y)
    from building_creator.core.environment import segment_distance
    nearest=(float('inf'),0.)
    for q in bands(road):
        for ids in ((0,1,2),(0,2,3)):
            a,b,c=[q[i] for i in ids];den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if abs(den)<1e-12:continue
            u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den;v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den
            if min(u,v,1-u-v)>=-1e-8:return 0.,u*a[2]+v*b[2]+(1-u-v)*c[2]
        for a,b in zip(q,q[1:]+q[:1]):
            distance,t=segment_distance(x,y,a,b)
            if distance<nearest[0]:nearest=(distance,a[2]+t*(b[2]-a[2]))
    return nearest

def validate_shape(road):
    from building_creator.core.road_curves import evaluated,segments
    maximum=513 if segments(road) else 128
    road=evaluated(road)
    p=road['points']
    if not 2<=len(p)<=maximum or any(len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in p):raise ValueError('도로는 유한한 XYZ 제어점 2–128개, 실제 곡선 분할 512개 이하입니다.')
    if not .1<=road['width']<=100 or not 0<=road.get('sidewalk',0)<=30:raise ValueError('도로 폭은 0.1–100m, 보도 폭은 0–30m입니다.')
    for i,(a,b) in enumerate(zip(p,p[1:])):
        for j,(c,d) in enumerate(zip(p,p[1:])):
            if j>i+1 and meet(a,b,c,d):raise ValueError('도로 제어선이 자기 교차·접촉합니다. 평면 교차로 편집은 후속입니다.')
    strips=list(strip_polygons(road))
    for i,strip in enumerate(strips):
        try:validate_polygon(strip)
        except ValueError as exc:raise ValueError('도로·보도 분할 '+str(i+1)+'의 단면이 퇴화·자기 교차합니다. 폭·핸들 접선·꺾임을 명시적으로 조절하세요: '+str(exc)) from exc
    for i,a in enumerate(strips):
        for b in strips[i+1:]:
            if overlap(a,b)>1e-7:raise ValueError('꺾임의 도로·보도 내부가 중첩됩니다. 제어점·폭을 조절하세요.')
    return strips

def validate_document(document):
    d=document.data;seen=set()
    for rid,r in d['roads'].items():
        if 'point_ids' not in r and 'segment_ids' not in r:continue
        validate_id(rid,'road')
        if d['version'] not in (VERSION,'1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not document._local:raise ValueError('도로 점·구간 ID에는 명시적인 Environment 1.7 전환이 필요합니다.')
        if len(r.get('point_ids',[]))!=len(r['points']) or len(r.get('segment_ids',[]))!=len(r['points'])-1:raise ValueError('도로 점·구간 ID가 누락됐습니다.')
        for prefix,ids in (('rdpt',r['point_ids']),('rdseg',r['segment_ids'])):
            for key in ids:
                validate_id(key,prefix)
                if key in seen:raise ValueError('도로 점·구간 ID가 중복됐습니다.')
                seen.add(key)
        ledger=r.get('extensions',{}).get(KEY,{})
        for prefix,field in (('rdpt','retired_points'),('rdseg','retired_segments')):
            for key,value in ledger.get(field,{}).items():
                validate_id(key,prefix)
                if key in seen:raise ValueError('은퇴한 도로 점·구간 ID를 재사용할 수 없습니다.')
                seen.add(key)
                if prefix=='rdpt' and (not isinstance(value.get('position'),list) or len(value['position'])!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in value['position'])):raise ValueError('은퇴한 도로 점 기록이 잘못됐습니다.')
                if prefix=='rdseg':
                    if len(value.get('point_ids',[]))!=2:raise ValueError('은퇴한 도로 구간 기록이 잘못됐습니다.')
                    for pid in value['point_ids']:validate_id(pid,'rdpt')
        strips=validate_shape(r)
        if document._local:continue
        region=d['regions'].get(r.get('region_id'))
        if not region or any(region.get(k)!=r.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('도로의 구역·지면·소유자·프레임 참조가 일치하지 않습니다.')
        from building_creator.core.regions import polygon
        from building_creator.core.parcels import contains_polygon
        from building_creator.core.environment import contains
        ground=d['grounds'][r['ground_id']]
        if any(not contains_polygon(polygon(region),s) or any(not contains(ground['bounds'],*p) for p in s) for s in strips):raise ValueError('도로·보도 꺾임의 실제 외곽이 구역/지면 범위 밖입니다.')
