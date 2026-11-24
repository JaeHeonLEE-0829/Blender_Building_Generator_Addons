"""Continuous design-vehicle turning and loading space within an existing yard.

The yard remains the only support/area authority. A reserved full disk is a
conservative envelope of every rigid-body pose on the rear-axle turning circle;
the polygonal display is never used to accept an obstacle or undersized yard.
"""
import math
from building_creator.assets.industrial_vehicle import resolve
from building_creator.core.environment import segment_distance,polygon_distance
from building_creator.core.parcels import contains_polygon
from building_creator.core.regions import overlap

KEY='org.buildingcreator.industrial_clearance'
VERSION='1.0.0'
ENVIRONMENT_VERSION='1.43.0'


def finite(value,label,minimum=None):
    if type(value) not in (int,float) or not math.isfinite(value) or minimum is not None and value<minimum:raise ValueError(label+'은 유한한 '+str(minimum)+' 이상 값이어야 합니다.')
    return value


def xy(value,label):
    if not isinstance(value,(list,tuple)) or len(value)!=2:raise ValueError(label+'을 명시적인 XY로 선택하세요.')
    return [finite(v,label) for v in value]


def rectangle(center,length,width,yaw):
    c,s=math.cos(yaw),math.sin(yaw)
    return [[center[0]+c*x-s*y,center[1]+s*x+c*y] for x,y in ((-length/2,-width/2),(length/2,-width/2),(length/2,width/2),(-length/2,width/2))]


def zones(value):
    if not isinstance(value,dict) or value.get('version')!=VERSION:raise ValueError('미지원 공단 운용 공간 기록은 읽기 전용으로 보존합니다.')
    if not isinstance(value.get('asset_binding'),dict) or not value['asset_binding']:raise ValueError('운용 공간의 명시적인 차량 Asset 바인딩이 없습니다. 기본 자산으로 대체하지 않습니다.')
    asset=resolve(value.get('vehicle_kind'),value.get('asset_binding'));vehicle=asset['vehicle'];clearance=asset['clearance'][0]
    center=xy(value.get('turn_center'),'회차 중심');loading=xy(value.get('loading_center'),'하역 중심')
    radius=finite(value.get('turn_radius'),'후륜 축 회전 반경',vehicle['min_rear_axle_turn_radius']);length=finite(value.get('loading_length'),'하역 길이',clearance['dimensions'][0]);width=finite(value.get('loading_width'),'하역 폭',clearance['dimensions'][1]);yaw=finite(value.get('loading_yaw'),'하역 방향')
    cx=clearance['transform']['position'][0];half_long=clearance['dimensions'][0]/2;half_width=clearance['dimensions'][1]/2
    # Exact continuous maximum over the rigid rectangular clearance envelope.
    outer=math.hypot(radius+half_width,max(abs(cx-half_long),abs(cx+half_long)))
    return {'turn_center':center,'rear_axle_radius':radius,'outer_radius':outer,'loading_polygon':rectangle(loading,length,width,yaw),'height':clearance['dimensions'][2],'asset':asset}


def circle_hits_polygon(center,radius,poly):
    return polygon_distance(*center,poly)<=0 or any(segment_distance(*center,a,b)[0]<=radius for a,b in zip(poly,poly[1:]+poly[:1]))


def validate_yard(yard,value):
    result=zones(value);center=result['turn_center'];radius=result['outer_radius'];poly=yard['polygon'];identity=yard['yard_id']
    if polygon_distance(*center,poly)>=0 or min(segment_distance(*center,a,b)[0] for a,b in zip(poly,poly[1:]+poly[:1]))<radius:raise ValueError('실제 차량 전체 회전·측면 여유 원이 선택 마당을 벗어납니다. 반경·차량·마당을 자동 축소하지 않습니다: '+identity)
    if not contains_polygon(poly,result['loading_polygon']):raise ValueError('실제 차량 하역·정비 여유가 선택 마당 범위 밖입니다: '+identity)
    if circle_hits_polygon(center,radius,result['loading_polygon']):raise ValueError('회차 예약 공간과 동시 하역 공간이 겹칩니다: '+identity)
    for triangle in yard['surface']:
        a,b,c=triangle;normal=[(b[1]-a[1])*(c[2]-a[2])-(b[2]-a[2])*(c[1]-a[1]),(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2]),(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])]
        if normal[2]<=0 or math.hypot(*normal[:2])/normal[2]>.05:raise ValueError('지원 서비스 차량 회차·하역은 마당의 실제 모든 표면 경사5% 이하에서만 처리합니다: '+identity)
    return result


