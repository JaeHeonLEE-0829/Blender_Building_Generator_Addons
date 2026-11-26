"""Tiled, deterministic environment plans with local dependency fingerprints.

The cache contains immutable plans only. Terrain seams sample the same world-space
height function; a building move never recompiles its shared building geometry.
"""
import math
import json
from hashlib import sha256
from functools import lru_cache
import random
from copy import deepcopy
from collections import OrderedDict
from threading import RLock
from building_creator.core.environment import (
    EnvironmentDocument, SpatialIndex, bounds_of, contains, intersects, polygon_distance, segment_distance,
    version_at_least, VILLAGE_VERSION)
from building_creator.core.road_support import support_session
from building_creator.core.values import digest, stable_id, new_id, seed_for
from building_creator.core.contracts.generation import GenerationPlan, PlannedComponent
from building_creator.generators.geometry import combine, box


def hillside(size=100., origin=(0, 0, 0), seed=42, expression='ANIME', road=True):
    doc = EnvironmentDocument()
    gid = new_id('gnd')
    x, y, z = origin
    def setup(d):
        d.update(seed=seed, expression=expression,resource_version=4)
        d['grounds'][gid] = {'kind': 'TERRAIN', 'bounds': [x-size/2, y-size/2, x+size/2, y+size/2],
                            'origin': list(origin), 'slope': [.025, .07], 'cell_size': 2., 'tile_cells': 8,
                            'amplitude': .35, 'surface_version':3,'locked': False, 'extensions': {}}
        d['regions'][new_id('region')] = {'ground_id': gid, 'kind': 'RESIDENTIAL', 'bounds': d['grounds'][gid]['bounds']}
        d['vegetation'][gid] = {'density': .035, 'seed': seed, 'layout_version':2,'resource_version':4,'exclusions': [], 'mix': [.12, .23, .53,.12]}
        if road:
            d['roads'][new_id('road')] = {'ground_id': gid, 'width': 6., 'sidewalk': 1.8, 'blend': 3.,
                'points': [[x-size/2, y-8, z-.56-size*.0125], [x+size/2, y-8, z-.56+size*.0125]],
                'traffic': 'RIGHT', 'surface_version':2,'locked': False, 'extensions': {}}
    return doc.edited(setup)


def raw_height(ground, x, y, strokes=()):
    if ground['kind']=='MESH':
        from building_creator.core.ground_surface import mesh_height
        height=mesh_height(ground['mesh'],x,y)
        for s in strokes:
            t=math.hypot(x-s['center'][0],y-s['center'][1])/s['radius']
            if t<1:height+=s['amount']*(1-t*t)**2
        return height
    if ground['kind'] != 'TERRAIN':
        raise ValueError('External ground must be sampled at the Blender boundary')
    ox, oy, oz = ground['origin']
    sx, sy = ground['slope']
    height = oz + (x-ox)*sx + (y-oy)*sy + ground.get('amplitude', 0)*math.sin((x-ox)*.09)*math.sin((y-oy)*.07)
    if '_coast_profile' in ground:
        from building_creator.core.coasts import height as coast_height
        height=coast_height(ground['_coast_profile'],x,y)
    for stroke in strokes:
        distance = math.hypot(x-stroke['center'][0], y-stroke['center'][1])/stroke['radius']
        if distance < 1:
            height += stroke['amount']*(1-distance*distance)**2
    if ground.get('applications'):
        from building_creator.generators.terrain_application import height as apply_height
        height=apply_height(ground,x,y,height)
    return height


def constrained_height(ground, x, y, sites=(), roads=(), strokes=()):
    height = raw_height(ground, x, y, strokes)
    constraints = []
    v3_grades = None
    if ground.get('surface_version',1)>=2:
        # Road grades are protected including beneath the sidewalk. An access
        # ramp is allowed to meet its edge, never raise soil into the carriageway.
        v3_grades = []
        for road in roads:
            if road.get('surface_version',1)>=3:
                from building_creator.core.roads import support
                distance,z=support(road,x,y)
                if distance<=1e-8:return z-.06
                v3_grades.append((distance,z))
                continue
            for a,b in zip(road['points'],road['points'][1:]):
                distance,t=segment_distance(x,y,a,b)
                if distance<=road['width']/2+road.get('sidewalk',0):return a[2]+t*(b[2]-a[2])-.06
    for site in sites:
        distance = polygon_distance(x, y, site['polygon'])
        if distance <= 0:
            return site['height']
        access = site.get('access', [])[site.get('access_terrain_start',0):]
        for a, b in zip(access, access[1:]):
            dist, t = segment_distance(x, y, a, b)
            buffer=.95+ground['cell_size']*math.sqrt(2) if ground.get('surface_version',1)>=2 else .95
            if dist <= buffer:
                return a[2]+t*(b[2]-a[2])-(.24 if ground.get('surface_version',1)>=2 else 0)
        blend = site.get('blend', 3.)
        if distance < blend:
            t = 1-distance/blend
            constraints.append((t*t*(3-2*t), site['height']))
    v3_idx = 0
    for road in roads:
        if road.get('surface_version',1)>=3:
            if v3_grades is not None:
                distance,z=v3_grades[v3_idx];v3_idx+=1
            else:
                from building_creator.core.roads import support
                distance,z=support(road,x,y)
            blend=road.get('blend',3.)
            if distance<=1e-8:return z-.06
            if blend>0 and distance<blend:
                t=1-distance/blend;constraints.append((t*t*(3-2*t),z-.06))
            continue
        for a, b in zip(road['points'], road['points'][1:]):
            distance, t = segment_distance(x, y, a, b)
            edge = road['width']/2+road.get('sidewalk', 0)
            level = a[2]+t*(b[2]-a[2])-.06
            if distance <= edge:
                return level
            blend = road.get('blend', 3.)
            if distance < edge+blend:
                w = 1-(distance-edge)/blend
                constraints.append((w*w*(3-2*w), level))
    # Symmetric blend: no implicit priority between overlapping transition zones.
    if constraints:
        total = sum(w for w, _ in constraints)
        weight = max(w for w, _ in constraints)
        height = height*(1-weight)+sum(w*z for w, z in constraints)/total*weight
    return height


def tile_layout(ground):
    x0, y0, x1, y1 = ground['bounds']
    step = ground['cell_size']*ground['tile_cells']
    ox,oy=ground.get('grid_origin',(0,0))
    # World-anchored coordinates survive environment expansion without ID churn.
    for ix in range(math.floor((x0-ox)/step), math.ceil((x1-ox)/step)):
        for iy in range(math.floor((y0-oy)/step), math.ceil((y1-oy)/step)):
            bounds = [max(x0, ox+ix*step), max(y0, oy+iy*step), min(x1, ox+(ix+1)*step), min(y1, oy+(iy+1)*step)]
            yield (ix, iy), bounds


def _partition_surface_triangle(polygon,triangle):
    """Partition only the finite overlap, never an edge's unbounded line."""
    from building_creator.core.ground_surface import clip_halfplane,polygon_area
    if not intersects(bounds_of(polygon),bounds_of(triangle)):return [polygon]
    a,b,c=triangle
    if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])<0:triangle=list(reversed(triangle))
    remaining=polygon;outside=[]
    for a,b in zip(triangle,triangle[1:]+triangle[:1]):
        piece=clip_halfplane(remaining,a,b,False)
        if polygon_area(piece)>1e-10:outside.append(piece)
        remaining=clip_halfplane(remaining,a,b)
        if polygon_area(remaining)<=1e-10:return [polygon]
    return [*outside,remaining]


def _conforming_surface(vertices,polygons,index,cell):
    """Share every cut point on both sides before native float32 realization."""
    from building_creator.core.ground_surface import polygon_area
    buckets={}
    for k,v in enumerate(vertices):buckets.setdefault((math.floor(v[0]/cell),math.floor(v[1]/cell)),[]).append(k)
    edges={};faces=[]
    def points(a,b):
        key=min(a,b),max(a,b)
        if key not in edges:
            p,q=(vertices[k] for k in key);dx,dy=q[0]-p[0],q[1]-p[1];length2=dx*dx+dy*dy;length=math.sqrt(length2)
            # index() rounds derived XY to10 decimal places. This bound only
            # recognizes that construction rounding; it moves no vertex and
            # does not change physical coverage/contact acceptance thresholds.
            epsilon=2e-10+4*math.ulp(max(abs(v) for v in (*p[:2],*q[:2])))
            found=[]
            for i in range(math.floor((min(p[0],q[0])-epsilon)/cell),math.floor((max(p[0],q[0])+epsilon)/cell)+1):
                for j in range(math.floor((min(p[1],q[1])-epsilon)/cell),math.floor((max(p[1],q[1])+epsilon)/cell)+1):
                    for k in buckets.get((i,j),()):
                        if k in key:continue
                        v=vertices[k];t=((v[0]-p[0])*dx+(v[1]-p[1])*dy)/length2 if length2 else 0
                        if 0<t<1 and abs(dx*(v[1]-p[1])-dy*(v[0]-p[0]))<=epsilon*length:found.append((t,k))
            edges[key]=[key[0],*[k for _,k in sorted(found)],key[1]]
        return edges[key] if a==key[0] else list(reversed(edges[key]))
    for polygon in polygons:
        ring=[]
        for a,b in zip(polygon,polygon[1:]+polygon[:1]):ring.extend(points(a,b)[:-1])
        if len(ring)==3:faces.append(ring);continue
        center=index([sum(vertices[k][axis] for k in ring)/len(ring) for axis in (0,1)])
        # An interior fan retains collinear boundary vertices. A corner fan
        # would discard them with zero-area ears and recreate the T-junction.
        for a,b in zip(ring,ring[1:]+ring[:1]):
            if polygon_area([vertices[k][:2] for k in (center,a,b)])>1e-10:faces.append([center,a,b])
    return faces


