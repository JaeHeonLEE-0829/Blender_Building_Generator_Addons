"""A derived connector top, clipped to captured soil and existing paving.

All original site/yard tops take priority. No terrain or captured yard triangle
is moved. The caller closes/joins this top through the existing site mesher.
"""
from building_creator.core.ground_surface import clip_halfplane,polygon_area,mesh_height
from building_creator.core.regions import area,triangles


def bounds(poly):return [min(p[k] for p in poly) for k in (0,1)]+[max(p[k] for p in poly) for k in (0,1)]


def intersects(a,b):return a[0]<=b[2] and a[2]>=b[0] and a[1]<=b[3] and a[3]>=b[1]


def subtract(poly,cutter):
    """Disjoint convex pieces of poly outside one CCW convex cutter."""
    if not intersects(bounds(poly),bounds(cutter)):return [poly]
    if area(cutter)<0:cutter=list(reversed(cutter))
    pieces=[];inside=poly
    for a,b in zip(cutter,cutter[1:]+cutter[:1]):
        outside=clip_halfplane(inside,a,b,False)
        if polygon_area(outside)>1e-10:pieces.append(outside)
        inside=clip_halfplane(inside,a,b)
        if polygon_area(inside)<=1e-10:break
    return pieces


def top_mesh(route,surface,existing,*,yard_polygon):
    """No duplicate top areas, with exact existing-site boundary elevations.

    Surface is the explicit captured actual ground. The original site top is
    canonical plan geometry, independently checked against its native upload
    by the caller. It is a join constraint, not permission to replace a floor.
    """
    base=existing['vertices'];base_triangles=[];edges={}
    for f in existing['faces']:
        base_triangles.extend([[f[0],f[i],f[i+1]] for i in range(1,len(f)-1)])
        for a,b in zip(f,f[1:]+f[:1]):edges.setdefault(tuple(sorted((a,b))),[]).append((a,b))
    base_mesh={'vertices':base,'triangles':base_triangles}
    boundary=[(base[a],base[b]) for values in edges.values() if len(values)==1 for a,b in values]
    yard_surface=route['yard_surface'];yard_mesh={'vertices':[p for t in yard_surface for p in t],'triangles':[[i,i+1,i+2] for i in range(0,len(yard_surface)*3,3)]}
    from building_creator.core.environment import segment_distance
    def boundary_sample(p,segments,mesh):
        choices=[(segment_distance(*p[:2],a,b),i,a,b) for i,(a,b) in enumerate(segments)];(distance,t),_,a,b=min(choices,key=lambda item:(item[0][0],item[1]));q=[a[k]+t*(b[k]-a[k]) for k in (0,1)]
        return distance,mesh_height(mesh,*q)
    def joined_height(p):
        # New paving connects the two explicitly selected, immutable floor
        # boundaries. Following a low soil vertex immediately beside the old
        # raised plate creates a cliff. Keep both old floors fixed instead;
        # native foundation and full triangle grade checks remain mandatory.
        ds,zs=boundary_sample(p,boundary,base_mesh);dy,zy=boundary_sample(p,list(zip(yard_polygon,yard_polygon[1:]+yard_polygon[:1])),yard_mesh);zy+=.025
        if ds+dy==0:
            if abs(zs-zy)>1e-7:raise ValueError('선택 진입판·마당의 기존 공유 경계 높이가 다릅니다.')
            return zs
        return (dy*zs+ds*zy)/(ds+dy)
    excluded=[list(t) for t in triangles(yard_polygon)]
    # Existing top faces can contain partial-edge vertices. Triangulate their
    # XY polygons explicitly rather than assuming every saved face is convex.
    for f in existing['faces']:excluded.extend(triangles([base[i][:2] for i in f]))
    accepted=[];cutters=list(excluded)
    for segment in route['segments']:
        poly=segment['paving_polygon'];pieces=[poly]
        for cutter in cutters:
            pieces=[piece for original in pieces for piece in subtract(original,cutter)]
            if not pieces:break
        accepted.extend(pieces);cutters.append(poly)
    if not accepted:raise ValueError('서비스 연결에 새로 실현할 명시 포장 영역이 없습니다. 중복 생성하지 않습니다.')
    indexed=[(bounds(triangle),triangle) for triangle in surface];vertices=[];faces=[];total=0.
    for polygon in accepted:
        expected=polygon_area(polygon);covered=0.;box=bounds(polygon)
        for triangle_box,triangle in indexed:
            if not intersects(box,triangle_box):continue
            if area(triangle)<=0:raise ValueError('서비스 포장의 실측 지면 삼각형 방향이 잘못됐습니다.')
            piece=[list(p) for p in triangle]
            for a,b in zip(polygon,polygon[1:]+polygon[:1]):
                piece=clip_halfplane(piece,a,b)
                if polygon_area(piece)<=1e-12:break
            amount=polygon_area(piece)
            if amount<=1e-12:continue
            covered+=amount
        if abs(covered-expected)>1e-7:raise ValueError('서비스 연결 아래의 실제 지면 범위 밖·빈 공간·중복 층을 보존할 수 없습니다.')
        # Soil triangles prove support coverage; they are not the height
        # authority of this bridge between two fixed paved floors. Clipping a
        # nonlinear join into every tiny soil fragment creates sliver planes.
        # Realize the actual paving outline instead, retaining each captured
        # yard boundary grade station as an explicit edge vertex.
        face=[];yard_points=[p for triangle in yard_surface for p in triangle]
        for a,b in zip(polygon,polygon[1:]+polygon[:1]):
            length2=sum((b[k]-a[k])**2 for k in (0,1))
            if length2==0:continue
            stations=[(0.,list(a))]
            for p in yard_points:
                t=sum((p[k]-a[k])*(b[k]-a[k]) for k in (0,1))/length2
                if not 0<t<1:continue
                q=[a[k]+t*(b[k]-a[k]) for k in (0,1)]
                if sum((p[k]-q[k])**2 for k in (0,1))<=1e-14:stations.append((t,list(p[:2])))
            seen=set()
            for _,p in sorted(stations,key=lambda v:v[0]):
                key=tuple(p[:2])
                if key in seen:continue
                seen.add(key);face.append(len(vertices));vertices.append([p[0],p[1],0.])
        faces.append(face)
        total+=covered
    # Internal clipping cuts are not height constraints. Form the actual
    # exterior loops before assigning the join heights; otherwise a harmless
    # shared cut can become an almost-collinear nonplanar triangle on upload.
    from building_creator.generators.access import connected,native_top
    arranged=connected({'vertices':[],'faces':[]},{'vertices':vertices,'faces':faces},1.)
    points=arranged['vertices'];top=[f for f in arranged['faces'] if all(points[i][2]==0 for i in f)];edge_faces={}
    for f in top:
        for a,b in zip(f,f[1:]+f[:1]):edge_faces.setdefault(tuple(sorted((a,b))),[]).append((a,b))
    outgoing={}
    for values in edge_faces.values():
        if len(values)!=1:continue
        a,b=values[0]
        if a in outgoing:raise ValueError('서비스 연결 외곽의 복잡한 점접촉을 안전하게 단순화할 수 없습니다.')
        outgoing[a]=b
    vertices=[];faces=[]
    while outgoing:
        first=min(outgoing);at=first;ring=[]
        while True:
            ring.append(points[at]);after=outgoing.pop(at,None)
            if after is None:raise ValueError('서비스 연결 포장의 외곽이 끊어졌습니다.')
            at=after
            if at==first:break
        if area(ring)<=0:raise ValueError('서비스 포장 내부 구멍의 복잡한 접합은 명시적인 추가 대응이 필요합니다.')
        start=len(vertices);vertices.extend([[p[0],p[1],joined_height(p)] for p in ring]);faces.append(list(range(start,len(vertices))))
    vertices,faces=native_top(vertices,faces,quantize=False)
    return {'vertices':vertices,'faces':faces,'material':'sidewalk','added_area':total}
