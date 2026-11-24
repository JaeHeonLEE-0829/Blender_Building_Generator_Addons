"""A non-overlapping exterior landing joined to an unchanged internal ramp."""
import math
from building_creator.core.ground_surface import clip_halfplane,polygon_area,mesh_height
from building_creator.core.regions import area


def native_top(vertices,faces,*,quantize=True):
    """Triangulate the actual float32 top, preserving partial-edge vertices.

    A polygon's reversed bottom fan can create tiny upward triangles when its
    nearly collinear coordinates round on upload. Exact integer orientation of
    the representable XY values gives matching top/bottom triangles instead.
    No physical support test, geometry margin or height tolerance is changed.
    """
    from array import array
    if quantize:
        raw=array('f',[v for p in vertices for v in p]);rounded=[tuple(raw[i:i+3]) for i in range(0,len(raw),3)]
    else:rounded=[tuple(float(v) for v in p) for p in vertices]
    lookup={};points=[];mapping={}
    for i,p in enumerate(rounded):
        if p not in lookup:lookup[p]=len(points);points.append(list(p))
        mapping[i]=lookup[p]
    denominator=max(v.as_integer_ratio()[1] for p in points for v in p[:2]);xy=[tuple(v.as_integer_ratio()[0]*(denominator//v.as_integer_ratio()[1]) for v in p[:2]) for p in points]
    def cross(a,b,c):return (xy[b][0]-xy[a][0])*(xy[c][1]-xy[a][1])-(xy[b][1]-xy[a][1])*(xy[c][0]-xy[a][0])
    def rings(face):
        clean=[]
        for v in face:
            if not clean or v!=clean[-1]:clean.append(v)
        if len(clean)>1 and clean[0]==clean[-1]:clean.pop()
        seen={}
        for j,v in enumerate(clean):
            if v in seen:
                i=seen[v];yield from rings(clean[i:j]);yield from rings(clean[:i]+clean[j:]);return
            seen[v]=j
        if len(clean)>=3:yield clean
    result=[]
    for face in faces:
        for ring in rings([mapping[v] for v in face]):
            signed=sum(xy[a][0]*xy[b][1]-xy[b][0]*xy[a][1] for a,b in zip(ring,ring[1:]+ring[:1]))
            if signed==0:continue  # Exactly zero physical area, not an epsilon.
            order=ring if signed>0 else list(reversed(ring))
            while len(order)>3:
                best=None
                for i,b in enumerate(order):
                    a,c=order[i-1],order[(i+1)%len(order)]
                    signed_cross=cross(a,b,c)
                    if signed_cross<=0:continue
                    if any(cross(a,b,k)>=0 and cross(b,c,k)>=0 and cross(c,a,k)>=0 for k in order if k not in (a,b,c)):continue
                    length2=sum((xy[x][k]-xy[y][k])**2 for x,y in ((a,b),(b,c),(c,a)) for k in (0,1))
                    # Keep every physical boundary point. Prefer a wide ear
                    # over an almost-collinear fan sliver, using exact ratio
                    # comparisons rather than a geometric epsilon.
                    if best is None or signed_cross*best[1]>best[0]*length2:best=(signed_cross,length2,i,a,b,c)
                if best is None:raise ValueError('실제 float32 서비스 상면의 교차·높이 중복·퇴화 접합을 안전하게 삼각분할할 수 없습니다.')
                _,_,i,a,b,c=best;result.append([a,b,c]);order=order[:i]+order[i+1:]
            if cross(*order)<=0:raise ValueError('실제 서비스 상면의 마지막 삼각형이 퇴화·반전됐습니다.')
            result.append(order)
    return points,result

def connected(internal,exterior,thickness,*,native_triangles=False):
    """Planar arrangement of top polygons, then one closed boundary extrusion.

    A short connector must never move the old ramp's miter or invert a quad.
    Subtract the internal footprint from the connector, preserve internal top
    points and match its elevation on the shared boundary. No coplanar caps or
    side walls are retained inside the union.
    """
    base=internal['vertices'];triangles=[]
    for f in internal['faces']:
        triangles.extend([[f[0],f[i],f[i+1]] for i in range(1,len(f)-1)])
    mesh={'vertices':base,'triangles':triangles}
    cutters=[[base[i][:2] for i in t] for t in triangles]
    polygons=[[list(base[i]) for i in f] for f in internal['faces']]
    for face in exterior['faces']:
        pieces=[[list(exterior['vertices'][i]) for i in face]]
        for tri in cutters:
            if area(tri)<0:tri=list(reversed(tri))
            after=[]
            for piece in pieces:
                original=piece;outside_pieces=[]
                for a,b in zip(tri,tri[1:]+tri[:1]):
                    outside=clip_halfplane(piece,a,b,False)
                    if polygon_area(outside)>1e-10:outside_pieces.append(outside)
                    piece=clip_halfplane(piece,a,b)
                    if polygon_area(piece)<=1e-10:break
                # For the new service mode retain the unchanged polygon when
                # no finite intersection was removed. Infinite cutter lines
                # must not introduce artificial slivers in unrelated paving.
                after.extend(([original] if polygon_area(piece)<=1e-10 else outside_pieces) if native_triangles else outside_pieces)
            pieces=after
            if not pieces:break
        for piece in pieces:
            for p in piece:
                try:p[2]=mesh_height(mesh,*p[:2])
                except ValueError:pass
            polygons.append(piece)
    vertices=[];lookup={}
    def index(p):
        key=tuple(round(v,9) for v in p)
        if key not in lookup:lookup[key]=len(vertices);vertices.append(list(p))
        return lookup[key]
    for poly in polygons:
        for p in poly:index(p)
    # Split shared partial edges at every geometric intersection. Side boundary
    # cancellation then uses full matching edges rather than a T junction.
    points=list(vertices);faces=[]
    for poly in polygons:
        face=[]
        if area(poly)<0:poly=list(reversed(poly))
        for a,b in zip(poly,poly[1:]+poly[:1]):
            v=[b[i]-a[i] for i in range(3)];length2=sum(x*x for x in v);split=[]
            if length2<1e-18:continue
            for p in points:
                t=sum((p[i]-a[i])*v[i] for i in range(3))/length2
                if -1e-8<=t<1-1e-8 and math.dist(p,[a[i]+t*v[i] for i in range(3)])<1e-7:split.append((max(0,t),index(p)))
            for _,key in sorted(set(split)):
                if not face or key!=face[-1]:face.append(key)
        if len(face)>=3:faces.append(face)
    if native_triangles:vertices,faces=native_top(vertices,faces)
    edges={}
    for f in faces:
        for a,b in zip(f,f[1:]+f[:1]):edges.setdefault(tuple(sorted((a,b))),[]).append((a,b))
    if any(len(v)>2 for v in edges.values()):raise ValueError('진입 연결 표면이 중복됩니다. 복잡한 연결을 명시적으로 단순화하세요.')
    if thickness:
        # A clipped connector can meet another top island at one point only
        # (for example beside an unchanged yard). Welding both vertical shells
        # there produces a four-face vertical edge. Keep exact coordinates but
        # split the distinct face fans; do not bridge/expand either footprint.
        incident={};edge_faces={}
        for fi,f in enumerate(faces):
            for v in f:incident.setdefault(v,set()).add(fi)
            for a,b in zip(f,f[1:]+f[:1]):edge_faces.setdefault(tuple(sorted((a,b))),[]).append(fi)
        adjacency={v:{fi:set() for fi in fs} for v,fs in incident.items()}
        for (a,b),fs in edge_faces.items():
            if len(fs)==2:
                for v in (a,b):adjacency[v][fs[0]].add(fs[1]);adjacency[v][fs[1]].add(fs[0])
        for v,fs in incident.items():
            remaining=set(fs);first=True
            while remaining:
                pending=[min(remaining)];group=set()
                while pending:
                    fi=pending.pop()
                    if fi in group:continue
                    group.add(fi);pending.extend(adjacency[v][fi]-group)
                remaining-=group
                if first:first=False;continue
                replacement=len(vertices);vertices.append(list(vertices[v]))
                for fi in group:faces[fi]=[replacement if key==v else key for key in faces[fi]]
        edges={}
        for f in faces:
            for a,b in zip(f,f[1:]+f[:1]):edges.setdefault(tuple(sorted((a,b))),[]).append((a,b))
        n=len(vertices);vertices.extend([[x,y,z-thickness] for x,y,z in vertices[:]])
        tops=list(faces);faces.extend([[i+n for i in reversed(f)] for f in tops])
        faces.extend([a,b,b+n,a+n] for values in edges.values() if len(values)==1 for a,b in values)
    return {'vertices':vertices,'faces':faces,'material':'sidewalk'}