def tile_mesh(ground, bounds, sites, roads, strokes):
    with support_session():
        x0, y0, x1, y1 = bounds
        nx, ny = math.ceil((x1-x0)/ground['cell_size']), math.ceil((y1-y0)/ground['cell_size'])
        vertices = [[x0+(x1-x0)*i/nx, y0+(y1-y0)*j/ny, 0] for j in range(ny+1) for i in range(nx+1)]
        for v in vertices:
            v[2] = constrained_height(ground, *v[:2], sites, roads, strokes)
        faces = []
        for j in range(ny):
            for i in range(nx):
                k = j*(nx+1)+i
                if ground.get('surface_version',1)>=2:
                    faces.extend([[k,k+1,k+nx+2],[k,k+nx+2,k+nx+1]])
                else:faces.append([k, k+1, k+nx+2, k+nx+1])
        if any(r.get('surface_version',1)>=3 for r in roads):
            # Conform the existing grid to the authored road's planar triangles.
            # Merely sampling their heights at coarse grid vertices bridges grade
            # breaks and creates soil protrusions at miter joins and road ends.
            from building_creator.core.roads import bands,support
            from building_creator.core.ground_surface import clip_halfplane,polygon_area
            from building_creator.core.road_curves import segments
            v3_roads=[r for r in roads if r.get('surface_version',1)>=3]
            curved_roads=[r for r in roads if r.get('_curve_surface') or segments(r)]
            cut_boxes=[]
            for r in v3_roads:
                for q in bands(r):
                    for ids in ((0,1,2),(0,2,3)):
                        tri=[q[i][:2] for i in ids]
                        tri_box=bounds_of(tri)
                        if intersects(bounds,tri_box):
                            cut_boxes.append((tri,tri_box))
            base_vertices=list(vertices)
            def base_height(x,y):
                u=(x-x0)*nx/(x1-x0);v=(y-y0)*ny/(y1-y0);i=min(nx-1,max(0,math.floor(u)));j=min(ny-1,max(0,math.floor(v)));u-=i;v-=j;k=j*(nx+1)+i
                a,b,c,d=[base_vertices[q][2] for q in (k,k+1,k+nx+2,k+nx+1)]
                return a*(1-u)+b*(u-v)+c*v if u>=v else a*(1-v)+c*u+d*(v-u)
            def refined_height(x,y):
                for r in v3_roads:
                    distance,z=support(r,x,y)
                    if distance<=1e-8:return z-.06
                if any(support(r,x,y)[0]<r.get('blend',3.) for r in curved_roads):
                    # A curved boundary introduces narrow cut triangles. Coarse
                    # grid interpolation immediately outside that boundary can
                    # differ from its protected level by centimetres, creating
                    # almost vertical slivers after native float32 realization.
                    # Use the SAME constrained profile as the grid vertices in
                    # this explicit curve transition, including protected sites.
                    return constrained_height(ground,x,y,sites,roads,strokes)
                # Preserve established grid interpolation outside the road; do not
                # resample an access ramp or protected pad simply to add vertices.
                return base_height(x,y)
            lookup={(round(v[0],10),round(v[1],10)):i for i,v in enumerate(vertices)}
            # Native meshes store float32. A cut point that lands within a few
            # float32 steps of an existing vertex (a road edge grazing a grid
            # vertex) would become a second, coincident vertex after realization
            # and leave zero-area terrain triangles. Weld such points to the
            # existing vertex in the plan instead; both sides of the cut share it.
            weld=4*2.**(math.floor(math.log2(max(1.,*(abs(c) for c in bounds))))-23)
            near={}
            for i,v in enumerate(vertices):near.setdefault((math.floor(v[0]/weld),math.floor(v[1]/weld)),[]).append(i)
            def index(p):
                key=round(p[0],10),round(p[1],10)
                if key not in lookup:
                    bx,by=math.floor(key[0]/weld),math.floor(key[1]/weld)
                    found=next((k for i in (bx-1,bx,bx+1) for j in (by-1,by,by+1) for k in near.get((i,j),())
                                if abs(vertices[k][0]-key[0])<=weld and abs(vertices[k][1]-key[1])<=weld),None)
                    if found is None:
                        found=len(vertices);vertices.append([*key,refined_height(*key)]);near.setdefault((bx,by),[]).append(found)
                    lookup[key]=found
                return lookup[key]
            refined=[];polygons=[]
            for face in faces:
                base=[vertices[i][:2] for i in face];box=bounds_of(base);pieces=[base]
                for tri,tri_box in cut_boxes:
                    if not intersects(box,tri_box):continue
                    if curved_roads:
                        # A sampled curve has hundreds of finite top triangles.
                        # Extending each edge through every existing fragment
                        # needlessly cuts soil far outside that triangle. Keep
                        # the same actual triangle boundaries with fewer pieces.
                        pieces=[piece for poly in pieces for piece in _partition_surface_triangle(poly,tri)]
                        continue
                    for a,b in zip(tri,tri[1:]+tri[:1]):
                        next_pieces=[]
                        for poly in pieces:
                            distances=[(b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]) for p in poly]
                            if min(distances)<-1e-9 and max(distances)>1e-9:
                                for inside in (True,False):
                                    piece=clip_halfplane(poly,a,b,inside)
                                    if polygon_area(piece)>1e-10:next_pieces.append(piece)
                            else:next_pieces.append(poly)
                        pieces=next_pieces
                for poly in pieces:
                    ids=[]
                    for p in poly:
                        k=index(p)
                        if not ids or ids[-1]!=k:ids.append(k)
                    if len(ids)>1 and ids[0]==ids[-1]:ids.pop()
                    if len(ids)<3:continue
                    if curved_roads:polygons.append(ids)
                    else:refined.extend([ids[0],ids[i],ids[i+1]] for i in range(1,len(ids)-1) if polygon_area([vertices[k][:2] for k in (ids[0],ids[i],ids[i+1])])>1e-10)
            faces=_conforming_surface(vertices,polygons,index,ground['cell_size']) if curved_roads else refined
        if ground.get('surface_version',1)==4 and sites:
            if ground['kind']=='TERRAIN':
                from building_creator.generators.native_pad_support import native_support_sites
                sites=native_support_sites(sites,roads)
            vertices,faces=_protected_site_surface(vertices,faces,sites,ground['cell_size'])
        return {'kind': 'ENV_MESH', 'vertices': vertices, 'faces': faces, 'materials': ['ground'],
                'face_materials': [0]*len(faces), 'smooth': True}


def _protected_site_surface(vertices,faces,sites,cell):
    """Explicit surface4: finite pad cuts, shared vertices and exact pad planes.

    Legacy surfaces never enter here. Only cells crossed by a finite boundary
    are partitioned; exterior values retain the original triangle interpolation.
    """
    from building_creator.core.regions import triangles
    from building_creator.core.ground_surface import tile_height_query,polygon_area
    base_height=tile_height_query({'vertices':vertices,'triangles':faces},cell);result=[];lookup={};polygons=[]
    ordered=sorted(sites,key=lambda s:digest([s['polygon'],s['height']]))
    site_boxes=[(s,bounds_of(s['polygon'],1e-8)) for s in ordered]
    tile_box=bounds_of(vertices) if vertices else None
    cut_boxes=[]
    for s in ordered:
        for triangle in triangles(s['polygon']):
            cbox=bounds_of(triangle)
            if tile_box is None or intersects(tile_box,cbox):
                cut_boxes.append((triangle,cbox))
    def index(p):
        key=round(p[0],10),round(p[1],10)
        if key not in lookup:
            x,y=key
            levels=[s['height'] for s,sbox in site_boxes
                    if sbox[0]<=x<=sbox[2] and sbox[1]<=y<=sbox[3] and polygon_distance(x,y,s['polygon'])<=1e-9]
            if levels and max(levels)-min(levels)>1e-9:raise ValueError('보호 대지의 접합 높이가 서로 다릅니다.')
            z=levels[0] if levels else base_height(x,y)
            lookup[key]=len(result);result.append([x,y,z])
        return lookup[key]
    for face in faces:
        polygon=[vertices[i][:2] for i in face];pieces=[polygon];bounds=bounds_of(polygon)
        for cut,cut_box in cut_boxes:
            if intersects(bounds,cut_box):
                pieces=[part for poly in pieces for part in _partition_surface_triangle(poly,cut)]
        for poly in pieces:
            ids=[]
            for p in poly:
                k=index(p)
                if not ids or ids[-1]!=k:ids.append(k)
            if len(ids)>1 and ids[0]==ids[-1]:ids.pop()
            if len(ids)>=3 and polygon_area([result[i] for i in ids])>1e-10:polygons.append(ids)
    return result,_conforming_surface(result,polygons,index,cell)


def surface_sampler(ground,bounds,sites,roads,strokes,*,tile=None):
    """Sample the realized triangles, not the analytic height between vertices.

    Instances must touch the rendered mesh after a brush stroke. Sampling the
    continuous brush function can otherwise float grass above a coarse tile.
    """
    if ground.get('surface_version',1)==4 or any(r.get('surface_version',1)>=3 for r in roads):
        from building_creator.core.ground_surface import tile_height_query
        if tile is None:tile=tile_mesh(ground,bounds,sites,roads,strokes)
        mesh={'vertices':tile['vertices'],'triangles':tile['faces']}
        return tile_height_query(mesh,ground['cell_size'])
    x0,y0,x1,y1=bounds
    nx,ny=math.ceil((x1-x0)/ground['cell_size']),math.ceil((y1-y0)/ground['cell_size'])
    heights={}
    def height(i,j):
        if (i,j) not in heights:
            heights[i,j]=constrained_height(ground,x0+(x1-x0)*i/nx,y0+(y1-y0)*j/ny,sites,roads,strokes)
        return heights[i,j]
    def sample(x,y):
        u=(x-x0)*nx/(x1-x0);v=(y-y0)*ny/(y1-y0)
        i,j=min(nx-1,max(0,math.floor(u))),min(ny-1,max(0,math.floor(v)))
        u,v=u-i,v-j
        a,b,c,d=height(i,j),height(i+1,j),height(i+1,j+1),height(i,j+1)
        return a*(1-u)+b*(u-v)+c*v if u>=v else a*(1-v)+c*u+d*(v-u)
    return sample


def strip_mesh(points, inner, outer, height, material):
    """Continuous offset strip with miter joins (no overlapping segment caps)."""
    vertices, faces = [], []
    normals = []
    for a, b in zip(points, points[1:]):
        length = math.dist(a[:2], b[:2])
        normals.append((-(b[1]-a[1])/length, (b[0]-a[0])/length))
    for i, p in enumerate(points):
        before, after = normals[max(0, i-1)], normals[min(i, len(normals)-1)]
        nx, ny = before[0]+after[0], before[1]+after[1]
        denom = nx*after[0]+ny*after[1]
        if denom < .25:
            raise ValueError('도로 제어점의 꺾임이 너무 급합니다. 곡률을 완화하세요.')
        nx, ny = nx/denom, ny/denom
        for offset in (inner, outer):
            vertices.append([p[0]+offset*nx, p[1]+offset*ny, p[2]+height])
        if i:
            k = 2*i
            face = [k-2, k, k+1, k-1]
            faces.append(face if outer > inner else list(reversed(face)))
    return {'vertices': vertices, 'faces': faces, 'material': material}


