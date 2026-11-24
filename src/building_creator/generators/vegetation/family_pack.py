"""Finite approved kit: 3 trees, 2 shrubs, 2 grasses, 4 rocks; 3 variants each.

Family0 returns the existing environment-pack geometry without any change.
The old0.7.4/0.7.5 painterly/urban generators are never modified by this kit.
"""
from copy import deepcopy
import math
import random
from building_creator.core.vegetation_catalog import FAMILIES,decode
from building_creator.generators.geometry import combine,tube
from building_creator.generators.vegetation import environment_pack as legacy
from building_creator.generators.vegetation.painterly import unit,cross


def _merge(parts):
    result=combine(parts)
    if any('corner_uvs' in p for p in parts):
        result['corner_uvs']=[v for p in parts for v in p.get('corner_uvs',[[[0,0] for _ in face] for face in p['faces']])]
        result['corner_normals']=[v for p in parts for v in p.get('corner_normals',[[[0,0,0] for _ in face] for face in p['faces']])]
    result['smooth_faces']=[v for p in parts for v in p.get('smooth_faces',[p.get('smooth',False)]*len(p['faces']))]
    return result


def _shift(mesh,scale,offset):
    result=deepcopy(mesh)
    result['vertices']=[[p[i]*scale+offset[i] for i in range(3)] for p in mesh['vertices']]
    return result


class _Leaves:
    def __init__(self,expression):
        self.expression=expression
        self.mesh={'vertices':[],'faces':[],'materials':[],'face_materials':[],'corner_uvs':[],'corner_normals':[],'smooth_faces':[]}

    def add(self,center,axis,length,width,*,grass=False,normal=None):
        axis=unit(axis);side=unit(cross((0,0,1) if abs(axis[2])<.95 else (0,1,0),axis));normal=unit(normal or cross(axis,side))
        m=self.mesh;k=len(m['vertices']);role=('grass_card' if grass else 'leaf_card') if self.expression=='ANIME' else 'foliage'
        if role not in m['materials']:m['materials'].append(role)
        if self.expression=='ANIME':
            m['vertices'].extend([[center[i]+a*axis[i]*length/2+b*side[i]*width/2 for i in range(3)] for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]);faces=[[k,k+1,k+2,k+3]];uvs=[[[0,0],[1,0],[1,1],[0,1]]]
        else:
            m['vertices'].extend([[center[i]+a*axis[i]*length+b*side[i]*width+(fold if i==2 else 0) for i in range(3)] for a,b,fold in ((-.5,0,0),(0,-.5,0),(.5,0,0),(0,.5,0),(0,0,.025))]);faces=[[k+a,k+b,k+4] for a,b in ((0,1),(1,2),(2,3),(3,0))];uvs=[[[0,0],[1,0],[.5,1]] for _ in faces]
        m['faces'].extend(faces);m['face_materials'].extend([m['materials'].index(role)]*len(faces));m['corner_uvs'].extend(uvs);m['corner_normals'].extend([[normal]*len(face) for face in faces]);m['smooth_faces'].extend([True]*len(faces))


def _conifer(expression,variant):
    rng=random.Random(72311+variant*139);height=5.2+variant*.25;leaves=_Leaves(expression)
    parts=[tube([[0,0,0],[.03,0,height*.55],[0,.04,height]],.08,'bark',8)]
    for layer in range(5):
        z=1.6+layer*.68;radius=1.55-layer*.26
        for branch in range(8):
            a=branch*math.tau/8+layer*.37+variant*.12;end=[math.cos(a)*radius,math.sin(a)*radius,z+.25]
            parts.append(tube([[0,0,z-.2],end],.018,'bark',5))
        for _ in range(100 if expression=='ANIME' else 145):
            a=rng.random()*math.tau;r=radius*math.sqrt(rng.random());level=z+.7*(1-r/radius)+rng.uniform(-.08,.08)
            leaves.add([r*math.cos(a),r*math.sin(a),level],[math.cos(a),math.sin(a),-.25],rng.uniform(.24,.4),.1 if expression=='ANIME' else .035,normal=[math.cos(a),math.sin(a),.5])
    parts.append(leaves.mesh);return _merge(parts)


