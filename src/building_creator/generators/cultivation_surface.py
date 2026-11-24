"""Conforming soil/dikes/crop rows clipped to an authored simple parcel."""
import math,random
from building_creator.core.cultivation import record,ROW_VERSION
from building_creator.core.cultivation_surface import inset,pieces,height,planting,row_frame
from building_creator.core.environment import bounds_of
from building_creator.core.values import seed_for
from building_creator.generators.geometry import combine


def patch(polygon,surface,bottom,top,material):
    from building_creator.generators.environment import _conforming_surface
    vertices=[];indices={};polygons=[]
    def index(p):
        key=tuple(round(x,10) for x in p[:2])
        if key not in indices:
            indices[key]=len(vertices);vertices.append([*p[:2],height(surface,*p[:2])])
        return indices[key]
    for piece in pieces(polygon,surface):polygons.append([index(p) for p in piece])
    if not polygons:return None,[],[]
    faces=_conforming_surface(vertices,polygons,index,2.)
    edges={}
    for face in faces:
        for a,b in zip(face,face[1:]+face[:1]):
            key=min(a,b),max(a,b)
            if key in edges:edges.pop(key)
            else:edges[key]=(a,b)
    n=len(vertices);support=[list(p) for p in vertices]
    vertices=[[x,y,z+offset] for offset in (bottom,top) for x,y,z in support]
    geometry={'vertices':vertices,'faces':[[i+n for i in face] for face in faces]+[list(reversed(face)) for face in faces]+[[a,b,b+n,a+n] for a,b in edges.values()],'material':material}
    boundary=[[vertices[a+n],vertices[b+n]] for a,b in edges.values()]
    return geometry,support,boundary


def geometry(parcel,expression,surface,*,blockout=False):
    from building_creator.core.regions import area,validate_polygon
    v=record(parcel);poly=parcel['polygon'];inner=inset(poly,v['dike_width']);inside,rows,plants=planting(parcel)
    soil,support,boundary=patch(poly,surface,0.,.035,'farm_soil');parts=[soil]
    for i,(a,b) in enumerate(zip(poly,poly[1:]+poly[:1])):
        ring=[a,b,inner[(i+1)%len(inner)],inner[i]]
        if abs(area(ring))<1e-10:continue
        validate_polygon(ring)
        part,_,_=patch(ring,surface,.035,.035+v['dike_height'],'farm_dike')
        if part:parts.append(part)
    roots=[];root_indices=[]
    if not blockout:
        to_row,from_row=row_frame(parcel);x0,y0,x1,y1=bounds_of([to_row(p) for p in inside])
        from building_creator.core.regions import triangles
        from building_creator.core.ground_surface import clip_halfplane,polygon_area
        for x in rows:
            # Intersect with each finite polygon triangle; no straight row
            # bridges an omitted concave notch or another owner's land.
            strip=[from_row(p) for p in ((x-.10,y0),(x+.10,y0),(x+.10,y1),(x-.10,y1))]
            for tri in triangles(inside):
                p=list(strip)
                for a,b in zip(tri,tri[1:]+tri[:1]):p=clip_halfplane(p,a,b)
                if polygon_area(p)<=1e-10:continue
                part,_,_=patch(p,surface,.035,.105,'farm_soil')
                if part:parts.append(part)
        root_offset=sum(len(p['vertices']) for p in parts)
        for i,j,x,y in plants:
            rng=random.Random(seed_for(v['seed'],'cultivation',i,j));top=v['crop_height']*(.9+rng.random()*.2);z=height(surface,x,y)+.105;roots.append([x,y,z])
            blades=3 if expression=='ANIME' else 5;radius=.16 if expression=='ANIME' else .11;verts=[];faces=[]
            for k in range(blades):
                a=k*2*math.pi/blades+rng.random()*.3+(v['row_yaw'] if v['version']==ROW_VERSION else 0.);dx,dy=math.cos(a),math.sin(a);index=len(verts)
                verts.extend([[x,y,z],[x+dx*radius-dy*.035,y+dy*radius+dx*.035,z+top*.6],[x+dx*radius*1.6,y+dy*radius*1.6,z+top],[x+dx*radius+dy*.035,y+dy*radius-dx*.035,z+top*.6]])
                faces.append([index,index+1,index+2,index+3])
            root_indices.append(root_offset);root_offset+=len(verts);parts.append({'vertices':verts,'faces':faces,'material':'farm_crop'})
    result=combine(parts);result.update(kind='ENV_MESH',cultivation=True,rows=len(rows),crop_count=len(roots),support_points=support,crop_roots=roots,crop_root_indices=root_indices,boundary_segments=boundary,support_mode='TERRAIN')
    return result