def _road_marking(road,p,offset,role):
    half=road['width']/2
    marking=strip_mesh(p,offset-.045,offset+.045,.008,role)
    if road.get('surface_version',1)>=3:
        # Conform paint to the same asphalt triangles, including a graded
        # miter. An independent warped quad can disappear under the road.
        from building_creator.core.roads import normals,support
        from building_creator.core.ground_surface import clip_halfplane,polygon_area
        normal=normals(p);mv=[];mf=[]
        with support_session():
            for i,(a,b) in enumerate(zip(p,p[1:])):
                quad=[[q[0]+normal[j][0]*o,q[1]+normal[j][1]*o] for q,j,o in ((a,i,half),(a,i,-half),(b,i+1,-half),(b,i+1,half))]
                stripe=[marking['vertices'][j][:2] for j in marking['faces'][i]]
                for ids in ((0,1,2),(0,2,3)):
                    tri=[quad[j] for j in ids];poly=stripe
                    for x,y in zip(tri,tri[1:]+tri[:1]):poly=clip_halfplane(poly,x,y)
                    if polygon_area(poly)<1e-12:continue
                    offset=len(mv);mv.extend([[*q,support(road,*q)[1]+.008] for q in poly]);mf.extend([[offset,offset+j,offset+j+1] for j in range(1,len(poly)-1)])
        marking={'vertices':mv,'faces':mf,'material':role}
    return marking


def road_mesh(road):
    if road.get('_trims'):
        # A joint has seated this end: the road stops at the mouth the joint paves up to.
        from building_creator.core.road_junctions import clipped
        mesh=road_mesh({k:v for k,v in road.items() if k!='_trims'})
        half=road['width']/2+road.get('sidewalk',0)+.6
        for end,length in sorted(road['_trims'].items()):
            a,b=(road['points'][0],road['points'][1]) if end=='START' else (road['points'][-1],road['points'][-2])
            run=math.dist(a[:2],b[:2]);u=[(b[k]-a[k])/run for k in (0,1)];n=[-u[1],u[0]]
            mask=[[a[0]+u[0]*along+n[0]*side,a[1]+u[1]*along+n[1]*side] for along,side in ((-.6,-half),(length,-half),(length,half),(-.6,half))]
            mesh=clipped(mesh,mask)
        return mesh
    if '_junction' in road or '_junctions' in road:
        from building_creator.core.road_junctions import surface_road,clipped
        projected=dict(surface_road(road));projected.pop('_junction',None);projected.pop('_junctions',None)
        mesh=road_mesh(projected)
        for j in road.get('_junctions',[road.get('_junction')]):mesh=clipped(mesh,j['mask'])
        return mesh
    from building_creator.core.road_curves import evaluated
    road=evaluated(road)
    half, walk = road['width']/2, road.get('sidewalk', 0)
    p = road['points']
    if road.get('surface_version',1)>=2:
        # A single closed section shares curb/sidewalk vertices. No overlapping
        # coplanar curb caps and no floating 15cm sidewalk sheet at its ends.
        if walk:
            profile=[(-half-walk,-.3),(half+walk,-.3),(half+walk,.15),(half,.15),
                     (half,0),(-half,0),(-half,.15),(-half-walk,.15)]
            roles=['retaining','curb','sidewalk','curb','asphalt','curb','sidewalk','curb']
        else:
            profile=[(-half,-.3),(half,-.3),(half,0),(-half,0)]
            roles=['retaining','curb','asphalt','curb']
        frame=strip_mesh(p,0,1,0,'ground')['vertices']
        vertices=[];faces=[];materials=list(dict.fromkeys(roles));face_materials=[]
        n=len(profile)
        for i,point in enumerate(p):
            normal=[frame[i*2+1][j]-point[j] for j in range(2)]
            vertices.extend([[point[0]+normal[0]*offset,point[1]+normal[1]*offset,point[2]+z] for offset,z in profile])
            if i:
                for k in range(n):
                    faces.append([(i-1)*n+k,(i-1)*n+(k+1)%n,i*n+(k+1)%n,i*n+k])
                    face_materials.append(materials.index(roles[k]))
        for end,cap in (('START',list(reversed(range(n)))),('END',list(range((len(p)-1)*n,len(p)*n)))):
            if end not in road.get('_open_ends',[]):faces.append(cap);face_materials.append(materials.index('curb'))
        solid={'vertices':vertices,'faces':faces,'materials':materials,'face_materials':face_materials}
        from building_creator.core.road_lanes import markings
        paint=[_road_marking(road,p,offset,role) for offset,role in markings(road)]
        result=combine([solid,*paint]);result['kind']='ENV_MESH'
        if road.get('surface_version',1)>=3:
            faces=[];roles=[]
            for face,role in zip(result['faces'],result['face_materials']):
                pieces=[[face[0],face[1],face[2]],[face[0],face[2],face[3]]] if len(face)==4 else [face]
                faces.extend(pieces);roles.extend([role]*len(pieces))
            result['faces']=faces;result['face_materials']=roles
        return result
    parts = [strip_mesh(p, -half, half, 0, 'asphalt')]
    for side in (-1, 1):
        if walk:
            parts.append(strip_mesh(p, side*half, side*(half+walk), .15, 'sidewalk'))
            # Roadside curb riser joins road elevation to the sidewalk, no gap.
            upper = strip_mesh(p, side*half, side*(half+.12), .15, 'curb')
            parts.append(upper)
            v = [[point[0], point[1], point[2]+h] for point in upper['vertices'][::2] for h in (-.15, 0)]
            parts.append({'vertices': v, 'faces': [[i, i+1, i+3, i+2] for i in range(0, len(v)-2, 2)], 'material': 'curb'})
    # Markings follow the grade and remain separated from the road surface.
    parts.append(strip_mesh(p, -.045, .045, .008, 'marking'))
    result = combine(parts)
    result['kind'] = 'ENV_MESH'
    return result


def site_geometry(site, ground, *, entry=None,service=None):
    parts = []
    polygon = site['polygon']
    # Retaining faces are vertical only; the terrain itself owns the flat top.
    for a, b in zip(polygon, polygon[1:]+polygon[:1]):
        low_a = min(site['height']-.08, raw_height(ground, *a[:2]))
        low_b = min(site['height']-.08, raw_height(ground, *b[:2]))
        parts.append({'vertices': [[*a[:2], low_a], [*b[:2], low_b],
                                  [*b[:2], site['height']], [*a[:2], site['height']]],
                      'faces': [[0, 1, 2, 3]], 'material': 'retaining'})
    access = site.get('access')
    if access:
        start=site.get('access_terrain_start',0)
        from building_creator.core.access_surface import profile,end_index
        drive=profile(site)
        if service is not None and (entry is None or drive is None):raise ValueError('서비스 연결에는 기존 차량 회전/포장이 필요합니다.')
        if entry is not None and drive is None:raise ValueError('차량 앞치마는 명시적인 기존 차량 포장이 필요합니다.')
        if drive is not None:
            from building_creator.generators.access import connected
            end=end_index(site);half=drive['width']/2
            if entry is not None:
                from building_creator.generators.vehicle_entry import top_mesh
                top=connected(strip_mesh(access[end:],-.9,.9,.02,'sidewalk'),strip_mesh(access[:end+1],-half,half,.02,'sidewalk'),0)
                if service is None:path=connected(top,top_mesh(entry),.36)
                else:
                    from building_creator.generators.industrial_service import top_mesh as service_top
                    top=connected(top,top_mesh(entry),0)
                    path=connected(top,service_top(service,service['surface'],top,yard_polygon=service['yard_polygon']),.36,native_triangles=True)
            else:path=connected(strip_mesh(access[end:],-.9,.9,.02,'sidewalk'),strip_mesh(access[:end+1],-half,half,.02,'sidewalk'),.36)
        elif start:
            from building_creator.generators.access import connected
            path=connected(strip_mesh(access[start:],-.9,.9,.02,'sidewalk'),strip_mesh(access[:start+1],-.9,.9,.02,'sidewalk'),.36 if ground.get('surface_version',1)>=3 else .32 if ground.get('surface_version',1)>=2 else 0)
        else:path=strip_mesh(access,-.9,.9,.02,'sidewalk')
        if drive is None and not start and ground.get('surface_version',1)>=2:
            n=len(path['vertices'])
            thickness=.36 if ground.get('surface_version',1)>=3 else .32
            path['vertices'].extend([[x,y,z-thickness] for x,y,z in path['vertices'][:]])
            path['faces'].extend([[j+n for j in reversed(face)] for face in path['faces'][:]])
            edge=[0,1]+list(range(3,n,2))+list(range(n-2,1,-2))
            path['faces'].extend([[a,b,b+n,a+n] for a,b in zip(edge,edge[1:]+edge[:1])])
        parts.append(path)
    result = combine(parts)
    result['kind'] = 'ENV_MESH'
    return result


@lru_cache(maxsize=262144)
def scatter_candidate(seed,ix,iy):
    # Position/species draws are independent of terrain height and exclusions.
    # Cache only copied numbers, with the exact historical per-cell RNG stream.
    rng=random.Random(seed_for(seed,ix,iy))
    return rng.random(),rng.random(),rng.random(),rng.random(),rng.uniform(.8,1.2),rng.random()*math.tau


def _prior_heights(groups):
    """Realized height of each plant in a previous scatter tile, by its stable key."""
    return {(row[6] if len(row)>6 else (kind,row[0],row[1])):row[2] for kind,rows in groups.items() for row in rows}