def hits(result,polygon):
    return circle_hits_polygon(result['turn_center'],result['outer_radius'],polygon) or overlap(result['loading_polygon'],polygon)>0


def references(data,parcel,value):
    """Existing site/gate/frontage identities only; no inferred truck route."""
    from building_creator.core.road_frontage import KEY as FRONTAGE,resolve as resolve_frontage
    from building_creator.core.fences import layout,access
    site_id=value.get('site_id');site=data.get('sites',{}).get(site_id);gate_id=value.get('gate_id')
    matches=[(fid,f) for fid,f in data.get('fences',{}).items() if f.get('gate',{}).get('gate_id')==gate_id]
    if site is None or len(matches)!=1:raise ValueError('기존 서비스 대지와 대문 ID를 명시적으로 선택하세요. 가까운 출입구로 대체하지 않습니다: '+str(site_id)+' / '+str(gate_id))
    fence_id,fence=matches[0];pid=fence.get('parcel_id');p=data.get('parcels',{}).get(pid);gate=fence['gate']
    if p!=parcel or site.get('parcel_id')!=pid or gate['site_id']!=site_id or not site.get('placement_id'):raise ValueError('운용 마당·필지·점유 대지·대문 연결이 다릅니다: '+fence_id+' / '+str(site_id))
    fields=('ground_id','region_id','owner_id','frame_id')
    if any(parcel.get(k)!=fence.get(k) for k in fields) or any(parcel.get(k)!=site.get(k) for k in fields if k!='region_id'):raise ValueError('서비스 대상의 지면·구역·소유자·프레임을 유지하세요: '+fence_id)
    if data['regions'][parcel['region_id']]['kind']!='INDUSTRIAL':raise ValueError('이 서비스 운용 규칙은 기존 공단 구역에서만 지원합니다: '+parcel['region_id'])
    front=parcel.get('extensions',{}).get(FRONTAGE)
    if front is None:raise ValueError('서비스 대문의 명시적 기존 도로 전면이 없습니다: '+str(gate_id))
    resolve_frontage(data['roads'].get(front['road_id']),front)
    parts=layout(data,fence);access(data,fence,parts);part=next(p for p in parts if p['role'] in ('SWING','SLIDE'))
    from building_creator.core.fence_assets import KEY as FENCE_ASSETS
    if part['part_id'] in fence.get('extensions',{}).get(FENCE_ASSETS,{}).get('panels',{}):raise ValueError('사용자 대문의 차량 전체 작동 여유는 아직 명시적 매핑이 필요합니다: '+str(gate_id)+' / '+part['part_id'])
    from building_creator.assets.fence_kits import resolve as gate_asset
    asset=gate_asset(part['kit'],part['role'],part['length'],part['height']);required=zones(value)['asset']['clearance'][0]['dimensions'][1]
    passing=next(c for c in asset['clearance'] if c['purpose']=='ACCESS')
    if passing['dimensions'][0]<required:raise ValueError('명시한 차량의 측면 여유를 포함한 대문 통과 폭이 부족합니다: '+str(gate_id))
    return site_id,site,fence_id,fence,part


