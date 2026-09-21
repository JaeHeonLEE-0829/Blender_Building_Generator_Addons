"""Simple polygon validation and inward parallel-edge setbacks in meters."""
import math


def validate_polygon(points):
    if len(points)<3 or len(points)>4096 or any(len(p)!=2 or not all(math.isfinite(v) for v in p) for p in points):
        raise ValueError('Footprint requires 3..4096 finite 2D points')
    points=[list(p) for p in points]
    n=len(points)
    def cross(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    for i in range(n):
        if math.dist(points[i],points[(i+1)%n])<1e-6:
            raise ValueError('Duplicate footprint vertices')
        for j in range(i+1,n):
            if j in ((i+1)%n,(i-1)%n):
                continue
            a,b,c,d=points[i],points[(i+1)%n],points[j],points[(j+1)%n]
            if cross(a,b,c)*cross(a,b,d)<=0 and cross(c,d,a)*cross(c,d,b)<=0:
                if max(min(a[0],b[0]),min(c[0],d[0]))<=min(max(a[0],b[0]),max(c[0],d[0])) and \
                   max(min(a[1],b[1]),min(c[1],d[1]))<=min(max(a[1],b[1]),max(c[1],d[1])):
                    raise ValueError('Self-intersecting footprint')
    area=sum(points[i][0]*points[(i+1)%n][1]-points[(i+1)%n][0]*points[i][1] for i in range(n))/2
    if abs(area)<1e-6:
        raise ValueError('Degenerate footprint')
    return points if area>0 else list(reversed(points))


def setback(points,distance):
    points=validate_polygon(points)
    if not math.isfinite(distance) or distance<0:
        raise ValueError('Setback must be nonnegative')
    if distance==0:
        return points
    lines=[]
    for a,b in zip(points,points[1:]+points[:1]):
        dx,dy=b[0]-a[0],b[1]-a[1]; length=math.hypot(dx,dy)
        normal=(-dy/length,dx/length)
        lines.append(([a[0]+distance*normal[0],a[1]+distance*normal[1]],(dx,dy)))
    result=[]
    for i,(b,v) in enumerate(lines):
        a,u=lines[i-1]; determinant=u[0]*v[1]-u[1]*v[0]
        if abs(determinant)<1e-10:
            result.append(b); continue
        t=((b[0]-a[0])*v[1]-(b[1]-a[1])*v[0])/determinant
        result.append([a[0]+t*u[0],a[1]+t*u[1]])
    for i,(a,b) in enumerate(zip(result,result[1:]+result[:1])):
        original_a,original_b=points[i],points[(i+1)%len(points)]
        if sum((b[j]-a[j])*(original_b[j]-original_a[j]) for j in (0,1))<=0:
            raise ValueError('Setback collapses or reverses a footprint edge')
    result=validate_polygon(result)
    if any(math.dist(a,b)<1e-3 for a,b in zip(result,result[1:]+result[:1])):
        raise ValueError('Setback collapses footprint')
    return result


def archetype(kind,width,depth):
    w,d=width/2,depth/2
    shapes={'RECTANGLE':[[-w,-d],[w,-d],[w,d],[-w,d]],
            'L':[[-w,-d],[w,-d],[w,0],[0,0],[0,d],[-w,d]],
            'U':[[-w,-d],[w,-d],[w,d],[w/3,d],[w/3,0],[-w/3,0],[-w/3,d],[-w,d]],
            'T':[[-w,-d],[w,-d],[w,-d/3],[w/3,-d/3],[w/3,d],[-w/3,d],[-w/3,-d/3],[-w,-d/3]]}
    if kind not in shapes:
        raise ValueError('Unknown footprint archetype; supply site.polygon for custom shapes')
    return shapes[kind]