def scatter_points(ground, bounds, settings, sites, roads, strokes, seed,*,tile=None,previous=None):
    """World-grid candidates: distribution outside edits is bit-for-bit stable.

    `previous` is this tile's last realized groups. A plant standing on terrain the
    user has sculpted no longer matches its stored row, so its height is sampled
    every time; a road cut elsewhere in the tile can then return the same height
    with a different last double bit. Where Blender's float32 coordinate is
    unchanged the previously realized value is kept, so an untouched plant never
    reads as an edit.
    """
    cell = settings.get('candidate_spacing',2.)
    resource_version=settings.get('resource_version',1)
    groups = {kind: [] for kind in (('TREE','SHRUB','GRASS','ROCK') if resource_version>=2 else ('TREE','SHRUB','GRASS'))}
    mix=settings.get('mix',[.12,.23,.65]);tree,shrub=mix[:2]
    density = settings.get('density', .035)
    sample=surface_sampler(ground,bounds,sites,roads,strokes,tile=tile) if ground.get('surface_version',1)>=2 else lambda x,y:constrained_height(ground,x,y,sites,roads,strokes)
    if 'frozen_points' in settings:
        prior_heights=None
        for kind,points in settings['frozen_points'].items():
            for row in points:
                x,y=row[:2]
                if bounds[0]<=x<bounds[2] and bounds[1]<=y<bounds[3]:
                    # Species, variation and manual key remain explicit. Terrain
                    # editing changes contact height only, never the RNG stream.
                    value=list(row);height=sample(x,y)
                    from building_creator.core.vegetation import metadata,protected
                    meta=metadata(settings).get('entities',{}).get(row[6],{}) if len(row)>6 else {}
                    if protected(meta):
                        if abs(height-row[2])>.001:raise ValueError('잠금·수동 수정 식생의 접지 높이가 달라집니다. 보호 대상을 자동 이동하지 않습니다.')
                    else:
                        if ground.get('surface_version',1)>=3:
                            # New cuts can re-evaluate an unchanged plane with
                            # a different double rounding. Retain the authored
                            # row only when Blender's actual float32 coordinate
                            # is bit-identical; no physical tolerance is added.
                            from struct import pack
                            if pack('f',height)==pack('f',row[2]):value[2]=row[2]
                            else:
                                if prior_heights is None:prior_heights=_prior_heights(previous) if previous else {}
                                prior=prior_heights.get(row[6] if len(row)>6 else (kind,x,y))
                                value[2]=prior if prior is not None and pack('f',height)==pack('f',prior) else height
                        else:value[2]=height
                    groups[kind].append(value)
        return groups
    from building_creator.core.access_surface import profile,half_width
    from building_creator.core.road_curves import segments
    from building_creator.core.roads import strip_polygons
    site_polys=[(site['polygon'],bounds_of(site['polygon'])) for site in sites]
    access_segs=[]
    for site in sites:
        acc=site.get('access',[])
        if len(acc)<2:continue
        has_profile=profile(site) is not None
        for i,(a,b) in enumerate(zip(acc,acc[1:])):
            hw=half_width(site,i,clearance=True) if has_profile else .95
            access_segs.append((a,b,hw,(min(a[0],b[0])-hw,min(a[1],b[1])-hw,max(a[0],b[0])+hw,max(a[1],b[1])+hw)))
    curved_road_polys=[]
    straight_road_segs=[]
    for r in roads:
        if segments(r):
            for poly in strip_polygons(r):
                curved_road_polys.append((poly,bounds_of(poly)))
        else:
            edge=r['width']/2+r.get('sidewalk',0)
            pts=r['points']
            for a,b in zip(pts,pts[1:]):
                straight_road_segs.append((a,b,edge,(min(a[0],b[0])-edge,min(a[1],b[1])-edge,max(a[0],b[0])+edge,max(a[1],b[1])+edge)))
    excl_polys=[(poly,bounds_of(poly)) for poly in settings.get('exclusions',[])]
    for ix in range(math.floor(bounds[0]/cell), math.ceil(bounds[2]/cell)):
        for iy in range(math.floor(bounds[1]/cell), math.ceil(bounds[3]/cell)):
            probability,u,v,choice,scale,yaw=scatter_candidate(seed,ix,iy)
            if probability > min(1., density*cell*cell):
                continue
            x, y = (ix+u)*cell, (iy+v)*cell
            if not (bounds[0] <= x < bounds[2] and bounds[1] <= y < bounds[3]):
                continue
            kind = 'TREE' if choice < tree else 'SHRUB' if choice < tree+shrub else 'ROCK' if resource_version>=2 and choice>1-(mix[3] if len(mix)>3 else .12) else 'GRASS'
            radius = 1.5 if kind == 'TREE' else .7
            if any(box[0]-radius<=x<=box[2]+radius and box[1]-radius<=y<=box[3]+radius and polygon_distance(x, y, poly) < radius for poly,box in site_polys):
                continue
            if any(box[0]-radius<=x<=box[2]+radius and box[1]-radius<=y<=box[3]+radius and segment_distance(x,y,a,b)[0]<radius+hw for a,b,hw,box in access_segs):
                continue
            if any(box[0]-radius<=x<=box[2]+radius and box[1]-radius<=y<=box[3]+radius and polygon_distance(x,y,poly)<radius for poly,box in curved_road_polys):
                continue
            if any(box[0]-radius<=x<=box[2]+radius and box[1]-radius<=y<=box[3]+radius and segment_distance(x,y,a,b)[0]<edge+radius for a,b,edge,box in straight_road_segs):
                continue
            if any(box[0]-radius<=x<=box[2]+radius and box[1]-radius<=y<=box[3]+radius and polygon_distance(x, y, polygon) < radius for polygon,box in excl_polys):
                continue
            z = sample(x,y)
            groups[kind].append([x, y, z, scale, yaw])
    return groups


_frozen_indices=OrderedDict()
_frozen_lock=RLock()


def frozen_tile_settings(ground,settings):
    """Derived index: a local edit must not scan/hash every stored plant per tile."""
    if 'frozen_points' not in settings:return None
    step=ground['cell_size']*ground['tile_cells'];ox,oy=ground.get('grid_origin',(0,0))
    key=(settings.get('layout_hash') or digest(settings['frozen_points']),step,ox,oy)
    scanned=0
    with _frozen_lock:
        if key in _frozen_indices:
            tiles=_frozen_indices[key][0];_frozen_indices.move_to_end(key)
        else:
            tiles={}
            for kind,rows in settings['frozen_points'].items():
                for row in rows:
                    cell=(math.floor((row[0]-ox)/step),math.floor((row[1]-oy)/step))
                    tiles.setdefault(cell,{}).setdefault(kind,[]).append(tuple(row));scanned+=1
            _frozen_indices[key]=(tiles,scanned)
            while len(_frozen_indices)>8 or (sum(v[1] for v in _frozen_indices.values())>250000 and len(_frozen_indices)>1):
                _frozen_indices.popitem(last=False)
    base={k:v for k,v in settings.items() if k!='frozen_points'}
    return base,tiles,scanned


def frozen_mesh_tiles(settings):
    """Occupied derived cells, with complete resource group names."""
    if 'frozen_points' not in settings:raise ValueError('복사 지면의 식생은 명시적으로 저장된 점이 필요합니다.')
    _,tiles,_=frozen_tile_settings({'cell_size':2.,'tile_cells':8},settings)
    for cell,groups in sorted(tiles.items()):
        kinds=('TREE','SHRUB','GRASS','ROCK') if settings.get('resource_version',1)>=2 else ('TREE','SHRUB','GRASS')
        if set(groups)-set(kinds):raise ValueError('기존 식생 자원 버전에서 지원하지 않는 종류입니다.')
        yield cell,{kind:[list(row) for row in groups.get(kind,())] for kind in kinds}


def mesh_scatter_tiles(ground,settings,mesh):
    """Realize explicitly authored points on a copied mesh; never rescatters."""
    from building_creator.core.ground_projection import GroundProjection
    from building_creator.core.ground_surface import barycentric
    from building_creator.core.vegetation import metadata,protected
    from struct import pack
    # Mesh ground has no public terrain-grid fields. This fixed derived tiling
    # partitions only occupied cells; it does not alter the ground or its data.
    tiles=list(frozen_mesh_tiles(settings))
    if not tiles:return
    projection=GroundProjection(mesh['vertices'],mesh['triangles'])
    from building_creator.application.commands.ground_resources import KEY,ANCHORED_VERSION
    resource=ground.get('extensions',{}).get(KEY,{})
    anchor=resource.get('deformation_anchor') if resource.get('version')==ANCHORED_VERSION else None
    original=GroundProjection(ground['mesh']['vertices'],ground['mesh']['triangles']) if anchor else None
    original_rows={(kind,row[6]):row for kind,rows in (anchor or {}).get('vegetation',{}).items() for row in rows if len(row)>6}
    def projected_height(projector,position):
        x,y=projector.local(position);levels=[]
        for triangle in projector.query((x,y,x,y)):
            if id(triangle) not in projector.upward_ids:continue
            weights=barycentric(x,y,*triangle)
            if weights is not None:levels.append(sum(p[2]*w for p,w in zip(triangle,weights))+projector.origin[2])
        if not levels:raise ValueError('복사 지면 식생의 지지면이 비었거나 범위 밖입니다.')
        return max(levels)
    for cell,groups in tiles:
        result={kind:[] for kind in (('TREE','SHRUB','GRASS','ROCK') if settings.get('resource_version',1)>=2 else ('TREE','SHRUB','GRASS'))}
        for kind,values in groups.items():
            if kind not in result:raise ValueError('기존 식생 자원 버전에서 지원하지 않는 종류입니다: '+kind)
            for row in values:
                x,y=projection.local(row[:2]);levels=[]
                for triangle in projection.query((x,y,x,y)):
                    if id(triangle) not in projection.upward_ids:continue
                    weights=barycentric(x,y,*triangle)
                    if weights is not None:levels.append(sum(p[2]*w for p,w in zip(triangle,weights))+projection.origin[2])
                if not levels:raise ValueError('복사 지면 식생의 지지면이 비었거나 범위 밖입니다: '+str(row[6] if len(row)>6 else row[:2]))
                height=max(levels);value=list(row)
                original_row=original_rows.get((kind,row[6])) if len(row)>6 else None
                if original_row==row:
                    baseline=projected_height(original,row[:2]);delta=height-baseline
                    if abs(baseline-row[2])>.025:raise ValueError('복사 전 식생의 원래 지면 높이가 다릅니다: '+str(row[6]))
                    if protected(metadata(settings).get('entities',{}).get(row[6],{})):
                        if abs(delta)>.001:raise ValueError('잠금·수동 수정 식생의 지면이 달라집니다. 보호 대상을 자동 이동하지 않습니다.')
                    else:value[2]=row[2]+delta
                    result[kind].append(value);continue
                if protected(metadata(settings).get('entities',{}).get(row[6],{}) if len(row)>6 else {}):
                    if abs(height-row[2])>.001:raise ValueError('잠금·수동 수정 식생의 접지 높이가 달라집니다. 보호 대상을 자동 이동하지 않습니다.')
                elif pack('f',height)!=pack('f',row[2]):value[2]=height
                result[kind].append(value)
        yield cell,result


