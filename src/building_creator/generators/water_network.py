"""Real river bed/banks and exact finite terrain cuts; plain plan values only."""
import math

from building_creator.core.environment import bounds_of,intersects,polygon_distance
from building_creator.core.ground_surface import barycentric,clip_halfplane,polygon_area,mesh_height
from building_creator.core.regions import cross


class GroundSurface:
    """The unchanged realized terrain, including its original triangle breaks."""
    def __init__(self,ground,sites,roads,strokes):
        self.ground=ground;self.sites=sites;self.roads=roads;self.strokes=strokes;self.tiles={}

    def triangles(self,bounds):
        from building_creator.generators.environment import tile_layout,tile_mesh
        for cell,box in tile_layout(self.ground):
            if not intersects(bounds,box):continue
            if cell not in self.tiles:
                mesh=tile_mesh(self.ground,box,self.sites,self.roads,self.strokes)
                self.tiles[cell]=[[mesh['vertices'][i] for i in face] for face in mesh['faces']]
            for tri in self.tiles[cell]:
                if intersects(bounds,bounds_of(tri)):yield tri


def cut_input(profile):
    """Only actual terrain work; flow/material edits do not invalidate soil."""
    return {k:profile[k] for k in ('identity','ground_id','outline','vertices','faces','burial')}


def resolve(spec,surface):
    """Intersect profile and original ground triangles before sampling heights.

    Outer bank vertices use original terrain interpolation exactly. Both visible
    banks and the buried terrain cut use the SAME resolved triangles, preventing
    coarse soil triangles from bridging a narrow channel or a grade break.
    """
    from building_creator.generators.environment import _conforming_surface
    source=spec['vertices'];outer=set(spec['outer_indices']);profiles=[]
    for ids,role in zip(spec['faces'],spec['roles']):profiles.append((ids,[source[i] for i in ids],role))
    base=list(surface.triangles(bounds_of(spec['outline'])));vertices=[];burial=[];lookup={};polygons=[];polygon_roles=[]
    def values(p,ids,triangle,base_triangle):
        w=barycentric(*p,*triangle);v=barycentric(*p,*base_triangle)
        if w is None or v is None:return None
        terrain=sum(q[2]*weight for q,weight in zip(base_triangle,v));outside=sum(weight for i,weight in zip(ids,w) if i in outer)
        fixed=sum(q[2]*weight for i,q,weight in zip(ids,triangle,w) if i not in outer)
        if outside>1-1e-8 and terrain<sum(q[2]*weight for q,weight in zip(triangle,w))-1e-8:raise ValueError('강변 바깥 지면이 지정 수위·젖은 경계보다 낮습니다. 수위를 추측해 바꾸거나 둑을 자동 생성하지 않습니다: '+spec['identity'])
        return fixed+outside*terrain,sum(spec['burial'][i]*weight for i,weight in zip(ids,w))
    def index(p,hint=None):
        key=round(p[0],10),round(p[1],10)
        if key in lookup:return lookup[key]
        value=None
        if hint is not None:value=values(key,*hint)
        if value is None:
            for ids,tri,_ in profiles:
                if barycentric(*key,*tri) is None:continue
                for base_tri in base:
                    value=values(key,ids,tri,base_tri)
                    if value is not None:break
                if value is not None:break
        if value is None:raise ValueError('수계 하상·강변 아래의 실제 지면이 끊어졌습니다: '+spec['identity'])
        lookup[key]=len(vertices);vertices.append([*key,value[0]]);burial.append(value[1]);return lookup[key]
    for ids,triangle,role in profiles:
        box=bounds_of(triangle)
        for base_triangle in base:
            if not intersects(box,bounds_of(base_triangle)):continue
            piece=[p[:2] for p in base_triangle]
            for a,b in zip(triangle,triangle[1:]+triangle[:1]):piece=clip_halfplane(piece,a,b)
            if polygon_area(piece)<=1e-10:continue
            ring=[]
            for p in piece:
                k=index(p,(ids,triangle,base_triangle))
                if not ring or ring[-1]!=k:ring.append(k)
            if len(ring)>1 and ring[-1]==ring[0]:ring.pop()
            if len(ring)>=3:polygons.append(ring);polygon_roles.append(role)
    # Keep the profile's role per polygon while allowing the common helper to
    # retain all collinear boundary vertices at intersections with the grid.
    faces=[];roles=[]
    for polygon,role in zip(polygons,polygon_roles):
        # All vertices are already indexed. The complete vertex set is needed
        # to find split points shared by neighbouring clipped polygons.
        triangles=_conforming_surface(vertices,[polygon],index,surface.ground['cell_size'])
        faces.extend(triangles);roles.extend([role]*len(triangles))
    if not faces:raise ValueError('수계 영향 영역에 실현 가능한 지면이 없습니다: '+spec['identity'])
    result={'identity':spec['identity'],'ground_id':spec['ground_id'],'outline':spec['outline'],'vertices':vertices,'faces':faces,'roles':roles,'burial':burial,
            'water_vertices':spec['water_vertices'],'water_faces':spec['water_faces'],'water_uv':spec['water_uv'],'flow_speed':spec['flow_speed'],'drop':spec.get('drop',False)}
    return result