def _multistem(expression,variant):
    parts=[]
    for i in range(3):
        a=i*math.tau/3+variant*.18
        parts.append(_shift(legacy.geometry('TREE',expression,(variant+i)%3),.55+i*.035,[math.cos(a)*.65,math.sin(a)*.65,0]))
    return _merge(parts)


def _hedge(expression,variant):
    rng=random.Random(54901+variant*173);leaves=_Leaves(expression);height=1.05+variant*.08
    parts=[tube([[x,0,0],[x*.8,0,height*.85]],.025,'bark',5) for x in (-.45,0,.45)]
    for i in range(340):
        side=i%5;u,v=rng.uniform(-1,1),rng.random()
        if side<2:center=[-.82 if side==0 else .82,u*.48,.18+v*(height-.18)];normal=[-1 if side==0 else 1,0,.2]
        elif side<4:center=[u*.82,-.48 if side==2 else .48,.18+v*(height-.18)];normal=[0,-1 if side==2 else 1,.2]
        else:center=[u*.82,(v*2-1)*.48,height];normal=[.2,0,1]
        leaves.add(center,[normal[1]+.2,-normal[0],rng.uniform(-.25,.6)],.22,.15,normal=normal)
    parts.append(leaves.mesh);return _merge(parts)


def _reeds(expression,variant):
    rng=random.Random(85117+variant*193);leaves=_Leaves(expression);parts=[]
    for i in range(12+variant*2):
        a=rng.random()*math.tau;r=rng.random()*.35;x,y=r*math.cos(a),r*math.sin(a);height=rng.uniform(.9,1.45)+variant*.08
        parts.append(tube([[x,y,0],[x+.03,y,height]],.012,'foliage',5))
        for j in range(6):
            b=a+j*2.399963;z=height*(.18+j*.105)
            leaves.add([x+math.cos(b)*.13,y+math.sin(b)*.13,z+.08],[math.cos(b),math.sin(b),.5],.36,.045,grass=True,normal=[math.cos(b),math.sin(b),.3])
    parts.append(leaves.mesh);return _merge(parts)


def _rock(expression,family,variant):
    base=legacy.geometry('ROCK',expression,variant)
    if family in (1,2):
        mesh=deepcopy(base);scale=(1.1,1.05,.3) if family==1 else (.43,.55,1.9)
        mesh['vertices']=[[p[i]*scale[i] for i in range(3)] for p in base['vertices']]
    else:
        mesh=_merge([_shift(legacy.geometry('ROCK',expression,(variant+i)%3),.4+i*.04,offset) for i,offset in enumerate(([-.42,-.12,0],[.4,-.15,0],[0,.4,0]))])
    # All new rock families stay inside the existing conservative1m plant
    # envelope. This is an authored unit dimension, not a runtime fit/shrink.
    radius=max(math.hypot(*p[:2]) for p in mesh['vertices'])
    if radius>.95:
        for p in mesh['vertices']:p[0]*=.95/radius;p[1]*=.95/radius
    mesh['smooth']=expression=='REALISTIC';return mesh


def geometry(kind,expression,index=0):
    family,variant=decode(kind,index)
    if expression not in ('ANIME','REALISTIC'):raise ValueError('지원하지 않는 식생 표현입니다.')
    if family==0:return legacy.geometry(kind,expression,variant)
    mesh=(_conifer(expression,variant) if family==1 else _multistem(expression,variant)) if kind=='TREE' else _hedge(expression,variant) if kind=='SHRUB' else _reeds(expression,variant) if kind=='GRASS' else _rock(expression,family,variant)
    mesh.setdefault('evidence',{}).update(environment_family_version=5,kind=kind,family=FAMILIES[kind][family][0],variant=variant,expression=expression)
    mesh['foliage_wind']=0.;return mesh
