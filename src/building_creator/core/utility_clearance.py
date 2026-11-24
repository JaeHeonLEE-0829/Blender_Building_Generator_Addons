"""Exact finite-segment/triangle distances and projected clearance regions.

Native conductors are32segment POLY curves. Every segment and join is covered;
terrain extrema are clipped triangle vertices, not a coarser point grid.
"""
import math
from building_creator.core.utility_connections import segment_distance
from building_creator.core.ground_surface import clip_halfplane,polygon_area

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return [x-y for x,y in zip(a,b)]
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]

def point_segment_distance(p,a,b):
    ab=sub(b,a);length=dot(ab,ab);t=max(0,min(1,dot(sub(p,a),ab)/length)) if length else 0
    return math.dist(p,[a[k]+t*ab[k] for k in range(3)])

def point_triangle_distance(p,a,b,c):
    ab,ac,ap=sub(b,a),sub(c,a),sub(p,a);n=cross(ab,ac)
    if dot(n,n)<=1e-24:return min(point_segment_distance(p,a,b),point_segment_distance(p,b,c),point_segment_distance(p,c,a))
    d1,d2=dot(ab,ap),dot(ac,ap)
    if d1<=0 and d2<=0:return math.dist(p,a)
    bp=sub(p,b);d3,d4=dot(ab,bp),dot(ac,bp)
    if d3>=0 and d4<=d3:return math.dist(p,b)
    vc=d1*d4-d3*d2
    if vc<=0 and d1>=0 and d3<=0:
        t=d1/(d1-d3);return math.dist(p,[a[k]+t*ab[k] for k in range(3)])
    cp=sub(p,c);d5,d6=dot(ab,cp),dot(ac,cp)
    if d6>=0 and d5<=d6:return math.dist(p,c)
    vb=d5*d2-d1*d6
    if vb<=0 and d2>=0 and d6<=0:
        t=d2/(d2-d6);return math.dist(p,[a[k]+t*ac[k] for k in range(3)])
    va=d3*d6-d5*d4
    if va<=0 and d4-d3>=0 and d5-d6>=0:
        t=(d4-d3)/((d4-d3)+(d5-d6));return math.dist(p,[b[k]+t*(c[k]-b[k]) for k in range(3)])
    return abs(dot(ap,n))/math.sqrt(dot(n,n))

def segment_triangle_distance(start,end,a,b,c):
    ab,ac=sub(b,a),sub(c,a);n=cross(ab,ac);direction=sub(end,start);den=dot(n,direction)
    if abs(den)>1e-20:
        t=dot(n,sub(a,start))/den
        if 0<=t<=1:
            p=[start[k]+t*direction[k] for k in range(3)];v=sub(p,a);aa,bb,cc=dot(ab,ab),dot(ab,ac),dot(ac,ac);div=aa*cc-bb*bb
            if div>1e-24:
                u=(cc*dot(v,ab)-bb*dot(v,ac))/div;w=(aa*dot(v,ac)-bb*dot(v,ab))/div
                if u>=0 and w>=0 and u+w<=1:return 0.
    distances=[point_triangle_distance(start,a,b,c),point_triangle_distance(end,a,b,c)]
    for p,q in ((a,b),(b,c),(c,a)):
        if math.dist(p,q)>1e-10:distances.append(segment_distance(start,end,p,q))
        else:distances.append(point_segment_distance(p,start,end))
    return min(distances)

def closed_oriented(faces):
    """Closed two-manifold triangle soup, including separate closed parts."""
    edges={}
    for face in faces:
        for a,b in zip(face,face[1:]+face[:1]):edges.setdefault(tuple(sorted((a,b))),[]).append(1 if a<b else -1)
    return bool(edges) and all(len(v)==2 and sum(v)==0 for v in edges.values())

