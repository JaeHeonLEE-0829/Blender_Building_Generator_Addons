"""Deterministic three-dimensional leaf cards with ellipsoid-derived shading normals.

No camera dependency: crossed/radial cards retain a silhouette from multiple views.
The Blender adapter supplies an editable brush-mask material and optional live wind.
"""
import math
import random
from building_creator.generators.geometry import tube, combine
from building_creator.generators.vegetation.urban import planter


def unit(v):
    length=math.sqrt(sum(x*x for x in v))
    return [x/length for x in v]


def cross(a,b):
    return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]


def geometry(kind='TREE',variant=0,quality='STANDARD',density=1.,wind=0.,planters=True):
    if kind not in ('TREE','SHRUB','GRASS') or variant not in range(3) or quality not in ('LOW','STANDARD'):
        raise ValueError('Unsupported painterly vegetation')
    if not .4<=density<=2 or not 0<=wind<=.25:
        raise ValueError('Foliage density/wind outside supported range')
    rng=random.Random(9107+variant*271+('TREE','SHRUB','GRASS').index(kind)*47)
    parts=planter(1.4,1.4) if planters else []
    base=.39 if planters else 0.
    if kind=='TREE':
        lean=(-.11,.14,.04)[variant]
        parts.append(tube([[0,0,.22],[lean*.4,0,1.25],[lean,.06,2.25],[lean-.12,.1,3.15]],.075,'bark',7))
        for i in range(4):
            angle=i*math.pi/2+variant*.4
            parts.append(tube([[math.cos(angle)*.22,math.sin(angle)*.22,base+.025],
                               [0,0,base+.32]],.035,'bark',6))
        layouts=[
            [(-.53,.03,2.55,.64,.63,.48),(.48,.12,2.89,.72,.63,.55),(-.2,-.3,3.34,.8,.7,.55),(.07,.2,3.82,.61,.58,.37)],
            [(-.54,.1,2.72,.72,.67,.54),(.56,-.13,3.15,.7,.61,.53),(-.2,-.1,3.61,.79,.65,.5)],
            [(-.57,.1,2.55,.67,.67,.48),(.48,.2,2.67,.72,.62,.48),(0,-.25,3.17,.9,.73,.54),(.07,.13,3.75,.68,.58,.43)]]
        clusters=layouts[variant]
        for x,y,z,*_ in clusters:
            parts.append(tube([[lean*.4,0,1.45],[x*.55,y*.65,z-.48],[x,y,z]],.035,'bark',6))
    elif kind=='SHRUB':
        clusters=[(-.4,.04,.66,.49,.53,.32),(.35,.12,.8,.5,.52,.35),(0,-.26,.96,.5,.5,.38)]
        if not planters:
            clusters=[(x,y,z-.28,rx,ry,rz) for x,y,z,rx,ry,rz in clusters]
    else:
        clusters=[]
    mesh=combine(parts)
    # Face-corner UVs and normals are part of the plan, not hidden Blender state.
    mesh['corner_uvs']=[[[0,0] for _ in face] for face in mesh['faces']]
    mesh['corner_normals']=[[[0,0,0] for _ in face] for face in mesh['faces']]
    mesh['smooth_faces']=[False]*len(mesh['faces'])
    for role in ('leaf_card','grass_card'):
        mesh['materials'].append(role)
    def card(center,u,v,normal,size,role):
        start=len(mesh['vertices'])
        mesh['vertices'].extend([[center[k]+a*u[k]*size[0]/2+b*v[k]*size[1]/2 for k in range(3)]
                                for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))])
        mesh['faces'].append([start+i for i in range(4)])
        mesh['face_materials'].append(mesh['materials'].index(role))
        mesh['corner_uvs'].append([[0,0],[1,0],[1,1],[0,1]])
        mesh['corner_normals'].append([normal]*4)
        mesh['smooth_faces'].append(True)
    count=max(12,int((38 if quality=='LOW' else 86)*density))
    for x,y,z,rx,ry,rz in clusters:
        for j in range(count):
            # Low discrepancy sphere distribution, then small deterministic breakup.
            nz=1-2*(j+.5)/count
            phi=j*2.3999632297+rng.uniform(-.18,.18)
            radial=math.sqrt(1-nz*nz)
            n=[radial*math.cos(phi),radial*math.sin(phi),nz]
            # Uneven lobes and sparse tips interrupt the old smooth ellipsoid edge.
            r=rng.uniform(.48,.75) if j%6==0 else rng.uniform(.76,1.02)
            r*=.91+.09*math.sin(phi*3.0+z)
            center=[x+n[0]*rx*r,y+n[1]*ry*r,z+n[2]*rz*r]
            # Mix outward-facing and upright cards to avoid a flattened billboard.
            normal=unit([n[0],n[1],n[2]*.55+.35])
            facing=unit([n[0],n[1],n[2]*.6+.08])
            u=unit(cross((0,0,1) if abs(facing[2])<.95 else (0,1,0),facing))
            v=cross(facing,u)
            size=rng.uniform(.29,.47)
            # Rotate leaf sprigs within each card to avoid aligned brush stamps.
            spin=rng.uniform(-.8,.8)
            a=[u[k]*math.cos(spin)+v[k]*math.sin(spin) for k in range(3)]
            b=[v[k]*math.cos(spin)-u[k]*math.sin(spin) for k in range(3)]
            card(center,a,b,normal,(size*rng.uniform(.8,1.15),size),'leaf_card')
    tufts=(max(4,int((10 if quality=='LOW' else 24)*density)) if kind=='GRASS' else 5)
    for i in range(tufts):
        x,y=rng.uniform(-.52,.52),rng.uniform(-.52,.52)
        height=rng.uniform(.26,.67) if kind=='GRASS' else rng.uniform(.2,.35)
        for j in range(3):
            angle=j*math.pi/3+rng.random()*.3
            card([x,y,base+height/2],[math.cos(angle),math.sin(angle),0],[0,0,1],
                 unit([math.cos(angle)*.2,math.sin(angle)*.2,1]),(.3,height),'grass_card')
    mesh['evidence']={'painterly_foliage_version':2,'plant_kind':kind,'variant':variant,
                      'quality':quality,'leaf_cards':len(clusters)*count,'normal_source':'ELLIPSOID',
                      'silhouette':'SERRATED_LANCE_SPRIGS',
                      'camera_facing':False,'source_mesh_family':f'painterly.v2.{kind}.{variant}.{quality}'}
    mesh['foliage_wind']=wind
    return mesh
