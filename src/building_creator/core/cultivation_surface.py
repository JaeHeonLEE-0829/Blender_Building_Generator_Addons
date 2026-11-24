"""Derived polygon cultivation support. Existing terrain remains authoritative."""
import math
from building_creator.core.regions import area,triangles,validate_polygon
from building_creator.core.environment import bounds_of,intersects


def inset(polygon,distance):
    """Finite miter ring, rejected rather than repaired when it collapses."""
    sign=1 if area(polygon)>0 else -1;result=[]
    for i,p in enumerate(polygon):
        a=polygon[i-1];b=polygon[(i+1)%len(polygon)]
        u=[p[k]-a[k] for k in (0,1)];v=[b[k]-p[k] for k in (0,1)]
        lu=math.hypot(*u);lv=math.hypot(*v)
        q=[p[0]-sign*u[1]/lu*distance,p[1]+sign*u[0]/lu*distance]
        r=[p[0]-sign*v[1]/lv*distance,p[1]+sign*v[0]/lv*distance]
        den=u[0]*v[1]-u[1]*v[0]
        if abs(den)<=1e-12:result.append(q);continue
        t=((r[0]-q[0])*v[1]-(r[1]-q[1])*v[0])/den
        x=[q[k]+u[k]*t for k in (0,1)]
        if math.dist(x,p)>4*distance:raise ValueError('경작 둑의 예각 마이터가 폭4배를 넘습니다. 경계 점과 둑 폭을 명시적으로 수정하세요.')
        result.append(x)
    from building_creator.core.parcels import contains_polygon
    validate_polygon(result)
    if area(result)*area(polygon)<=0 or not contains_polygon(polygon,result):raise ValueError('경작 둑·식재 여유가 경계 밖이거나 안쪽 경계가 붕괴합니다.')
    rings=[[a,b,result[(i+1)%len(result)],result[i]] for i,(a,b) in enumerate(zip(polygon,polygon[1:]+polygon[:1]))]
    if abs(sum(abs(area(p)) for p in rings)-(abs(area(polygon))-abs(area(result))))>1e-7:raise ValueError('경작 둑의 접근 구간이 겹칩니다. 좁은 오목 경계와 둑 폭을 수정하세요.')
    return result


def support(document,parcel):
    """The same finite tile triangles as EnvironmentGenerator, in parcel frame."""
    from building_creator.generators.environment import tile_layout,tile_mesh
    d=document.data;gid=parcel['ground_id'];ground=d['grounds'][gid];fid=parcel.get('frame_id')
    if ground.get('frame_id')!=fid:raise ValueError('경작 필지와 지면의 좌표계가 다릅니다.')
    roads=d['roads']
    if d.get('frames'):
        from building_creator.core.road_connections import project as connected
        from building_creator.core.road_junctions import project as junctions
        roads=junctions({**d,'roads':connected(d)})
    groups=[[v for v in values if v['ground_id']==gid] for values in (d['sites'].values(),roads.values(),d['strokes'])]
    if any(v.get('frame_id')!=fid for values in groups for v in values):raise ValueError('다른 좌표계의 보호 대상이 있는 지면은 경작 추종을 차단합니다.')
    box=bounds_of(parcel['polygon']);result=[]
    for _,tile in tile_layout(ground):
        if not intersects(box,tile):continue
        mesh=tile_mesh(ground,tile,*groups)
        for face in mesh['faces']:
            if len(face)!=3:raise ValueError('경작 지형 추종에는 실제 삼각형 지면(surface_version2 이상)이 필요합니다.')
            tri=[mesh['vertices'][i] for i in face]
            if intersects(box,bounds_of(tri)):result.append(tri)
    return result


def pieces(polygon,surface):
    from building_creator.core.ground_surface import clip_halfplane,polygon_area
    for p in triangles(polygon):
        box=bounds_of(p)
        for tri in surface:
            if not intersects(box,bounds_of(tri)):continue
            piece=[list(v) for v in tri]
            for a,b in zip(p,p[1:]+p[:1]):piece=clip_halfplane(piece,a,b)
            if polygon_area(piece)>1e-10:yield piece