def validate_document(document):
    from building_creator.core.yards import patches
    from building_creator.core.frames import point
    from building_creator.core.facilities import areas
    from building_creator.core.vegetation import rows,plant_radius
    from building_creator.core.parcels import root
    from building_creator.core.utility_connections import layout as wires,segment_distance as segment_distance_3d
    data=document.data
    for pid,parcel in data.get('parcels',{}).items():
        for yard in patches(parcel.get('yard')):
            value=yard.get('extensions',{}).get(KEY)
            if value is None:continue
            result=validate_yard(yard,value)
            if document._local:continue
            references(data,parcel,value);frame=data['frames'][parcel['frame_id']];gid=root(data,parcel['ground_id']);identity=yard['yard_id']
            levels=[p[2] for triangle in yard['surface'] for p in triangle];low=min(levels)+.025;high=max(levels)+.025+result['height']
            for fid,item in data.get('facilities',{}).items():
                if root(data,item['ground_id'])!=gid:continue
                other=data['frames'][item['frame_id']]
                if any(hits(result,[point(frame,point(other,p),inverse=True)[:2] for p in polygon]) for polygon in areas(item)):raise ValueError('회차·하역 예약 공간이 기존 시설/정비 여유와 충돌합니다: '+identity+' / '+fid)
            for plant_gid,settings in data.get('vegetation',{}).items():
                if root(data,plant_gid)!=gid:continue
                other=data['frames'][settings['frame_id']]
                for kind,row in rows(settings):
                    p=point(frame,point(other,row[:3]),inverse=True);radius=plant_radius(kind,row[3])
                    if math.dist(p[:2],result['turn_center'])<=radius+result['outer_radius'] or polygon_distance(*p[:2],result['loading_polygon'])<=radius:raise ValueError('회차·하역 예약 공간이 기존 식생과 충돌합니다. 자동 제거하지 않습니다: '+identity+' / '+str(row[6] if len(row)>6 else row[:3]))
            for span_id,span in data.get('utility_spans',{}).items():
                for curve in wires(data,span):
                    points=[point(frame,point(curve['frame'],p),inverse=True) for p in curve['points']];radius=curve['asset']['radius']
                    for a,b in zip(points,points[1:]):
                        if max(a[2],b[2])+radius<low or min(a[2],b[2])-radius>high:continue
                        circle=segment_distance(*result['turn_center'],a,b)[0]<=result['outer_radius']+radius;poly=result['loading_polygon']
                        loading=polygon_distance(*a[:2],poly)<=radius or polygon_distance(*b[:2],poly)<=radius or any(segment_distance_3d([*a[:2],0],[*b[:2],0],[*x,0],[*y,0])<=radius for x,y in zip(poly,poly[1:]+poly[:1]))
                        if circle or loading:raise ValueError('회차·하역의 실제 차량 상부 여유가 전선과 충돌합니다: '+identity+' / '+span_id+' / '+curve['wire_id'])
    from building_creator.core.industrial_service import validate_document as validate_service_connections
    validate_service_connections(document)


def markings(yard,value):
    """Display paint clipped to every captured triangle, preserving breakpoints."""
    from building_creator.core.ground_surface import clip_halfplane,polygon_area
    from building_creator.core.regions import triangles
    result=validate_yard(yard,value);center=result['turn_center'];radius=result['outer_radius'];bands=[]
    for i in range(128):
        angles=[2*math.pi*i/128,2*math.pi*(i+1)/128]
        at=lambda angle,r:[center[0]+r*math.cos(angle),center[1]+r*math.sin(angle)]
        bands.append([at(angles[0],radius-.1),at(angles[0],radius),at(angles[1],radius),at(angles[1],radius-.1)])
    outer=result['loading_polygon'];cx=sum(p[0] for p in outer)/4;cy=sum(p[1] for p in outer)/4;yaw=value['loading_yaw'];inner=rectangle([cx,cy],value['loading_length']-.2,value['loading_width']-.2,yaw)
    for i in range(4):bands.append([inner[i],outer[i],outer[(i+1)%4],inner[(i+1)%4]])
    vertices=[];faces=[]
    for band in bands:
        for triangle in yard['surface']:
            piece=[list(p) for p in triangle]
            for a,b in zip(band,band[1:]+band[:1]):piece=clip_halfplane(piece,a,b)
            if polygon_area(piece)<=1e-12:continue
            for i in range(1,len(piece)-1):
                start=len(vertices);vertices.extend([[p[0],p[1],p[2]+.028] for p in (piece[0],piece[i],piece[i+1])]);faces.append([start,start+1,start+2])
    return {'vertices':vertices,'faces':faces,'outer_radius':radius,'height':result['height']}