class _FrameInputs:
    """One detached scene snapshot, partitioned by authoritative ownership."""
    def __init__(self, document):
        from building_creator.core.road_connections import project,typed
        self.data=document.to_dict()
        self.roads_by_frame={}
        for connection in typed(self.data).values():
            self.roads_by_frame.setdefault(connection['frame_id'],[]).append(connection['road_id'])
        categories=('grounds','regions','roads','sites','water_nodes','water_edges','vegetation',
                    'parcels','fences','facilities','coasts','road_junctions')
        if 'bridges' in self.data:categories+=('bridges',)
        if 'connection_hubs' in self.data:categories+=('connection_hubs',)
        self.tables={}
        self.shared=dict(self.data)
        for category in categories:
            records=project(self.data) if category=='roads' else self.data.get(category,{})
            by_frame={}
            for key,item in records.items():
                by_frame.setdefault(item['frame_id'],{})[key]=item
            self.tables[category]=by_frame
            self.shared.pop(category,None)
        self.strokes={}
        for stroke in self.data['strokes']:
            self.strokes.setdefault(stroke['frame_id'],[]).append(stroke)
        for key in ('frames','villages','connections','utility_spans','_connection_ground_immutable','strokes'):
            self.shared.pop(key,None)

    def identity(self):
        from building_creator.application.commands.vegetation_resources import KEY,environment_json
        if any(KEY in v.get('extensions',{}) for v in self.data.get('vegetation',{}).values()):
            return sha256(environment_json(self.data).encode('utf8')).hexdigest()
        return digest(self.data)

    def local_data(self,fid):
        from building_creator.core.road_junctions import project
        d=dict(self.shared,version='1.0.0')
        preserved=self.roads_by_frame.get(fid)
        if preserved:d['_connection_ground_immutable']=sorted(preserved)
        village=self.data['villages'].get(self.data['frames'][fid]['owner_id'])
        if village:
            for key in ('seed','expression','resource_version'):
                if key in village:d[key]=village[key]
        for category,by_frame in self.tables.items():
            d[category]=by_frame.get(fid,{})
        d['roads']=project(d)
        # A joint that seated a road's end says how far that road is cut back.
        for hub in d.get('connection_hubs',{}).values():
            for port in hub.get('ports',()):
                if port.get('trim') and port.get('target_kind')=='ROAD' and port.get('target_id') in d['roads']:
                    d['roads'][port['target_id']].setdefault('_trims',{})[port['target_end']]=port['trim']
        d['strokes']=self.strokes.get(fid,[])
        d['grounds']={gid:({**g,'target_projection':{'kind':self.data['grounds'][g['target_ground_id']]['kind']}}
                          if g['kind']=='LINK' else g) for gid,g in d['grounds'].items()}
        return d

    def local(self,fid):
        return EnvironmentDocument(self.local_data(fid),local=True)