def height(surface,x,y):
    from building_creator.core.ground_surface import barycentric
    for tri in surface:
        if not (min(v[0] for v in tri)-1e-8<=x<=max(v[0] for v in tri)+1e-8 and min(v[1] for v in tri)-1e-8<=y<=max(v[1] for v in tri)+1e-8):continue
        weights=barycentric(x,y,*tri)
        if weights is not None:return sum(w*p[2] for w,p in zip(weights,tri))
    raise ValueError('경작 지지면이 비었거나 지정 지면 범위 밖입니다.')


def row_frame(parcel):
    """Pure parcel-local planting basis; legacy rows retain exact arithmetic."""
    from building_creator.core.cultivation import record,ROW_VERSION
    v=record(parcel);angle=v['row_yaw'] if v['version']==ROW_VERSION else 0.
    if not angle:return lambda p:list(p),lambda p:list(p)
    x0,y0,x1,y1=bounds_of(parcel['polygon']);x,y=(x0+x1)/2,(y0+y1)/2;c,s=math.cos(angle),math.sin(angle)
    def forward(p):
        dx,dy=p[0]-x,p[1]-y;return [x+c*dx-s*dy,y+s*dx+c*dy]
    def inverse(p):
        dx,dy=p[0]-x,p[1]-y;return [x+c*dx+s*dy,y-s*dx+c*dy]
    return inverse,forward


def planting(parcel):
    """ID-independent local grid. Every rejected boundary candidate is outside."""
    from building_creator.core.cultivation import record
    from building_creator.core.environment import polygon_distance
    v=record(parcel);inside=inset(parcel['polygon'],v['dike_width']+.3)
    to_row,from_row=row_frame(parcel);basis=[to_row(p) for p in inside]
    x0,y0,x1,y1=bounds_of(basis);result=[];rows=[]
    if math.ceil((x1-x0)/v['row_spacing'])*math.ceil((y1-y0)/v['plant_spacing'])>50000:raise ValueError('회전한 경작 격자 후보는50,000개 이하입니다. 품질을 낮춰 대체하지 않습니다.')
    for i in range(max(0,math.floor((x1-x0-.4)/v['row_spacing'])+1)):
        x=x0+.2+i*v['row_spacing'];used=[]
        for j in range(max(0,math.floor((y1-y0-.4)/v['plant_spacing'])+1)):
            y=y0+.2+j*v['plant_spacing']
            if polygon_distance(x,y,basis)<=-.18:used.append((i,j,*from_row((x,y))))
        if used:rows.append(x);result.extend(used)
    if not result:raise ValueError('경작 둑·출입 여유 안에 실제 작물 한 포기도 수용하지 못합니다. 치수를 줄여 대체하지 않습니다.')
    if len(result)>10000:raise ValueError('필지별 실제 작물은10,000개 이하입니다. 간격·경계를 명시적으로 수정하세요.')
    return inside,rows,result


def validate_support(document,parcel):
    from building_creator.core.ground_surface import polygon_area
    v=parcel['extensions']['org.buildingcreator.cultivation'];inset(parcel['polygon'],v['dike_width']);planting(parcel)
    surface=support(document,parcel);clipped=list(pieces(parcel['polygon'],surface))
    if abs(sum(polygon_area(p) for p in clipped)-abs(area(parcel['polygon'])))>1e-7:raise ValueError('경작 필지의 실제 지면에 빈 공간·중복 면이 있습니다.')
    for piece in clipped:
        for a,b,c in triangles(piece):
            u=[b[k]-a[k] for k in range(3)];w=[c[k]-a[k] for k in range(3)]
            n=(u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0])
            if n[2]<=1e-12 or math.hypot(n[0],n[1])/n[2]>.35:raise ValueError('경작 지형 추종의 실제 경사는35% 이하입니다. 평탄화·계단식으로 자동 대체하지 않습니다.')
    return surface
