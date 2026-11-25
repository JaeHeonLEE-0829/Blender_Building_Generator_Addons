"""Exact projected support coverage over copied mesh values, without bpy/BVH.

Native height queries stay on their owning thread. This is the same finite
triangle subtraction and iteration order used by the native ground sampler.
"""
import math
from building_creator.core.environment import bounds_of
from building_creator.core.ground_surface import uncovered_area,contact_points,clip_halfplane,polygon_area


class GroundProjection:
    def __init__(self,vertices,triangles):
        self.origin=[min(v[i] for v in vertices)/2+max(v[i] for v in vertices)/2 for i in range(3)]
        self.vertices=[[v[i]-self.origin[i] for i in range(3)] for v in vertices]
        self.triangles=[[self.vertices[i] for i in indices] for indices in triangles]
        self.normals=[];upward=[];sloped_upward=[]
        for tri in self.triangles:
            a=[tri[1][i]-tri[0][i] for i in range(3)];b=[tri[2][i]-tri[0][i] for i in range(3)]
            normal=(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]);size=math.hypot(*normal)
            nz=normal[2]/size if size else 0;self.normals.append((tri,nz))
            if nz>=.25:upward.append(tri)
            if nz>0.:sloped_upward.append(tri)
        extent=bounds_of(self.vertices)
        self.cell=max(2.,math.sqrt(max(1.,(extent[2]-extent[0])*(extent[3]-extent[1]))/max(1,len(self.triangles))*8))
        self.buckets={};self.wide=[];self.upward_ids={id(t) for t in upward};self.sloped_upward_ids={id(t) for t in sloped_upward}
        for i,tri in enumerate(self.triangles):
            box=bounds_of(tri)
            if (math.floor(box[2]/self.cell)-math.floor(box[0]/self.cell)+1)*(math.floor(box[3]/self.cell)-math.floor(box[1]/self.cell)+1)>4096:self.wide.append(i);continue
            for key in self.cells(box):self.buckets.setdefault(key,[]).append(i)

    def local(self,p):return [p[i]-self.origin[i] for i in range(len(p))]

    def cells(self,box):
        return ((i,j) for i in range(math.floor(box[0]/self.cell),math.floor(box[2]/self.cell)+1) for j in range(math.floor(box[1]/self.cell),math.floor(box[3]/self.cell)+1))

    def query(self,box):
        ids=set(self.wide)
        for key in self.cells(box):ids.update(self.buckets.get(key,()))
        return [self.triangles[i] for i in sorted(ids)]

    def covered(self,polygon,check=None):
        world_poly=polygon
        polygon=[self.local(p) for p in polygon];missing=0.;sloped_missing=0.
        max_coord=max((max(abs(p[0]),abs(p[1])) for p in world_poly),default=1.)
        f32_ulp=max(1e-6,2.**(math.frexp(max_coord)[1]-23))
        perim=sum(math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(polygon,polygon[1:]+polygon[:1]))
        seam_bound=perim*f32_ulp*1.5
        for i,j in self.cells(bounds_of(polygon)):
            if check:check()
            x,y=i*self.cell,j*self.cell;piece=list(polygon)
            for a,b in (((x,y),(x+self.cell,y)),((x+self.cell,y),(x+self.cell,y+self.cell)),((x+self.cell,y+self.cell),(x,y+self.cell)),((x,y+self.cell),(x,y))):piece=clip_halfplane(piece,a,b)
            if polygon_area(piece)<1e-12:continue
            queried=self.query((x,y,x+self.cell,y+self.cell))
            candidates=[t for t in queried if id(t) in self.upward_ids]
            cell_missing=uncovered_area(piece,candidates)
            if cell_missing>0.:
                missing+=cell_missing
                sloped_candidates=[t for t in queried if id(t) in self.sloped_upward_ids]
                sloped_missing+=uncovered_area(piece,sloped_candidates)
                if missing>1e-8 and (missing>seam_bound or sloped_missing>1e-8):
                    raise ValueError('지정한 지면에 빈 공간이 있거나 연결 영역이 범위 밖입니다. 새 바닥으로 대체하지 않습니다.')

    def contact_points(self,polygon):
        polygon=[self.local(p) for p in polygon]
        return {(x+self.origin[0],y+self.origin[1]) for x,y in contact_points(polygon,self.query(bounds_of(polygon)))}

    def support_triangles(self,polygon):
        return [[[p[i]+self.origin[i] for i in range(3)] for p in t] for t in self.query(bounds_of([self.local(p) for p in polygon])) if id(t) in self.upward_ids]