def _blockout_key(local_data,frame):
    # Revision identifies an edit to the whole document; it has no geometry
    # meaning. Keep order, numeric types, signed zero, unknown data and pose.
    data={k:v for k,v in local_data.items() if k!='revision'}
    encoded=json.dumps([data,frame],sort_keys=False,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    return sha256(encoded.encode('utf8')).digest()


_ALL_DEVELOPMENT_REGIONS=frozenset({'VALLEY','SEA','MOUNTAIN','COUNTRYSIDE','COMMERCIAL','GREEN','INDUSTRIAL'})


class EnvironmentGenerator:
    def __init__(self,tile_cache=None,*,_development_regions=None):
        if _development_regions is None:
            self._development_regions=_ALL_DEVELOPMENT_REGIONS
        else:
            if not set(_development_regions)<= _ALL_DEVELOPMENT_REGIONS:raise ValueError('미구현 개발 환경은 활성화하지 않습니다.')
            self._development_regions=frozenset(_development_regions)
        self.tile_cache=tile_cache
        self.cache = {}
        self.metrics = {}
        self.previous = None
        self.frame_planners = {}
        self.framed_cache = {}
        self.water_profiles = {}
        self._preview_planner = None
        self._blockout_frames = {}

    def seed(self, document, plan):
        """Reopen/undo can reuse persisted pure plans without regenerating remote tiles."""
        if plan is None or plan.input_hash != document.hash or plan.building_id != document.building_id:
            return
        if version_at_least(document.data['version'],VILLAGE_VERSION):
            from building_creator.core.frames import resolve
            views=_FrameInputs(document)
            for fid in views.data['frames']:
                frame=resolve(document.data['frames'],fid)
                local=views.local(fid)
                entries=[]
                for entry in plan.components:
                    if entry.component.get('frame_id')!=fid:continue
                    component=entry.component
                    component.pop('frame_id',None);component.pop('owner_id',None)
                    local_entry=getattr(entry,'unframed_source',None)
                    if local_entry is None:
                        local_entry=entry.with_geometry_fields(component,removed=('frame',))
                        object.__setattr__(entry,'unframed_source',local_entry)
                    object.__setattr__(entry,'frame_source_hash',local_entry.hash)
                    if (entry.component.get('owner_id')==frame['owner_id'] and
                            entry.geometry_value('frame')=={'origin':frame['origin'],'yaw':frame['yaw']}):
                        self.framed_cache[(fid,local_entry.hash,digest(frame))]=entry
                    entries.append(local_entry)
                planner=self.frame_planners.setdefault(fid,EnvironmentGenerator(self.tile_cache,_development_regions=self._development_regions))
                planner.seed(local,GenerationPlan(local.building_id,local.hash,tuple(entries)))
            self.previous=document.to_dict()
            return
        if self.previous == document.data:
            return
        self.cache = {c.component['semantic']: (None, c) for c in plan.components}
        self.previous = document.to_dict()

    def dirty_bounds(self, d, gid):
        old = self.previous
        if old is None or old['grounds'].get(gid) != d['grounds'][gid] or old['expression'] != d['expression'] or old.get('resource_version',1)!=d.get('resource_version',1):
            return None
        from building_creator.core.coasts import ground_profile
        if {k:ground_profile(v) for k,v in old.get('coasts',{}).items() if v['ground_id']==gid}!={k:ground_profile(v) for k,v in d.get('coasts',{}).items() if v['ground_id']==gid}:return None
        result = []
        for category in ('sites', 'roads'):
            for key in set(old[category]) | set(d[category]):
                if old[category].get(key) == d[category].get(key): continue
                for item in (old[category].get(key), d[category].get(key)):
                    if item is None or item['ground_id'] != gid: continue
                    if category == 'sites':
                        result.append(bounds_of(item['polygon']+item.get('access', []), max(2.,item.get('blend',3.))))
                    else:
                        from building_creator.core.roads import influence_bounds
                        result.append(influence_bounds(item))
        if old['strokes'] != d['strokes']:
            before={s['stroke_id']:s for s in old['strokes']};after={s['stroke_id']:s for s in d['strokes']}
            for key in set(before)|set(after):
                if before.get(key)==after.get(key):continue
                for stroke in (before.get(key),after.get(key)):
                    if stroke and stroke['ground_id']==gid:result.append(bounds_of([stroke['center']],stroke['radius']))
        if old.get('water_nodes')!=d.get('water_nodes') or old.get('water_edges')!=d.get('water_edges'):
            from building_creator.core.water_surface import layout as water_layout
            from building_creator.generators.water_network import cut_input
            before=water_layout(old);after=water_layout(d)
            for key in sorted(set(before)|set(after)):
                a,b=before.get(key),after.get(key)
                if a is not None and b is not None and cut_input(a)==cut_input(b):continue
                for value in (a,b):
                    if value is not None and value['ground_id']==gid:result.append(bounds_of(value['outline']))
        return result

    def generate(self, document, blockout=False):
        planner=self
        if blockout:
            # Preview metadata and component membership differ from a final plan.
            # Never overwrite final dirty state or seed preview from saved final bytes.
            if self._preview_planner is None:
                self._preview_planner=EnvironmentGenerator(_development_regions=self._development_regions)
            planner=self._preview_planner
        if planner.tile_cache is not None:
            with planner.tile_cache.read_session():plan=planner._generate(document,blockout)
        else:plan=planner._generate(document,blockout)
        self.metrics=planner.metrics
        return plan

    def _generate(self, document, blockout=False):
        if document.read_only:
            if document.data.get('water_nodes') or document.data.get('water_edges'):raise ValueError('미지원 water_nodes/water_edges 문서를 읽기 전용으로 보존합니다.')
            raise ValueError('Read-only environment')
        unsupported=[]
        from building_creator.core.road_connections import known as known_connection
        if any(not known_connection(v) for v in document.data.get('connections',{}).values()):unsupported.append('connections: unsupported/opaque entry')
        from building_creator.core.facilities import known as known_facility
        if any(not known_facility(v) for v in document.data.get('facilities',{}).values()):unsupported.append('facilities: unsupported/opaque entry')
        if unsupported:
            raise ValueError('현재 생성기가 아직 지원하지 않는 환경 데이터를 보존합니다: '+', '.join(unsupported))
        if any(r.get('kind') not in {'RESIDENTIAL',*self._development_regions} for r in document.data['regions'].values()):
            raise ValueError('거주지 최종 게이트 이전에는 다른 환경 생성기를 사용할 수 없습니다.')
        if version_at_least(document.data['version'],VILLAGE_VERSION) and not document._local:
            return self.generate_frames(document,blockout)
        with support_session():
            return self._generate_local(document,blockout)

    def _generate_local(self, document, blockout=False):
        d = document.data
        if blockout:self.cache.clear()
        from building_creator.core.bridges import project_roads as bridge_roads
        rendered_roads=bridge_roads(d,d['roads'])
        prev_roads=bridge_roads(self.previous,self.previous['roads']) if (not blockout and self.previous) else None
        from building_creator.core.water_surface import layout as water_layout
        water_specs=water_layout(d)
        immutable_roads=set(d.get('_connection_ground_immutable',()))
        sites_by_gid={};site_items_by_gid={};roads_by_gid={};mutable_roads_by_gid={};road_items_by_gid={};rendered_roads_by_gid={};strokes_by_gid={};coasts_by_gid={};water_by_gid={}
        for sid,s in d['sites'].items():
            sites_by_gid.setdefault(s['ground_id'],[]).append(s)
        for sid,s in sorted(d['sites'].items()):
            site_items_by_gid.setdefault(s['ground_id'],[]).append((sid,s))
        for rid,r in d['roads'].items():
            roads_by_gid.setdefault(r['ground_id'],[]).append(r)
            if rid not in immutable_roads:mutable_roads_by_gid.setdefault(r['ground_id'],[]).append((rid,r))
        for rid,r in sorted(d['roads'].items()):
            road_items_by_gid.setdefault(r['ground_id'],[]).append((rid,r))
        for rid,r in sorted(rendered_roads.items()):
            rendered_roads_by_gid.setdefault(r['ground_id'],[]).append((rid,r))
        for s in d['strokes']:
            strokes_by_gid.setdefault(s['ground_id'],[]).append(s)
        for cid,c in d.get('coasts',{}).items():
            coasts_by_gid.setdefault(c['ground_id'],[]).append((cid,c))
        for k,s in water_specs.items():
            water_by_gid.setdefault(s['ground_id'],{})[k]=s
        has_v3_roads=any(r.get('surface_version',1)>=3 for r in d['roads'].values())
        components = []
        counts = {'terrain_generated': 0, 'terrain_reused': 0, 'scatter_generated': 0, 'components_hashed': 0,
                  'shared_buildings_compiled': 0,'site_generated':0,'road_generated':0,'frozen_points_evaluated':0,
                  'frozen_index_points_scanned':0,'tile_dependency_queries':0,
                  'tile_memory_hits':0,'tile_disk_hits':0,'tile_misses':0}
        active = set()
        def cached(key, inputs, factory):
            fingerprint = digest([inputs,d.get('resource_version',1)])
            if has_v3_roads:fingerprint=digest([fingerprint,'road-1.7-conform-1'])
            counts['components_hashed'] += 1
            active.add(key)
            old = self.cache.get(key)
            if old and old[0] == fingerprint:
                return old[1], True
            cid = stable_id('cmp', document.building_id, key)
            tile_key=digest([document.building_id,key,fingerprint]) if not blockout and key.startswith(('terrain:','scatter:')) else None
            if self.tile_cache is not None and tile_key:
                stored,hit=self.tile_cache.lookup(tile_key)
                if stored is not None and stored.component_id==cid:
                    self.cache[key]=(fingerprint,stored);counts['tile_'+hit+'_hits']+=1
                    return stored,True
                counts['tile_misses']+=1
            item = factory()
            item.update(expression=d['expression'], blockout=blockout,material_version=d.get('resource_version',1))
            component = PlannedComponent.create({'component_id': cid, 'state': {'generation': 'GENERATED'},
                'semantic': key, 'environment_id': document.building_id}, item)
            self.cache[key] = (fingerprint, component)
            if self.tile_cache is not None and tile_key:self.tile_cache.put(tile_key,component)
            return component, False
        water_active=set()
        for gid, ground in sorted(d['grounds'].items()):
            coasts=coasts_by_gid.get(gid,())
            if coasts:
                cid,coast=coasts[0]
                from building_creator.core.coasts import ground_profile
                # Derived sampler input only; never write into authority.
                ground={**ground,'_coast_profile':ground_profile(coast)}
                if not blockout:
                    from building_creator.generators.coasts import geometry as coast_geometry
                    def sea_factory():
                        result=coast_geometry(coast,ground['bounds'],d['expression'])
                        result.update(coast_identity=cid,coast_profile=coast)
                        return result
                    entry,_=cached('coast:'+cid,[coast,ground['bounds'],d['expression']],sea_factory);components.append(entry)
            water=[]
            specs=water_by_gid.get(gid,{})
            if specs:
                from building_creator.generators.water_network import GroundSurface,resolve as resolve_water,geometry as water_geometry,cut_input,check_vegetation
                from building_creator.generators.water_network import conform as water_conform
                if ground.get('applications') or ground.get('application_target'):raise ValueError('지형 적용을 Undo한 뒤 수계를 편집하세요. 기존 적용 지형 제한을 유지합니다: '+gid)
                source_sites=sites_by_gid.get(gid,[])
                source_roads=[r for _,r in mutable_roads_by_gid.get(gid,())]
                source_strokes=strokes_by_gid.get(gid,[])
                base=GroundSurface(ground,source_sites,source_roads,source_strokes)
                settings=d['vegetation'].get(gid)
                for key,spec in specs.items():
                    water_active.add(key);fingerprint=digest([spec,ground,source_sites,source_roads,source_strokes]);previous=self.water_profiles.get(key)
                    if previous and previous[0]==fingerprint:profile=previous[1]
                    else:
                        profile=resolve_water(spec,base);self.water_profiles[key]=(fingerprint,profile)
                    if settings:
                        if 'frozen_points' in settings:check_vegetation(profile,settings['frozen_points'])
                        else:
                            seed=seed_for(d['seed'],'layout' if settings.get('layout_version',1)>=2 else gid,settings.get('seed',0))
                            for _,box in tile_layout(ground):
                                if intersects(box,bounds_of(profile['outline'],3.)):
                                    check_vegetation(profile,scatter_points(ground,box,settings,source_sites,source_roads,source_strokes,seed))
                    water.append(cut_input(profile))
                    component,reused=cached(key,profile,lambda profile=profile:water_geometry(profile));components.append(component)
                    metric='water_reused' if reused else 'water_generated';counts[metric]=counts.get(metric,0)+1
            if ground['kind'] in ('MESH','LINK'):
                sites=sites_by_gid.get(gid,[])
                roads=[r for _,r in mutable_roads_by_gid.get(gid,())]
                strokes=strokes_by_gid.get(gid,[])
                if ground['kind']=='MESH':
                    from building_creator.core.ground_surface import deformed_mesh
                    def mesh_factory():
                        from building_creator.generators.terrain_application import height as apply_height
                        mesh=deformed_mesh(ground,sites,roads,strokes,lambda x,y,z:apply_height(ground,x,y,z))
                        from building_creator.application.commands.ground_resources import KEY,ANCHORED_VERSION,validate as validate_ground_resources
                        portable=ground.get('extensions',{}).get(KEY)
                        if isinstance(portable,dict) and portable.get('version')==ANCHORED_VERSION:
                            validate_ground_resources(portable,ground['material_refs'])
                            anchor=portable['deformation_anchor']
                            prior=deformed_mesh(ground,anchor['sites'],anchor['roads'],anchor['strokes'])
                            raw=ground['mesh'];vertices=[]
                            for base,now,old in zip(raw['vertices'],mesh['vertices'],prior['vertices']):
                                if base[:2]!=now[:2] or base[:2]!=old[:2]:raise ValueError('복사 지면 기준의 정점 위상이 달라졌습니다.')
                                vertices.append([base[0],base[1],base[2]+(now[2]-old[2])])
                            mesh=deepcopy(raw);mesh['vertices']=vertices
                            if vertices!=raw['vertices']:
                                mesh.pop('corner_normals',None);mesh.pop('org.buildingcreator.ground.normal_encoding',None)
                        result={**mesh,'kind':'ENV_MESH','ground_id':gid,'materials':[],
                            'ground_material_refs':ground['material_refs'],'material_evidence':ground.get('material_evidence',[])}
                        from building_creator.application.commands.ground_resources import KEY
                        if KEY in ground.get('extensions',{}):result['ground_material_resources']=ground['extensions'][KEY]['bindings']
                        return result
                    component,reused=cached('mesh:'+gid,[ground,sites,roads,strokes],mesh_factory)
                    components.append(component);counts['terrain_reused' if reused else 'terrain_generated']+=1
                    source_ground=ground
                    settings=d['vegetation'].get(gid)
                    from building_creator.core.vegetation import metadata,MESH_VERSION,FAMILY_VERSION,DENSE_VERSION
                    if settings and metadata(settings).get('version') in (MESH_VERSION,FAMILY_VERSION,DENSE_VERSION) and not blockout:
                        mesh=component.payload['geometry']
                        for cell,groups in mesh_scatter_tiles(ground,settings,mesh):
                            key='scatter:'+gid+':'+str(cell)
                            scatter,reused=cached(key,[groups,settings.get('resource_version',1)],lambda groups=groups:{'kind':'ENV_SCATTER','resource_version':settings.get('resource_version',1),**({'resource_base':settings['resource_base']} if settings.get('resource_version') in (5,6) else {}),'groups':groups})
                            components.append(scatter);metric='scatter_reused' if reused else 'scatter_generated';counts[metric]=counts.get(metric,0)+1
                else:
                    component,_=cached('link:'+gid,ground,lambda:{'kind':'ENV_GROUND_LINK','ground_id':gid,
                        'target_ground_id':ground['target_ground_id'],'target_object_id':ground.get('target_object_id'),
                        'surface_evidence':ground['surface_evidence'],'bounds':ground['bounds']})
                    components.append(component);source_ground=ground['template']
                    settings=d['vegetation'].get(gid)
                    if settings:
                        if 'frozen_points' not in settings:raise ValueError('기존 지면 연결에는 명시적으로 저장된 로컬 식생 배치가 필요합니다.')
                        def linked_tiles():
                            if source_ground['kind']=='MESH':
                                from building_creator.core.vegetation import metadata,MESH_VERSION,FAMILY_VERSION,DENSE_VERSION
                                if metadata(settings).get('version') not in (MESH_VERSION,FAMILY_VERSION,DENSE_VERSION):raise ValueError('이전 복사 지면 식생은 원본 지면에서 명시적으로 실현·검증한 뒤 연결하세요.')
                                for cell,groups in frozen_mesh_tiles(settings):yield cell,None,groups
                                return
                            for cell,bounds in tile_layout(source_ground):
                                groups={kind:[list(row) for row in rows if bounds[0]<=row[0]<bounds[2] and bounds[1]<=row[1]<bounds[3]] for kind,rows in settings['frozen_points'].items()}
                                yield cell,bounds,groups
                        for cell,bounds,groups in linked_tiles():
                            key='scatter:'+gid+':'+str(cell)
                            component,_=cached(key,[settings,bounds],lambda groups=groups:{'kind':'ENV_SCATTER','resource_version':settings.get('resource_version',1),**({'resource_base':settings['resource_base']} if settings.get('resource_version') in (5,6) else {}),'groups':groups})
                            if not blockout:components.append(component)
                for rid,r in road_items_by_gid.get(gid,()):
                    component,_=cached('road:'+rid,[r,d['expression'],blockout],lambda r=r:road_mesh(r));components.append(component)
                for sid,s in site_items_by_gid.get(gid,()):
                    from building_creator.core.vehicle_entry import derived
                    from building_creator.core.industrial_service import physical as service_physical,derived as service_derived
                    deps=[s,source_ground,d['expression'],blockout];connection=service_physical(d,sid)
                    if connection:deps.append(connection)
                    component,_=cached('site:'+sid,deps,lambda s=s,sid=sid:site_geometry(s,source_ground,entry=derived(d,s),service=service_derived(d,sid,local=document._local)));components.append(component)
                continue
            if ground['kind'] == 'EXTERNAL':
                component,_=cached('external:'+gid,ground,lambda:{'kind':'ENV_EXTERNAL','ground_id':gid,
                    'object_id':ground['object_id'],'bounds':ground['bounds']})
                components.append(component)
                # The source mesh is read-only. Typed scene connections still own
                # a separate road mesh with open ends on this frame and ground.
                if document._local:
                    for rid in d.get('_connection_ground_immutable',()):
                        road=d['roads'][rid]
                        if road['ground_id']==gid:
                            component,_=cached('road:'+rid,[road,d['expression'],blockout],lambda road=road:road_mesh(road))
                            components.append(component)
                continue
            local = {}
            dirty = self.dirty_bounds(d, gid)
            scatter_changed = self.previous is None or self.previous['seed']!=d['seed'] or self.previous['vegetation'].get(gid)!=d['vegetation'].get(gid)
            frozen=frozen_tile_settings(ground,d['vegetation'][gid]) if not blockout and gid in d['vegetation'] else None
            if frozen is not None:counts['frozen_index_points_scanned']+=frozen[2]
            index = SpatialIndex()
            for sid, site in site_items_by_gid.get(gid,()):
                local[sid] = ('site', site)
                index.insert(sid, bounds_of(site['polygon']+site.get('access', []), max(site.get('blend', 3.), 2.)))
            from building_creator.core.roads import influence_bounds
            for rid, road in mutable_roads_by_gid.get(gid,()):
                local[rid] = ('road', road)
                index.insert(rid,influence_bounds(road))
            for i, stroke in enumerate(strokes_by_gid.get(gid,())):
                key = 'stroke:'+str(i)
                local[key] = ('stroke', stroke)
                index.insert(key, bounds_of([stroke['center']], stroke['radius']))
            for profile in water:
                key='water:'+profile['identity'];local[key]=('water',profile);index.insert(key,bounds_of(profile['outline']))
            for cell, bounds in tile_layout(ground):
                key = 'terrain:'+gid+':'+str(cell)
                fresh_tile=None
                affected = dirty is None or any(intersects(bounds,b) for b in dirty)
                scatter_key='scatter:'+gid+':'+str(cell)
                needs_terrain=blockout or affected or key not in self.cache
                needs_scatter=not blockout and gid in d['vegetation'] and (affected or scatter_changed or scatter_key not in self.cache)
                if needs_terrain or needs_scatter:
                    dependencies = [local[k] for k in index.query(bounds)]
                    counts['tile_dependency_queries']+=1
                    sites = [v for kind, v in dependencies if kind == 'site']
                    roads = [v for kind, v in dependencies if kind == 'road']
                    strokes = [v for kind, v in dependencies if kind == 'stroke']
                    water_dependencies=[v for kind,v in dependencies if kind=='water']
                    inputs = [ground, bounds, dependencies, d['expression'], blockout]
                    if ground['kind']=='TERRAIN' and ground.get('surface_version')==4 and sites:
                        inputs.append('native-pad-support-1')
                if not blockout and not affected and key in self.cache:
                    component,reused=self.cache[key][1],True;active.add(key)
                else:
                    def terrain_factory():
                        nonlocal fresh_tile
                        mesh=tile_mesh(ground,bounds,sites,roads,strokes)
                        # Only the just-built, same-cell source surface is eligible.
                        # Water realization may transform the terrain mesh.
                        if not water_dependencies:fresh_tile=mesh
                        if coasts:
                            from building_creator.core.coasts import coordinates
                            materials=['coast_dry','coast_sand','coast_wet','coast_bed'];mesh['materials']=materials;assignments=[]
                            for face in mesh['faces']:
                                land=sum(coordinates(coast,*mesh['vertices'][k][:2])[0] for k in face)/len(face)
                                role=0 if land>coast['beach_width'] else 1 if land>.5 else 2 if land>-.5 else 3
                                assignments.append(role)
                            mesh['face_materials']=assignments
                        return water_conform(mesh,water_dependencies,ground['cell_size']) if water_dependencies else mesh
                    component, reused = cached(key, inputs, terrain_factory)
                terrain_component, terrain_reused = component, reused
                components.append(component)
                counts['terrain_reused' if reused else 'terrain_generated'] += 1
                if not blockout and gid in d['vegetation']:
                    key = scatter_key
                    if not affected and not scatter_changed and key in self.cache:
                        component,reused=self.cache[key][1],True;active.add(key)
                    else:
                        settings = d['vegetation'][gid]
                        if frozen is not None:settings={**frozen[0],'frozen_points':frozen[1].get(cell,{})}
                        seed = seed_for(d['seed'], 'layout' if settings.get('layout_version',1)>=2 else gid, settings.get('seed', 0))
                        prior_entry=self.cache.get(key)
                        prior_groups=None
                        if prior_entry is not None:
                            try:prior_groups=prior_entry[1].payload['geometry'].get('groups')
                            except (AttributeError,KeyError,TypeError):prior_groups=None
                        def scatter_factory(prior_groups=prior_groups):
                            tile = fresh_tile
                            if tile is None and terrain_reused and not water_dependencies:
                                tile = terrain_component.payload['geometry']
                            return {
                                'kind': 'ENV_SCATTER','resource_version':settings.get('resource_version',1),
                                **({'resource_base':settings['resource_base']} if settings.get('resource_version') in (5,6) else {}),
                                'groups': scatter_points(ground, bounds, settings, sites, roads, strokes, seed,tile=tile,previous=prior_groups)}
                        component, reused = cached(key, [inputs, settings, seed], scatter_factory)
                    components.append(component)
                    counts['scatter_generated'] += not reused
                    if not reused and frozen is not None:
                        counts['frozen_points_evaluated']+=sum(len(rows) for rows in settings['frozen_points'].values())
            for rid, road in rendered_roads_by_gid.get(gid,()):
                key='road:'+rid
                if (not blockout and self.previous and key in self.cache and
                        prev_roads.get(rid)==road and self.previous['expression']==d['expression'] and
                        self.previous.get('resource_version',1)==d.get('resource_version',1)):
                    component=self.cache[key][1];active.add(key)
                else:
                    component,reused=cached(key,[road,d['expression'],blockout],lambda road=road:road_mesh(road))
                    counts['road_generated']+=not reused
                components.append(component)
            for sid, site in site_items_by_gid.get(gid,()):
                key='site:'+sid
                from building_creator.core.industrial_service import physical as service_physical,derived as service_derived
                connection=service_physical(d,sid)
                if (not blockout and self.previous and key in self.cache and self.previous['sites'].get(sid)==site and
                        service_physical(self.previous,sid)==connection and
                        self.previous['grounds'].get(gid)==ground and self.previous['expression']==d['expression'] and
                        self.previous.get('resource_version',1)==d.get('resource_version',1)):
                    component=self.cache[key][1];active.add(key)
                else:
                    from building_creator.core.vehicle_entry import derived
                    deps=[site,ground,d['expression'],blockout]
                    if connection:deps.append(connection)
                    component,reused=cached(key,deps,lambda site=site,sid=sid:site_geometry(site,ground,entry=derived(d,site),service=service_derived(d,sid,local=document._local)))
                    counts['site_generated']+=not reused
                components.append(component)
        self.water_profiles={k:v for k,v in self.water_profiles.items() if k in water_active}
        from building_creator.generators.bridges import geometry as bridge_geometry,verify_plan_seams
        for bid,bridge in sorted(d.get('bridges',{}).items()):
            from building_creator.core.bridges import shape as bridge_shape
            from building_creator.generators.water_network import check_vegetation
            shape=bridge_shape(bridge);footprints=[{'outline':area,'identity':bid} for area in [shape['footprint']]+[p['polygon'] for p in shape['supports']]]
            for scatter in components:
                if scatter.component['semantic'].startswith('scatter:'+bridge['ground_id']+':'):
                    for footprint in footprints:check_vegetation(footprint,scatter.geometry_value('groups'),subject='교량·진입·기초')
            parts=bridge_geometry(d,bridge)
            verify_plan_seams(bridge,parts,{e.component['semantic'][5:]:e.payload['geometry'] for e in components if e.component['semantic'].startswith('road:')})
            for part in parts:
                entry,reused=cached('bridge:'+bid+':'+part['part_id'],part,lambda part=part:part['geometry']);components.append(entry)
                metric='bridge_reused' if reused else 'bridge_generated';counts[metric]=counts.get(metric,0)+1
        if d.get('connection_hubs'):
            from building_creator.generators.connection_hubs import geometry as hub_geometry
            for hid,hub in sorted(d.get('connection_hubs',{}).items()):
                hgid=hub['ground_id'];hground=d['grounds'][hgid];hstrokes=strokes_by_gid.get(hgid,[])
                entry,reused=cached('hub:'+hid,[hub,hground,hstrokes,d['expression'],blockout],lambda hub=hub:hub_geometry(d,hub))
                components.append(entry)
                metric='hub_reused' if reused else 'hub_generated';counts[metric]=counts.get(metric,0)+1
        from building_creator.generators.regions import geometry as region_geometry
        from building_creator.core.regions import polygon as region_polygon
        annotation_indices={}
        def local_dependencies(gid,ground,poly,extra_margin=0.):
            source=ground.get('template',ground)
            if source['kind']!='TERRAIN':
                return [],[],[]
            bundle=annotation_indices.get(gid)
            if bundle is None:
                from building_creator.core.roads import influence_bounds
                idx=SpatialIndex()
                g_sites=sites_by_gid.get(gid,[])
                g_roads=roads_by_gid.get(gid,[])
                g_strokes=strokes_by_gid.get(gid,[])
                access_margin=.95+source.get('cell_size',2.)*math.sqrt(2)
                for i,s in enumerate(g_sites):
                    idx.insert(('site',i),bounds_of(s['polygon']+s.get('access',[]),max(s.get('blend',3.),access_margin)+1e-6))
                for i,r in enumerate(g_roads):
                    idx.insert(('road',i),influence_bounds(r))
                for i,st in enumerate(g_strokes):
                    idx.insert(('stroke',i),bounds_of([st['center']],st['radius']))
                bundle=(idx,g_sites,g_roads,g_strokes)
                annotation_indices[gid]=bundle
            idx,g_sites,g_roads,g_strokes=bundle
            hits=idx.query(bounds_of(poly,extra_margin))
            l_sites=[g_sites[i] for kind,i in hits if kind=='site']
            l_roads=[g_roads[i] for kind,i in hits if kind=='road']
            l_strokes=[g_strokes[i] for kind,i in hits if kind=='stroke']
            return l_sites,l_roads,l_strokes
        for rid,region in sorted(d['regions'].items()):
            if 'polygon' not in region:continue
            gid=region['ground_id'];ground=d['grounds'][gid]
            sites,roads,strokes=local_dependencies(gid,ground,region_polygon(region))
            entry,_=cached('region:'+rid,[region,ground,sites,roads,strokes],lambda region=region,ground=ground,sites=sites,roads=roads,strokes=strokes:region_geometry(region,ground,sites,roads,strokes))
            components.append(entry)
        for pid,parcel in sorted(d.get('parcels',{}).items()):
            gid=parcel['ground_id'];ground=d['grounds'][gid]
            sites,roads,strokes=local_dependencies(gid,ground,parcel['polygon'])
            def geometry(parcel=parcel,ground=ground,sites=sites,roads=roads,strokes=strokes,pid=pid):
                value=region_geometry(parcel,ground,sites,roads,strokes);value.pop('region_annotation');value['parcel_annotation']=True
                value.update(parcel_id=pid,region_id=parcel['region_id'])
                return value
            entry,_=cached('parcel:'+pid,[parcel,ground,sites,roads,strokes],geometry);components.append(entry)
            from building_creator.core.cultivation import record as cultivation_record
            if cultivation_record(parcel) is not None:
                from building_creator.generators.cultivation import geometry as crop_geometry
                from building_creator.core.cultivation import follows
                if follows(parcel):
                    from building_creator.generators.cultivation_surface import geometry as surface_crops
                    from building_creator.core.cultivation_surface import support
                    from types import SimpleNamespace
                    step=ground['cell_size']*ground['tile_cells'] if ground.get('kind')=='TERRAIN' else 0.
                    c_sites,c_roads,c_strokes=local_dependencies(gid,ground,parcel['polygon'],step)
                    entry,_=cached('cultivation:'+pid,[parcel,ground,c_sites,c_roads,c_strokes,d['expression'],blockout],lambda parcel=parcel,pid=pid:{**surface_crops(parcel,d['expression'],support(SimpleNamespace(data=d),parcel),blockout=blockout),'parcel_id':pid})
                else:entry,_=cached('cultivation:'+pid,[parcel,d['expression'],blockout],lambda parcel=parcel,pid=pid:{**crop_geometry(parcel,d['expression'],blockout=blockout),'parcel_id':pid})
                components.append(entry)
            from building_creator.core.yards import patches
            for yard in patches(parcel.get('yard')):
                from building_creator.generators.yards import geometry as yard_geometry
                entry,_=cached('yard:'+yard['yard_id'],[yard],lambda yard=yard:yard_geometry(yard));components.append(entry)
        from building_creator.core.road_junctions import geometry as junction_geometry
        for jid,junction in sorted(d.get('road_junctions',{}).items()):
            entry,_=cached('junction:'+jid,[junction,[d['roads'][m['road_id']] for m in junction['members']]],lambda j=junction:junction_geometry(d,j));components.append(entry)
            from building_creator.generators.road_crossings import geometry as crossing_geometry
            from building_creator.core.road_crossings import known as known_crossing
            for xid,crossing in sorted(junction.get('crossings',{}).items()):
                if known_crossing(crossing):
                    entry,_=cached('crossing:'+jid+':'+xid,[crossing,junction,[d['roads'][m['road_id']] for m in junction['members']]],lambda j=junction,x=crossing:crossing_geometry(d,j,x));components.append(entry)
        from building_creator.core.fences import layout,access
        from building_creator.generators.fences import geometry as fence_geometry
        for fid,fence in sorted(d.get('fences',{}).items()):
            parts=layout(d,fence)
            from building_creator.core.fence_assets import checked as checked_fence_assets
            copied_panels=checked_fence_assets(fence,parts,allow_seam=True)
            # Access was validated in authority space; local projection has no frames.
            for part in parts:
                sample=fence['samples'][part['part_id']]
                from building_creator.core.fence_topology import semantic as fence_semantic
                copied=copied_panels.get(part['part_id'])
                if copied:
                    from building_creator.generators.fence_assets import panel,clipped_panel
                    from building_creator.core.fence_assets import KEY as FENCE_ASSETS
                    binding=fence['extensions'][FENCE_ASSETS];mode=binding.get('modes',{}).get(part['part_id'])
                    copied_panel=clipped_panel if binding['version'] in ('1.8.0','1.9.0') else panel
                    key=[part,sample,copied,mode,binding['version'],d['expression'],blockout]
                    entry,_=cached(fence_semantic(fence,part),key,lambda part=part,sample=sample,copied=copied,fid=fid,mode=mode:copied_panel(copied,part,sample,fid,mode))
                else:entry,_=cached(fence_semantic(fence,part),[part,sample,d['expression'],blockout],lambda part=part,sample=sample:fence_geometry(part,sample))
                components.append(entry)
        from building_creator.core.facilities import known as known_facility
        from building_creator.generators.living import instance as living_instance
        for fid,facility in sorted(d.get('facilities',{}).items()):
            if known_facility(facility):
                if facility.get('asset_copy'):
                    from building_creator.generators.facility_assets import body as asset_body
                    from building_creator.generators.living import support as living_support
                    copy=facility['asset_copy'];refs=copy['realization'].get('material_resources',{})
                    if set(refs)!=set(copy['realization'].get('materials',[])):
                        raise ValueError('복사한 시설의 모든 실제 재질을 명시적으로 포함하세요: '+fid)
                    def custom_body(facility=facility,copy=copy):
                        return {**asset_body(copy,facility['position'],facility['yaw']),'facility_id':facility['facility_id']}
                    entry,_=cached('facility:'+fid,[facility],custom_body);components.append(entry)
                    entry,_=cached('facility-support:'+fid,[facility['support'],facility['position'],facility['support_hash']],lambda facility=facility:living_support(facility));components.append(entry)
                else:
                    entry,_=cached('facility:'+fid,[facility],lambda facility=facility:living_instance(facility));components.append(entry)
                if facility['asset_kind']=='STREETLIGHT':
                    from building_creator.generators.living import light as living_light
                    entry,_=cached('facility-light:'+fid,[facility],lambda facility=facility:living_light(facility));components.append(entry)
        self.cache = {key: value for key, value in self.cache.items() if key in active}
        from building_creator.application.commands.vegetation_resources import reference as copied_reference
        references={gid:copied_reference(settings,gid,d['expression']) for gid,settings in d['vegetation'].items()}
        for index,entry in enumerate(components):
            if entry.geometry_value('kind')!='ENV_SCATTER':continue
            gid=entry.component['semantic'].split(':',2)[1];updates=references.get(gid,{})
            if updates or entry.geometry_value('vegetation_resources') is not None:
                components[index]=entry.with_geometry_fields(entry.component,updates,removed=() if updates else ('vegetation_resources',))
        self.metrics = counts
        self.previous = document.to_dict() if not blockout else None
        return GenerationPlan(document.building_id, document.hash, tuple(components))

    @staticmethod
    def local_document(document,fid):
        return _FrameInputs(document).local(fid)

    def generate_frames(self,document,blockout):
        from building_creator.core.frames import resolve
        result=[];metrics={'frame_wrapped':0,'frame_reused':0};active=set()
        views=_FrameInputs(document)
        source_hash=views.identity()
        owner=views.data['environment_id']
        retained={}
        for fid in sorted(views.data['frames']):
            frame=resolve(views.data['frames'],fid)
            data=views.local_data(fid)
            if blockout:
                signature=_blockout_key(data,frame)
                prior=self._blockout_frames.get(fid)
                if prior is not None and prior[0]==signature and type(data['revision']) is int and data['revision']>=0:
                    retained[fid]=prior
                    for key in prior[2]:metrics.setdefault(key,0)
                    result.extend(prior[1])
                    metrics['frame_reused']+=len(prior[1])
                    metrics['blockout_frames_reused']=metrics.get('blockout_frames_reused',0)+1
                    continue
                start=len(result)
                planner=EnvironmentGenerator(_development_regions=self._development_regions)
                plan=planner._generate(EnvironmentDocument(data,local=True),True)
            else:
                planner=self.frame_planners.setdefault(fid,EnvironmentGenerator(self.tile_cache,_development_regions=self._development_regions))
                plan=planner.generate(EnvironmentDocument(data,local=True))
            frame_hash=digest(frame)
            for entry in plan.components:
                key=(fid,entry.hash,frame_hash);active.add(key)
                if key not in self.framed_cache:
                    component=dict(entry.component,owner_id=frame['owner_id'],frame_id=fid)
                    framed=entry.with_geometry_fields(component,{'frame':{'origin':frame['origin'],'yaw':frame['yaw']}})
                    object.__setattr__(framed,'frame_source_hash',entry.hash)
                    object.__setattr__(framed,'unframed_source',entry)
                    self.framed_cache[key]=framed
                    metrics['frame_wrapped']+=1
                else:metrics['frame_reused']+=1
                result.append(self.framed_cache[key])
            if blockout:retained[fid]=(signature,tuple(result[start:]),tuple(planner.metrics))
            for key,value in planner.metrics.items():metrics[key]=metrics.get(key,0)+value
        if blockout:self._blockout_frames=retained
        self.frame_planners={fid:p for fid,p in self.frame_planners.items() if fid in views.data['frames']}
        self.framed_cache={key:value for key,value in self.framed_cache.items() if key in active}
        from building_creator.generators.utility_wires import geometry as utility_geometry
        old_cache=getattr(self,'utility_cache',{});new_cache={}
        for sid,span in sorted(views.data.get('utility_spans',{}).items()):
            fingerprint=(source_hash if blockout else digest([span,views.data['expression'],views.data.get('resource_version',1),False]))
            previous=old_cache.get(sid)
            if previous and previous[0]==fingerprint:
                entries=previous[1];metrics['wire_curves_reused']=metrics.get('wire_curves_reused',0)+len(entries)
            else:
                entries=[]
                for g in utility_geometry(views.data,span):
                    g.update(expression=views.data['expression'],blockout=blockout,material_version=views.data.get('resource_version',1));cid=stable_id('cmp',owner,'wire:'+g['wire_id'])
                    entries.append(PlannedComponent.create({'component_id':cid,'state':{'generation':'GENERATED'},'semantic':'wire:'+g['wire_id'],'environment_id':owner,'scope':'SCENE','span_id':sid},g))
                entries=tuple(entries);metrics['wire_curves_generated']=metrics.get('wire_curves_generated',0)+len(entries)
            new_cache[sid]=(fingerprint,entries);result.extend(entries)
        self.utility_cache=new_cache
        self.metrics=metrics;self.previous=views.data if not blockout else None
        return GenerationPlan(owner,source_hash,tuple(result))
