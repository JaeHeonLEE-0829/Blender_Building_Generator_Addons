"""Versioned mesh ground and explicit ground links. Plain values only."""
from copy import deepcopy
import math
from building_creator.core.values import digest

VERSION='1.2.0'


def validate_mesh(mesh):
    vertices=mesh['vertices'];faces=mesh['faces'];triangles=mesh['triangles']
    if not vertices or not faces or not triangles:raise ValueError('지면 메시가 비어 있습니다.')
    if len(vertices)>200000 or len(triangles)>400000:raise ValueError('지면 복사 한도: 정점 200,000 / 삼각형 400,000. 원본을 보존합니다.')
    if any(len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in vertices):raise ValueError('Invalid ground vertices')
    for face in [*faces,*triangles]:
        if len(face)<3 or any(type(i) is not int or not 0<=i<len(vertices) for i in face):raise ValueError('Invalid ground topology')
    if any(len(t)!=3 for t in triangles):raise ValueError('Invalid ground triangles')
    if any(len(e)!=2 or any(type(i) is not int or not 0<=i<len(vertices) for i in e) for e in mesh.get('edges',[])):raise ValueError('Invalid ground edges')
    if 'face_materials' in mesh and (len(mesh['face_materials'])!=len(faces) or any(type(v) is not int or v<0 for v in mesh['face_materials'])):raise ValueError('Invalid ground face materials')
    for name,values in mesh.get('uv_maps',{}).items():
        if len(values)!=len(faces) or any(len(uvs)!=len(face) or any(len(uv)!=2 for uv in uvs) for face,uvs in zip(faces,values)):raise ValueError('Invalid ground UV: '+name)
    key='org.buildingcreator.ground.normal_encoding'
    if key in mesh:
        normals=mesh.get('corner_normals')
        if not isinstance(normals,list) or len(normals)!=len(faces) or any(len(row)!=len(face) or any(len(n)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in n) for n in row) for row,face in zip(normals,faces)):
            raise ValueError('정확한 지면 분할 법선의 토폴로지가 다릅니다.')
        from building_creator.application.commands.vegetation_resources import normal_bytes
        normal_bytes(mesh[key],sum(len(face) for face in faces))


def barycentric(x,y,a,b,c):
    den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
    if abs(den)<1e-12:return None
    u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den
    v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den
    return (u,v,1-u-v) if min(u,v,1-u-v)>=-1e-7 else None


def mesh_height(mesh,x,y):
    values=[];vertices=mesh['vertices']
    for triangle in mesh['triangles']:
        points=[vertices[i] for i in triangle];weights=barycentric(x,y,*points)
        if weights is not None:values.append(sum(p[2]*w for p,w in zip(points,weights)))
    if not values:raise ValueError('지정한 지면의 빈 공간 또는 범위 밖입니다.')
    return max(values)


def tile_height_query(mesh,cell):
    """Index only this immutable tile. Use the original height predicate on candidates."""
    vertices=mesh['vertices'];faces=mesh['triangles']
    if len(faces)<32 or not math.isfinite(cell) or cell<=0:return lambda x,y:mesh_height(mesh,x,y)
    planes=[];cache={}
    for face in faces:
        a,b,c=(vertices[i] for i in face)
        if any(not math.isfinite(v) or abs(v)>1e50 for p in (a,b,c) for v in p[:2]):return lambda x,y:mesh_height(mesh,x,y)
        ux,uy=b[1]-c[1],c[0]-b[0];vx,vy=c[1]-a[1],a[0]-c[0]
        den=ux*(a[0]-c[0])+uy*(a[1]-c[1])
        if abs(den)>=1e-12:planes.append((face,c[0],c[1],ux,uy,vx,vy,den))
    def candidates(x0,y0,x1,y1):
        result=[]
        for face,cx,cy,ux,uy,vx,vy,den in planes:
            # Each computed weight is monotone in each coordinate for fixed
            # coefficients. Evaluate extrema in the original arithmetic order;
            # an ordinary triangle AABB would miss tolerated outside hits.
            ax,bx=x0-cx,x1-cx;ay,by=y0-cy,y1-cy
            if den<0:ax,bx=bx,ax;ay,by=by,ay
            u0,u1=(ax,bx) if ux>=0 else (bx,ax);t0,t1=(ay,by) if uy>=0 else (by,ay)
            if (ux*u1+uy*t1)/den < -1e-7:continue
            v0,v1=(ax,bx) if vx>=0 else (bx,ax);s0,s1=(ay,by) if vy>=0 else (by,ay)
            if (vx*v1+vy*s1)/den < -1e-7:continue
            if 1-(ux*u0+uy*t0)/den-(vx*v0+vy*s0)/den < -1e-7:continue
            result.append(face)
        return {'vertices':vertices,'triangles':result}
    def sample(x,y):
        if not (abs(x)<=1e50 and abs(y)<=1e50 and abs(x/cell)<2**50 and abs(y/cell)<2**50 and cell<=1e50):return mesh_height(mesh,x,y)
        key=math.floor(x/cell),math.floor(y/cell)
        x0,y0=key[0]*cell,key[1]*cell;x1,y1=(key[0]+1)*cell,(key[1]+1)*cell
        if not (x0<=x<=x1 and y0<=y<=y1):return mesh_height(mesh,x,y)
        if key not in cache:
            if len(cache)>=64:cache.clear()
            cache[key]=candidates(x0,y0,x1,y1)
        return mesh_height(cache[key],x,y)
    return sample