def geometry(profile):
    """Single stable component per edge/hub, with real bed and shore surfaces."""
    vertices=[list(p) for p in profile['vertices']];faces=[list(f) for f in profile['faces']];roles=list(profile['roles'])
    uv_faces=[[[vertices[i][0],vertices[i][1]] for i in f] for f in faces]
    offset=len(vertices);vertices.extend(profile['water_vertices']);faces.extend([[offset+i for i in f] for f in profile['water_faces']]);roles.extend(['river_water']*len(profile['water_faces']));uv_faces.extend([[profile['water_uv'][i] for i in f] for f in profile['water_faces']])
    # Explicit flowing film has its own material and UV coordinates. Its speed
    # is a plan value; it never changes authority positions or water levels.
    if profile['flow_speed']>0:
        for f in profile['water_faces']:
            start=len(vertices);vertices.extend([[*profile['water_vertices'][i][:2],profile['water_vertices'][i][2]+.004] for i in f]);faces.append([start,start+1,start+2]);roles.append('river_flow');uv_faces.append([profile['water_uv'][i] for i in f])
    if profile['drop'] and profile['flow_speed']>0:
        # The first lower-pool section is the toe of the authored spillway.
        a,b=profile['water_vertices'][4:6];c,d=profile['water_vertices'][6:8];length=math.dist(a[:2],c[:2]);t=min(1.,.4/length);start=len(vertices)
        vertices.extend([[*p[:2],p[2]+.008] for p in (a,b,[b[k]+t*(d[k]-b[k]) for k in range(3)],[a[k]+t*(c[k]-a[k]) for k in range(3)])]);faces.extend([[start,start+1,start+2],[start,start+2,start+3]]);roles.extend(['river_foam']*2)
        uv_faces.extend([[[vertices[i][0],vertices[i][1]] for i in f] for f in faces[-2:]])
    materials=list(dict.fromkeys(roles))
    # UVs remain explicit values for water materials, independent of IDs/frame.
    uv_maps={'RiverFlow':uv_faces}
    return {'kind':'ENV_MESH','vertices':vertices,'faces':faces,'materials':materials,'face_materials':[materials.index(role) for role in roles],
            'uv_maps':uv_maps,'smooth':False,'water_identity':profile['identity'],'water_flow_speed':profile['flow_speed'],
            'water_burial':profile['burial'],'water_profile_vertices':len(profile['vertices']),'water_profile_faces':len(profile['faces'])}


