"""Exact sampled-road frontage geometry, independent of Blender and document IDs.

The existing road mesh uses the same adaptive 5 mm centreline and miter
normals. These helpers deliberately keep every sampled boundary vertex; they
reject over-complex or degenerate parcels rather than decimating the road.
"""
import math
from building_creator.core.road_curves import controls,curved,sample
from building_creator.core.roads import normals
from building_creator.core.regions import validate_polygon


def segment_profile(road,index):
    """Return a selected original segment's rows in the full road miter frame."""
    ids=road.get('segment_ids',[])
    if not 0<=index<len(ids) or not curved(road,ids[index]):raise ValueError('곡선 도로의 기존 구간을 명시적으로 선택하세요.')
    all_points=[];ranges=[]
    for i,sid in enumerate(ids):
        a,b=road['points'][i:i+2]
        row=sample(*(tuple(v) for v in (a,*controls(road,sid),b))) if curved(road,sid) else (tuple(a),tuple(b))
        start=len(all_points)-1 if all_points else 0
        all_points.extend([list(v) for v in (row[1:] if all_points else row)])
        ranges.append((start,len(all_points)-1))
    vectors=normals(all_points);start,end=ranges[index]
    points=all_points[start:end+1];miter=vectors[start:end+1];stations=[0.]
    for a,b in zip(points,points[1:]):stations.append(stations[-1]+math.dist(a[:2],b[:2]))
    return points,miter,stations


def at_station(points,miters,stations,value):
    """Interpolate on the same straight strips used by the realized road."""
    i=next((i for i in range(len(stations)-1) if value<=stations[i+1]),len(stations)-2)
    span=stations[i+1]-stations[i]
    if span<=0:raise ValueError('곡선의 수평 분할이 퇴화했습니다.')
    t=(value-stations[i])/span
    p=[points[i][k]+t*(points[i+1][k]-points[i][k]) for k in range(3)]
    n=[miters[i][k]+t*(miters[i+1][k]-miters[i][k]) for k in range(2)]
    return p,n


def project_station(points,stations,xy):
    """Project onto an explicitly selected curve, rejecting ambiguous endpoints."""
    from building_creator.core.environment import segment_distance
    choices=[]
    for i,(a,b) in enumerate(zip(points,points[1:])):
        distance,t=segment_distance(*xy,a,b)
        choices.append((distance,stations[i]+t*(stations[i+1]-stations[i]),i,t))
    distance=min(v[0] for v in choices)
    matches=[v for v in choices if abs(v[0]-distance)<1e-8]
    if max(v[2] for v in matches)-min(v[2] for v in matches)>1:
        raise ValueError('필지 경계가 선택한 곡선의 여러 위치에 동일하게 투영됩니다.')
    if any(i==0 and t<=1e-9 for _,_,i,t in matches):
        a,b=points[:2]
        if sum((xy[k]-a[k])*(b[k]-a[k]) for k in (0,1)) < -1e-8:
            raise ValueError('필지 전면이 선택한 곡선 구간 시작 밖입니다.')
    if any(i==len(points)-2 and t>=1-1e-9 for _,_,i,t in matches):
        a,b=points[-2:]
        if sum((xy[k]-b[k])*(b[k]-a[k]) for k in (0,1)) > 1e-8:
            raise ValueError('필지 전면이 선택한 곡선 구간 끝 밖입니다.')
    return min(v[1] for v in matches),max(v[1] for v in matches)


def _offset(row,distance,sign):
    p,n=row
    return [p[k]+sign*distance*n[k] for k in range(2)]


def edge_station(road,index,side,xy):
    """Recover the unique station of a saved point on the realized road edge."""
    from building_creator.core.environment import segment_distance
    points,miters,stations=segment_profile(road,index)
    edge=road['width']/2+road.get('sidewalk',0);sign=1 if side=='LEFT' else -1
    boundary=[_offset(row,edge,sign) for row in zip(points,miters)]
    matches=[]
    for i,(a,b) in enumerate(zip(boundary,boundary[1:])):
        distance,t=segment_distance(*xy,a,b)
        if distance<=1e-7:matches.append(stations[i]+t*(stations[i+1]-stations[i]))
    if not matches or max(matches)-min(matches)>1e-7:
        raise ValueError('기존 진입점이 선택 곡선 보도 경계의 유일한 위치가 아닙니다.')
    return matches[0]


def _ray_edge(origin,direction,points,miters,edge,sign):
    """Find a unique forward intersection with the explicitly selected edge."""
    boundary=[_offset((p,n),edge,sign) for p,n in zip(points,miters)]
    hits=[]
    for a,b in zip(boundary,boundary[1:]):
        v=[b[k]-a[k] for k in range(2)];w=[a[k]-origin[k] for k in range(2)]
        cross=lambda x,y:x[0]*y[1]-x[1]*y[0]
        den=cross(direction,v)
        if abs(den)<1e-12:continue
        t=cross(w,v)/den;u=cross(w,direction)/den
        if t>=-1e-8 and -1e-8<=u<=1+1e-8:
            q=[origin[k]+max(0.,t)*direction[k] for k in range(2)]
            if not any(math.dist(q,p)<1e-7 for p in hits):hits.append(q)
    if len(hits)!=1:raise ValueError('진입 방향이 선택 곡선의 도로·보도 경계와 유일하게 만나지 않습니다.')
    return hits[0]


def candidates(road,index,side,offset,count,width,depth,setback,gap,entry_angle):
    """Preview every requested candidate; callers decide all-or-nothing commit."""
    if side not in ('LEFT','RIGHT') or type(count) is not int or not 1<=count<=32:raise ValueError('곡선 전면 방향과 후보 수를 명시하세요.')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (offset,width,depth,setback,gap,entry_angle)) or min(offset,setback,gap)<0 or min(width,depth)<.01 or abs(entry_angle)>80:raise ValueError('유한한 곡선 전면 치수·이격·진입 각도가 필요합니다.')
    points,miters,stations=segment_profile(road,index);sign=1 if side=='LEFT' else -1
    edge=road['width']/2+road.get('sidewalk',0);near=edge+setback;result=[]
    for slot in range(count):
        start=offset+slot*(width+gap);end=start+width;reasons=[]
        if end>stations[-1]+1e-7:reasons.append('전면 범위가 선택 곡선 구간 끝을 넘습니다.')
        cuts=[start,*[s for s in stations[1:-1] if start+1e-10<s<end-1e-10],end]
        rows=[at_station(points,miters,stations,s) for s in cuts]
        polygon=[_offset(row,near,sign) for row in rows]+[_offset(row,near+depth,sign) for row in reversed(rows)]
        center=at_station(points,miters,stations,(start+end)/2);front=_offset(center,near,sign)
        n=center[1];length=math.hypot(*n)
        if length<=1e-12:raise ValueError('곡선 전면의 진입 법선이 퇴화했습니다.')
        n=[sign*v/length for v in n];angle=math.radians(entry_angle)
        direction=[-n[0]*math.cos(angle)+n[1]*math.sin(angle),-n[1]*math.cos(angle)-n[0]*math.sin(angle)]
        try:target=_ray_edge(front,direction,points,miters,edge,sign)
        except ValueError as exc:target=list(front);reasons.append(str(exc))
        try:validate_polygon(polygon)
        except ValueError as exc:reasons.append(str(exc))
        result.append({'segment':index+1,'slot':slot+1,'polygon':polygon,'span':[start,end],
                       'entry':{'front':front,'road_edge':target,'direction':direction},'reasons':reasons})
    return result