def polygon_area(points):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1])))/2 if len(points)>2 else 0


def clip_halfplane(points,a,b,inside=True):
    """Clip a convex polygon against one oriented edge, retaining intersections."""
    result=[]
    def distance(p):return ((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))*(1 if inside else -1)
    for p,q in zip(points,points[1:]+points[:1]):
        dp,dq=distance(p),distance(q)
        if dp>=0:result.append(p)
        if (dp<0)!=(dq<0):
            t=dp/(dp-dq);result.append([p[k]+t*(q[k]-p[k]) for k in range(len(p))])
    return result


def uncovered_area(polygon,triangles):
    """Exact projected union coverage, including holes smaller than a sample grid.

    The required polygon is convex. Triangles may overlap; their area is never
    double counted. Degenerate or downward-facing triangles provide no support.
    """
    from building_creator.core.environment import bounds_of
    remaining=[list(polygon)];bounds=bounds_of(polygon)
    for triangle in triangles:
        a,b,c=triangle;cross=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        if cross<=1e-12:continue
        box=bounds_of(triangle)
        if box[2]<bounds[0] or box[0]>bounds[2] or box[3]<bounds[1] or box[1]>bounds[3]:continue
        after=[]
        for original in remaining:
            box_of_piece=bounds_of(original)
            if box[2]<box_of_piece[0] or box[0]>box_of_piece[2] or box[3]<box_of_piece[1] or box[1]>box_of_piece[3]:
                after.append(original);continue
            piece=original;outside_pieces=[]
            for p,q in ((a,b),(b,c),(c,a)):
                outside=clip_halfplane(piece,p,q,False)
                if polygon_area(outside)>1e-12:outside_pieces.append(outside)
                piece=clip_halfplane(piece,p,q)
                if polygon_area(piece)<=1e-12:break
            # No finite support was removed. Retain the original fragment
            # rather than partitioning it by unrelated infinite edge lines.
            # Keeping a sub-threshold intersection is conservative: it cannot
            # conceal a real hole. Every actual overlap is still subtracted.
            after.extend(outside_pieces if polygon_area(piece)>1e-12 else [original])
        remaining=after
        if not remaining:return 0.
    return sum(polygon_area(p) for p in remaining)


def contact_points(polygon,triangles):
    """Vertices of each projected surface/region intersection, also for a path.

    On every planar triangle, height minus a protected plane/profile is affine;
    its extrema occur here. This supplements regular samples with narrow peaks
    and boundary crossings. The polygon can be simple/concave or a two-point path.
    """
    from building_creator.core.environment import polygon_distance,bounds_of
    result={tuple(p[:2]) for p in polygon};bounds=bounds_of(polygon)
    for triangle in triangles:
        box=bounds_of(triangle)
        if box[2]<bounds[0] or box[0]>bounds[2] or box[3]<bounds[1] or box[1]>bounds[3]:continue
        for p in triangle:
            if polygon_distance(*p[:2],polygon)<=1e-7:result.add(tuple(p[:2]))
        for a,b in zip(triangle,triangle[1:]+triangle[:1]):
            dx,dy=b[0]-a[0],b[1]-a[1]
            for c,d in zip(polygon,polygon[1:]+polygon[:1]):
                ex,ey=d[0]-c[0],d[1]-c[1];den=dx*ey-dy*ex
                if abs(den)<1e-12:continue
                qx,qy=c[0]-a[0],c[1]-a[1];t=(qx*ey-qy*ex)/den;u=(qx*dy-qy*dx)/den
                if -1e-9<=t<=1+1e-9 and -1e-9<=u<=1+1e-9:result.add((a[0]+t*dx,a[1]+t*dy))
    return result


