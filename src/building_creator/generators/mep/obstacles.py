"""Exact solid checks inside broad bounds, for sloped and concave roof meshes."""
import math


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def _point_segment(p,a,b):
    edge=sub(b,a)
    t=max(0,min(1,dot(sub(p,a),edge)/max(dot(edge,edge),1e-30)))
    return sum((p[i]-a[i]-t*edge[i])**2 for i in range(3))


def _inside_triangle(p,a,b,c):
    n=cross(sub(b,a),sub(c,a))
    return all(dot(cross(sub(y,x),sub(p,x)),n)>=-1e-10
               for x,y in ((a,b),(b,c),(c,a)))


def _point_triangle(p,a,b,c):
    n=cross(sub(b,a),sub(c,a)); norm=dot(n,n)
    if norm>1e-20:
        distance=dot(sub(p,a),n)
        projected=tuple(p[i]-n[i]*distance/norm for i in range(3))
        if _inside_triangle(projected,a,b,c):
            return distance*distance/norm
    return min(_point_segment(p,a,b),_point_segment(p,b,c),_point_segment(p,c,a))


def _intersection(p,q,a,b,c):
    direction=sub(q,p); normal=cross(sub(b,a),sub(c,a))
    denominator=dot(normal,direction)
    if abs(denominator)<1e-12:
        return None
    t=dot(normal,sub(a,p))/denominator
    if -1e-10<=t<=1+1e-10:
        hit=tuple(p[i]+direction[i]*t for i in range(3))
        if _inside_triangle(hit,a,b,c):
            return t
    return None


def _segment_segment(p,q,a,b):
    u,v,w=sub(q,p),sub(b,a),sub(p,a)
    uu,uv,vv,uw,vw=dot(u,u),dot(u,v),dot(v,v),dot(u,w),dot(v,w)
    denominator=uu*vv-uv*uv
    best=min(_point_segment(p,a,b),_point_segment(q,a,b),
             _point_segment(a,p,q),_point_segment(b,p,q))
    if denominator>1e-20:
        s,t=(uv*vw-vv*uw)/denominator,(uu*vw-uv*uw)/denominator
        if 0<=s<=1 and 0<=t<=1:
            best=min(best,sum((w[i]+s*u[i]-t*v[i])**2 for i in range(3)))
    return best


class MeshObstacle(list):
    """AABB-compatible transport for routing grids, with a precise narrow phase."""
    def __init__(self,bounds,triangles):
        super().__init__(bounds)
        self.triangles=triangles

    def _contains(self,p):
        reach=max(math.dist(self[0],self[1])*3,1)
        end=tuple(p[i]+reach*value for i,value in enumerate((1.137,.713,.419)))
        hits={round(t,9) for a,b,c in self.triangles
              if (t:=_intersection(p,end,a,b,c)) is not None and t>1e-9}
        return len(hits)%2==1

    def intersects(self,p,q,padding):
        if self._contains(p) or self._contains(q):
            return True
        for a,b,c in self.triangles:
            if _intersection(p,q,a,b,c) is not None:
                return True
            distance=min(_point_triangle(p,a,b,c),_point_triangle(q,a,b,c),
                         _segment_segment(p,q,a,b),_segment_segment(p,q,b,c),_segment_segment(p,q,c,a))
            if distance < padding*padding-1e-12:
                return True
        return False