def volume_contains(p,triangles):
    """Solid angle of a closed oriented mesh, independent of global winding."""
    angle=0.
    for tri in triangles:
        a,b,c=[sub(v,p) for v in tri];la,lb,lc=[math.sqrt(dot(v,v)) for v in (a,b,c)]
        if min(la,lb,lc)<=1e-12:return True
        angle+=2*math.atan2(dot(a,cross(b,c)),la*lb*lc+dot(a,b)*lc+dot(b,c)*la+dot(c,a)*lb)
    return abs(angle)>2*math.pi

def queries(points,radius):
    result=[]
    for a,b in zip(points,points[1:]):
        length=math.dist(a[:2],b[:2])
        if length<=1e-8:raise ValueError('수직·퇴화 전선의 투영 구간은 지원하지 않습니다.')
        nx,ny=-(b[1]-a[1])*radius/length,(b[0]-a[0])*radius/length
        result.append({'polygon':[[a[0]+nx,a[1]+ny],[a[0]-nx,a[1]-ny],[b[0]-nx,b[1]-ny],[b[0]+nx,b[1]+ny]],'start':list(a),'end':list(b)})
    for p in points:
        x,y=p[:2];result.append({'polygon':[[x-radius,y-radius],[x+radius,y-radius],[x+radius,y+radius],[x-radius,y+radius]],'start':list(p),'end':list(p)})
    return result

def line_height(query,p):
    a,b=query['start'],query['end'];ab=sub(b,a);square=ab[0]**2+ab[1]**2
    t=max(0,min(1,((p[0]-a[0])*ab[0]+(p[1]-a[1])*ab[1])/square)) if square else 0
    return a[2]+t*ab[2]

def clipped_points(polygon,triangles):
    """Every vertex of each exact triangle/convex region intersection."""
    if not polygon:
        for tri in triangles:
            piece=[list(p) for p in tri]
            if polygon_area(piece)>1e-12:
                yield from piece
        return
    px0=min(p[0] for p in polygon);px1=max(p[0] for p in polygon)
    py0=min(p[1] for p in polygon);py1=max(p[1] for p in polygon)
    edges=tuple(zip(polygon,polygon[1:]+polygon[:1]))
    for tri in triangles:
        if len(tri)==3:
            a0,b0,c0=tri
            if (max(a0[0],b0[0],c0[0])<px0 or min(a0[0],b0[0],c0[0])>px1 or
                    max(a0[1],b0[1],c0[1])<py0 or min(a0[1],b0[1],c0[1])>py1):
                continue
        else:
            tx0=min(p[0] for p in tri);tx1=max(p[0] for p in tri)
            ty0=min(p[1] for p in tri);ty1=max(p[1] for p in tri)
            if tx1<px0 or tx0>px1 or ty1<py0 or ty0>py1:
                continue
        piece=[list(p) for p in tri]
        for a,b in edges:
            piece=clip_halfplane(piece,a,b)
            if polygon_area(piece)<=1e-12:break
        if polygon_area(piece)>1e-12:
            yield from piece

def outside_joints(a,b,centers,radius=.12):
    """Exact subsegments outside explicitly identical host terminal joints."""
    delta=sub(b,a);square=dot(delta,delta);cuts={0.,1.}
    if square<=1e-20:raise ValueError('퇴화 전선 구간입니다.')
    for center in centers:
        v=sub(a,center);q=dot(v,delta);discriminant=q*q-square*(dot(v,v)-radius*radius)
        if discriminant>=0:
            root=math.sqrt(discriminant)
            cuts.update(t for t in ((-q-root)/square,(-q+root)/square) if 0<t<1)
    values=sorted(cuts)
    for lo,hi in zip(values,values[1:]):
        mid=[a[k]+(lo+hi)/2*delta[k] for k in range(3)]
        if all(math.dist(mid,c)>radius for c in centers):yield ([a[k]+lo*delta[k] for k in range(3)],[a[k]+hi*delta[k] for k in range(3)])
