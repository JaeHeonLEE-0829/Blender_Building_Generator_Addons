"""Versioned environment kit: authored leaf cards and branched broadleaf meshes.

This does not change the 0.7.4/0.7.5 building vegetation generators. Each reusable
prototype uses metres, base at Z=0 and upright +Z; instance scale is uniform.
"""
import math
import random
from building_creator.generators.geometry import combine,tube
from building_creator.generators.vegetation import painterly


def rock(expression,variant=0):
    rng=random.Random(1337+variant)
    sides,rings=(7,4) if expression=='ANIME' else (18,9)
    vertices=[]
    for j in range(rings):
        t=j/(rings-1);z=t*(.8+variant*.16)
        radius=(1-(2*t-1)**2)**.45*.7+.13
        for i in range(sides):
            angle=i*math.tau/sides
            r=radius*rng.uniform(.84,1.16)
            vertices.append([math.cos(angle)*r,math.sin(angle)*r*.8,z+rng.uniform(-.025,.025)])
    faces=[list(reversed(range(sides)))]
    for j in range(rings-1):
        for i in range(sides):
            a=j*sides+i;b=j*sides+(i+1)%sides;c=b+sides;d=a+sides
            faces.extend([[a,b,c],[a,c,d]] if expression=='REALISTIC' else [[a,b,c,d]])
    faces.append(list(range((rings-1)*sides,rings*sides)))
    return {'vertices':vertices,'faces':faces,'materials':['rock'],'face_materials':[0]*len(faces),'smooth':expression=='REALISTIC'}


def broadleaf(kind,variant=0):
    rng=random.Random(6109+variant*197+('TREE','SHRUB','GRASS').index(kind))
    parts=[];leaves={'vertices':[],'faces':[],'materials':['foliage','foliage_light','foliage_dark'],'face_materials':[]}
    def leaf(center,direction,length,width):
        horizontal=math.hypot(direction[0],direction[1]) or 1
        side=(-direction[1]/horizontal,direction[0]/horizontal,0)
        scale=math.sqrt(sum(v*v for v in direction));axis=[v/scale for v in direction]
        k=len(leaves['vertices'])
        # Folded five-point lanceolate leaf, a real mesh rather than alpha cards.
        for t,w,fold in ((0,0,0),(.46,-width,.025),(1,0,0),(.46,width,.025),(.48,0,.05)):
            leaves['vertices'].append([center[i]+axis[i]*length*t+side[i]*w+(fold if i==2 else 0) for i in range(3)])
        leaves['faces'].extend([[k+a,k+b,k+4] for a,b in ((0,1),(1,2),(2,3),(3,0))])
        leaves['face_materials'].extend([rng.randrange(3)]*4)
    if kind=='GRASS':
        for _ in range(70):
            angle=rng.random()*math.tau;r=rng.random()*.45
            base=[r*math.cos(angle),r*math.sin(angle),0]
            direction=[math.cos(angle)*.45,math.sin(angle)*.45,1]
            leaf(base,direction,rng.uniform(.18,.63),rng.uniform(.008,.018))
    else:
        height=4.4+variant*.45 if kind=='TREE' else .95+variant*.13
        trunk=[(0,0,0),(.06,-.04,height*.42),(.12,.05,height*.8),(0,.1,height)]
        parts.append(tube(trunk,.09 if kind=='TREE' else .025,'bark',9))
        branch_count=20 if kind=='TREE' else 12
        for branch in range(branch_count):
            angle=branch*2.399963+variant*.5;level=.35+.6*(branch+.5)/branch_count
            length=(1.8 if kind=='TREE' else .55)*(1-abs(level-.6))
            start=(.06,0,height*level)
            end=(math.cos(angle)*length,math.sin(angle)*length,height*level+length*.35)
            mid=tuple((a+b)/2 for a,b in zip(start,end))
            parts.append(tube([start,mid,end],.025 if kind=='TREE' else .012,'bark',6))
            for twig in range(5):
                t=.25+twig*.15;base=tuple(start[i]+(end[i]-start[i])*t for i in range(3))
                a=angle+(.65 if twig%2 else -.65)
                tip=(base[0]+math.cos(a)*.45,base[1]+math.sin(a)*.45,base[2]+.22)
                parts.append(tube([base,tip],.009,'bark',5))
                for j in range(8):
                    t=(j+.5)/8;center=tuple(base[i]+(tip[i]-base[i])*t for i in range(3))
                    leaf_angle=a+(1.2 if j%2 else -1.2)
                    leaf(center,[math.cos(leaf_angle),math.sin(leaf_angle),rng.uniform(-.25,.55)],
                         rng.uniform(.13,.23),rng.uniform(.035,.065))
                # Leaf-bearing shoots form a volume at every branch tip. The
                # sparse twig-only version read as a winter tree from midrange.
                for _ in range(28 if kind=='TREE' else 18):
                    a=rng.random()*math.tau;nz=rng.uniform(-1,1);r=math.sqrt(1-nz*nz)
                    normal=[math.cos(a)*r,math.sin(a)*r,nz]
                    radius=rng.uniform(.12,.46 if kind=='TREE' else .26)
                    center=[tip[k]+normal[k]*radius for k in range(3)]
                    leaf(center,normal,rng.uniform(.18,.3),rng.uniform(.045,.085))
    parts.append(leaves);mesh=combine(parts);mesh['smooth']=True
    return mesh


def geometry(kind,expression,variant=0):
    if kind=='ROCK':return rock(expression,variant)
    if expression=='ANIME':return painterly.geometry(kind,variant=variant,quality='STANDARD',planters=False)
    if expression=='REALISTIC':return broadleaf(kind,variant)
    raise ValueError('Unsupported environment kit expression')
