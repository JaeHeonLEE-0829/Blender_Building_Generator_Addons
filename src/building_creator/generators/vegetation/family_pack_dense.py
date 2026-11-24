"""Resource6 foliage correction. Resource5's published geometry stays frozen."""
from copy import deepcopy
import math,random
from building_creator.core.vegetation_catalog import decode
from building_creator.generators.vegetation import family_pack as old
from building_creator.generators.vegetation.painterly import unit,cross
from building_creator.generators.geometry import tube

class Leaves(old._Leaves):
    def add(self,center,axis,length,width,*,grass=False,normal=None):
        # Geometry and shading share the same leaf plane. The previous helper
        # used a horizontal side vector even on a vertical hedge surface.
        normal=unit(normal or cross(axis,(0,0,1)))
        dot=sum(a*b for a,b in zip(axis,normal));axis=unit([axis[i]-normal[i]*dot for i in range(3)])
        side=unit(cross(normal,axis));m=self.mesh;k=len(m['vertices'])
        role=('grass_card' if grass else 'leaf_card') if self.expression=='ANIME' else 'foliage'
        if role not in m['materials']:m['materials'].append(role)
        if self.expression=='ANIME':
            m['vertices'].extend([[center[i]+a*axis[i]*length/2+b*side[i]*width/2 for i in range(3)] for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]);faces=[[k,k+1,k+2,k+3]];uvs=[[[0,0],[1,0],[1,1],[0,1]]]
        else:
            m['vertices'].extend([[center[i]+a*axis[i]*length+b*side[i]*width+fold*normal[i] for i in range(3)] for a,b,fold in ((-.5,0,0),(0,-.5,0),(.5,0,0),(0,.5,0),(0,0,.025))]);faces=[[k+a,k+b,k+4] for a,b in ((0,1),(1,2),(2,3),(3,0))];uvs=[[[0,0],[1,0],[.5,1]] for _ in faces]
        m['faces'].extend(faces);m['face_materials'].extend([m['materials'].index(role)]*len(faces));m['corner_uvs'].extend(uvs);m['corner_normals'].extend([[normal]*len(face) for face in faces]);m['smooth_faces'].extend([True]*len(faces))

def conifer(expression,variant):
    rng=random.Random(72311+variant*139);height=5.2+variant*.25;parts=[tube([[0,0,0],[.03,0,height*.55],[0,.04,height]],.08,'bark',8)];leaves=Leaves(expression)
    # Real closed, lobed needle-bearing shoots support the evergreen volume;
    # surface sprays provide the fine silhouette. ANIME keeps faceted clusters,
    # REALISTIC uses denser smooth shoots and individually folded needles.
    sides=18 if expression=='ANIME' else 32
    for layer in range(6):
        z=1.25+layer*.65;radius=(1.6-layer*.245)*(1+variant*.025);angle=layer*.37+variant*.12
        mesh={'vertices':[],'faces':[],'materials':['foliage_dark','foliage','foliage_light'],'face_materials':[],'smooth':expression=='REALISTIC'}
        for ring,(r,dz) in enumerate(((.38,-.16),(1.,0),(.62,.32),(.05,.91))):
            for i in range(sides):
                a=i*math.tau/sides+angle;lobe=1+.1*math.sin(a*7+layer)+rng.uniform(-.045,.045)
                mesh['vertices'].append([math.cos(a)*radius*r*lobe,math.sin(a)*radius*r*lobe,z+dz+rng.uniform(-.035,.035)])
        mesh['faces'].append(list(reversed(range(sides))));mesh['face_materials'].append(0)
        for ring in range(3):
            for i in range(sides):
                a=ring*sides+i;b=ring*sides+(i+1)%sides;c=b+sides;d=a+sides
                faces=[[a,b,c,d]] if expression=='ANIME' else [[a,b,c],[a,c,d]]
                mesh['faces'].extend(faces);mesh['face_materials'].extend([1 if ring<2 else 2]*len(faces))
        mesh['faces'].append(list(range(3*sides,4*sides)));mesh['face_materials'].append(1);parts.append(mesh)
        for _ in range(210 if expression=='ANIME' else 360):
            a=rng.random()*math.tau;r=radius*rng.uniform(.55,1.02);level=z+(1-r/radius)*.8+rng.uniform(-.05,.12);normal=unit([math.cos(a),math.sin(a),.6])
            leaves.add([r*math.cos(a),r*math.sin(a),level],[-math.sin(a),math.cos(a),.25],rng.uniform(.19,.31),.11 if expression=='ANIME' else .045,normal=normal)
    parts.append(leaves.mesh);return old._merge(parts)