def conform(mesh,profiles,cell):
    """Cut actual terrain triangles against the finite resolved river profile."""
    from building_creator.generators.environment import _conforming_surface
    from building_creator.core.regions import triangles as polygon_triangles
    base={'vertices':mesh['vertices'],'triangles':mesh['faces']};cuts=[];outlines=[]
    for p in profiles:
        outlines.extend((tri,bounds_of(tri)) for tri in polygon_triangles(p['outline']))
        for f in p['faces']:
            tri=[[p['vertices'][i][0],p['vertices'][i][1],p['vertices'][i][2]-p['burial'][i]] for i in f]
            cuts.append((tri,bounds_of(tri)))
    vertices=[];lookup={};polygons=[]
    def index(p):
        key=round(p[0],10),round(p[1],10)
        if key in lookup:return lookup[key]
        levels=[]
        for tri,box in cuts:
            if not (box[0]-1e-9<=key[0]<=box[2]+1e-9 and box[1]-1e-9<=key[1]<=box[3]+1e-9):continue
            weights=barycentric(*key,*tri)
            if weights is not None:levels.append(sum(v[2]*w for v,w in zip(tri,weights)))
        if levels and max(levels)-min(levels)>1e-6:raise ValueError('합류부·하상 복원 단면 높이가 일치하지 않습니다.')
        height=levels[0] if levels else mesh_height(base,*key)
        lookup[key]=len(vertices);vertices.append([*key,height]);return lookup[key]
    for face in mesh['faces']:
        poly=[mesh['vertices'][i][:2] for i in face];pieces=[poly];box=bounds_of(poly)
        for tri,cut_box in outlines:
            if not intersects(box,cut_box):continue
            remaining=[]
            for piece in pieces:
                inside=piece
                for a,b in zip(tri,tri[1:]+tri[:1]):
                    outside=clip_halfplane(inside,a,b,False)
                    if polygon_area(outside)>1e-10:remaining.append(outside)
                    inside=clip_halfplane(inside,a,b)
                    if polygon_area(inside)<=1e-10:break
            pieces=remaining
        for poly in pieces:
            ids=[]
            for p in poly:
                k=index(p)
                if not ids or ids[-1]!=k:ids.append(k)
            if len(ids)>1 and ids[-1]==ids[0]:ids.pop()
            if len(ids)>=3 and polygon_area([vertices[i] for i in ids])>1e-10:polygons.append(ids)
    # Profile triangles were already intersected with the unchanged terrain.
    # Reuse them directly instead of repeatedly partitioning every ground face
    # against every tiny bank triangle.
    tile=bounds_of(mesh['vertices']);boundary=[[tile[0],tile[1]],[tile[2],tile[1]],[tile[2],tile[3]],[tile[0],tile[3]]]
    for tri,box in cuts:
        if not intersects(tile,box):continue
        piece=[p[:2] for p in tri]
        for a,b in zip(boundary,boundary[1:]+boundary[:1]):piece=clip_halfplane(piece,a,b)
        if polygon_area(piece)<=1e-10:continue
        ids=[]
        for p in piece:
            k=index(p)
            if not ids or ids[-1]!=k:ids.append(k)
        if len(ids)>1 and ids[-1]==ids[0]:ids.pop()
        if len(ids)>=3:polygons.append(ids)
    faces=_conforming_surface(vertices,polygons,index,cell)
    return {**mesh,'vertices':vertices,'faces':faces,'face_materials':[0]*len(faces)}


def check_vegetation(profile,groups,*,subject='수계'):
    from building_creator.core.vegetation import plant_radius
    for kind,rows in groups.items():
        for row in rows:
            if polygon_distance(*row[:2],profile['outline'])<plant_radius(kind,row[3]):
                raise ValueError(subject+' 영향 영역이 기존 식생과 충돌합니다. 식생을 자동 이동·삭제하지 않습니다: '+profile['identity']+' / '+(str(row[6]) if len(row)>6 else kind+' '+str(row[:2])))