def deformed_mesh(ground,sites,roads,strokes,apply_height=None):
    """Keep source topology/attributes. Brushes never change protected levels."""
    from building_creator.core.environment import polygon_distance,segment_distance
    from building_creator.core.roads import support
    from building_creator.core.road_support import support_session
    mesh=deepcopy(ground['mesh'])
    v3_roads=[r for r in roads if r.get('surface_version',1)>=3]
    legacy_roads=[r for r in roads if r.get('surface_version',1)<3]
    with support_session():
        for v in mesh['vertices']:
            x,y,z=v
            protected=any(polygon_distance(x,y,s['polygon'])<=0 for s in sites)
            protected=protected or any(segment_distance(x,y,a,b)[0]<=r['width']/2+r.get('sidewalk',0)
                for r in legacy_roads for a,b in zip(r['points'],r['points'][1:]))
            if protected:continue
            grades=[(r,*support(r,x,y)) for r in v3_roads]
            if not any(distance<=1e-8 for r,distance,level in grades):
                for stroke in strokes:
                    t=math.hypot(x-stroke['center'][0],y-stroke['center'][1])/stroke['radius']
                    if t<1:z+=stroke['amount']*(1-t*t)**2
            v[2]=apply_height(x,y,z) if apply_height else z
            for road,distance,level in grades:
                blend=road.get('blend',3.)
                if distance<=1e-8:v[2]=level-.06;break
                if blend>0 and distance<blend:
                    t=1-distance/blend;w=t*t*(3-2*t);v[2]=v[2]*(1-w)+(level-.06)*w
    # Changed normals must follow the copied mesh rather than archived split normals.
    if strokes or mesh['vertices']!=ground['mesh']['vertices']:
        mesh.pop('corner_normals',None);mesh.pop('org.buildingcreator.ground.normal_encoding',None)
    return mesh


def framed(document):
    from building_creator.core.environment import version_at_least
    return version_at_least(document.data['version'],'1.1.0')


def ground_token(ground):
    return digest([ground.get('target_ground_id'),ground.get('target_object_id'),ground.get('surface_evidence')])


def definition(document,gid):
    d=document.data;g=d['grounds'][gid]
    # Crossing ramps alter only the raised junction/paint meshes, never soil.
    # Keep unknown parent fields in the ground evidence as before.
    junctions=[{k:v for k,v in j.items() if k!='crossings'} for _,j in sorted(d.get('road_junctions',{}).items()) if j['ground_id']==gid]
    # This is an observational content key, not a document migration. Building
    # an incomplete document without fences invalidates unrelated explicit
    # gate/frontage references. Hash the same base values directly, retaining
    # the previous byte-for-byte key formula and all authority validation.
    base=digest([g,d.get('frames',{}).get(g.get('frame_id')),
        [s for s in d['strokes'] if s['ground_id']==gid],
        [v for category in ('sites','roads') for _,v in sorted(d[category].items()) if v['ground_id']==gid]])
    base=digest([base,junctions]) if junctions else base
    if d.get('water_edges'):
        from building_creator.core.water_surface import layout
        cuts=[{key:shape[key] for key in ('identity','outline','vertices','faces','burial')} for shape in layout(d).values() if shape['ground_id']==gid]
        if cuts:return digest([base,'water-ground-profile-1',cuts])
    return base


def refresh_links(document):
    from building_creator.core.environment import EnvironmentDocument
    d=None
    for gid,g in document.data['grounds'].items():
        if g['kind']!='LINK' or document.data['grounds'][g['target_ground_id']]['kind']=='EXTERNAL':continue
        evidence=definition(document,g['target_ground_id'])
        if evidence!=g['surface_evidence']:
            if d is None:d=document.to_dict()
            d['grounds'][gid]['surface_evidence']=evidence
    return EnvironmentDocument(d) if d is not None else document