def hedge(expression,variant):
    rng=random.Random(54901+variant*173);height=1.05+variant*.08;leaves=Leaves(expression)
    parts=[tube([[x,0,0],[x*.8,0,height*.85]],.025,'bark',5) for x in (-.45,0,.45)]
    for i in range(1300 if expression=='ANIME' else 1900):
        # Jittered shell and interior leaves; no empty planar wire cage.
        side=i%7;u,v=rng.uniform(-1,1),rng.random();j=rng.uniform(-.045,.045)
        if side<2:center=[(-.76 if side==0 else .76)+j,u*.42,.18+v*(height-.18)];normal=unit([-1 if side==0 else 1,rng.uniform(-.3,.3),rng.uniform(-.1,.3)])
        elif side<4:center=[u*.76,(-.42 if side==2 else .42)+j,.18+v*(height-.18)];normal=unit([rng.uniform(-.3,.3),-1 if side==2 else 1,rng.uniform(-.1,.3)])
        elif side<6:center=[u*.76,(v*2-1)*.42,height+j];normal=unit([rng.uniform(-.3,.3),rng.uniform(-.3,.3),1])
        else:center=[u*.68,(v*2-1)*.34,rng.uniform(.2,height)];a=rng.random()*math.tau;normal=unit([math.cos(a),math.sin(a),rng.uniform(-.4,.4)])
        a=rng.random()*math.tau;axis=[math.cos(a),math.sin(a),rng.uniform(.3,1.)]
        leaves.add(center,axis,.23 if expression=='ANIME' else .18,.17 if expression=='ANIME' else .12,normal=normal)
    parts.append(leaves.mesh);return old._merge(parts)

def reeds(expression,variant):
    rng=random.Random(85117+variant*193);leaves=Leaves(expression);parts=[]
    for i in range(12+variant*2):
        a=rng.random()*math.tau;r=rng.random()*.3;x,y=r*math.cos(a),r*math.sin(a);height=rng.uniform(.9,1.45)+variant*.08
        parts.append(tube([[x,y,0],[x+.03,y,height]],.012,'foliage',5))
        for j in range(6):
            b=a+j*2.399963;z=height*(.18+j*.105);axis=[math.cos(b)*.7,math.sin(b)*.7,.5];normal=unit([-math.sin(b),math.cos(b),.25])
            leaves.add([x+math.cos(b)*.16,y+math.sin(b)*.16,z+.08],axis,.48,.065,grass=True,normal=normal)
        parts.append(tube([[x+.03,y,height-.13],[x+.03,y,height+.04]],.027,'bark',6))
    parts.append(leaves.mesh);return old._merge(parts)

def geometry(kind,expression,index=0):
    family,variant=decode(kind,index)
    if expression not in ('ANIME','REALISTIC'):raise ValueError('지원하지 않는 식생 표현입니다.')
    if family!=1 or kind=='ROCK':return old.geometry(kind,expression,index)
    mesh={'TREE':conifer,'SHRUB':hedge,'GRASS':reeds}[kind](expression,variant)
    mesh.setdefault('evidence',{}).update(environment_family_version=6,kind=kind,family=old.FAMILIES[kind][family][0],variant=variant,expression=expression)
    mesh['foliage_wind']=0.;return mesh
