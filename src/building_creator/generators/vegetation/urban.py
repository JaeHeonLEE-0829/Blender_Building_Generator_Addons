"""Original stylized urban planting modules, shared by a small variant palette."""
import math
import random

from building_creator.generators.geometry import box, tube, combine


def crown(center, radii, seed, material='foliage', low=False):
    """Closed, irregular leaf masses with broad planes and a softened silhouette."""
    rng=random.Random(seed)
    sides,rings=(7,3) if low else (10,5)
    vertices=[[center[0],center[1],center[2]-radii[2]]]
    for ring in range(1,rings+1):
        latitude=-math.pi/2+math.pi*ring/(rings+1)
        for side in range(sides):
            angle=math.tau*side/sides+(ring%2)*.11
            noise=rng.uniform(.9,1.1)
            vertices.append([center[0]+math.cos(angle)*math.cos(latitude)*radii[0]*noise,
                             center[1]+math.sin(angle)*math.cos(latitude)*radii[1]*noise,
                             center[2]+math.sin(latitude)*radii[2]*rng.uniform(.95,1.05)])
    vertices.append([center[0],center[1],center[2]+radii[2]])
    faces=[[0,1+(i+1)%sides,1+i] for i in range(sides)]
    for ring in range(rings-1):
        for i in range(sides):
            a=1+ring*sides+i; b=1+ring*sides+(i+1)%sides
            faces.append([a,b,b+sides,a+sides])
    last=1+(rings-1)*sides
    faces.extend([[last+i,last+(i+1)%sides,len(vertices)-1] for i in range(sides)])
    return {'vertices':vertices,'faces':faces,'material':material}


def planter(width=1.65,depth=1.65):
    return [box((width,depth,.12),(0,0,.06),'planter'),
            box((width-.12,depth-.12,.22),(0,0,.19),'planter'),
            box((width+.05,depth+.05,.09),(0,0,.32),'planter_rim'),
            box((width-.13,depth-.13,.025),(0,0,.378),'soil')]


def grass(center,seed,low=False):
    rng=random.Random(seed); parts=[]
    for index in range(5 if low else 9):
        angle=index*2.4; height=rng.uniform(.18,.44)
        x,y,z=center; dx,dy=math.cos(angle),math.sin(angle)
        base=[x+dx*.035,y+dy*.035,z]
        tip=[x+dx*.15,y+dy*.15,z+height]
        vertices=[[base[0]-dy*.035,base[1]+dx*.035,z],
                  [base[0]+dy*.035,base[1]-dx*.035,z],
                  [tip[0],tip[1],tip[2]], [base[0]+dx*.035,base[1]+dy*.035,z+.06]]
        parts.append({'vertices':vertices,'faces':[[0,1,2],[1,3,2],[3,0,2],[0,3,1]],
                      'material':'foliage_light' if index%3==0 else 'foliage'})
    return parts


def geometry(kind='TREE',variant=0,quality='STANDARD',planters=True):
    if kind not in ('TREE','SHRUB','GRASS') or variant not in range(3):
        raise ValueError('Unknown urban planting module')
    if quality not in ('STANDARD','LOW'):
        raise ValueError('Unknown landscape detail level')
    low=quality=='LOW'; parts=planter() if planters else []
    if kind=='TREE':
        stems=[[[0,0,.37],[.06,-.025,1.25],[-.06,.04,2.2]],
               [[0,0,.37],[-.08,0,1.3],[.05,.03,2.6]],
               [[0,0,.37],[.08,.03,1.25],[.18,-.04,2.35]]]
        parts.append(tube(stems[variant],.095,'bark',sides=7))
        layouts=[
            [(-.62,.04,2.45,.68,.65,.67),(.55,.13,2.55,.72,.64,.75),
             (.03,-.5,2.7,.7,.65,.72),(.04,.4,2.92,.7,.67,.72),(-.12,0,3.3,.69,.64,.65)],
            [(-.3,.04,2.4,.5,.53,.7),(.36,.04,2.7,.55,.52,.75),
             (0,-.25,3.1,.56,.58,.72),(.03,.15,3.62,.51,.55,.65)],
            [(-.64,-.05,2.55,.68,.66,.65),(.63,.1,2.7,.68,.65,.65),
             (.1,-.53,2.85,.63,.64,.63),(-.1,.43,3.08,.65,.68,.64),(.1,0,3.35,.62,.63,.6)]]
        for i,(x,y,z,rx,ry,rz) in enumerate(layouts[variant]):
            parts.append(tube([[.02,0,1.45],[x*.8,y*.8,z]],.035,'bark',sides=5))
            role=('foliage_dark','foliage','foliage','foliage','foliage_light')[i]
            parts.append(crown((x,y,z),(rx,ry,rz),variant*101+i,role,low))
        for i,(x,y) in enumerate(((-.55,-.5),(.5,.48),(.52,-.52))):
            parts.extend(grass((x,y,.39),variant*9+i,low))
    elif kind=='SHRUB':
        for i,(x,y,z) in enumerate(((-.4,0,.78),(.4,-.2,.82),(.14,.38,.94))):
            parts.append(crown((x,y,z),(.49,.47,.46+variant*.05),variant*31+i,
                               ('foliage_dark','foliage','foliage_light')[i],low))
        for i in range(3):
            parts.extend(grass((-.6+i*.55,-.57,.39),variant*17+i,low))
    else:
        for i in range(7 if not low else 4):
            angle=i*2.4; radius=.18+.06*i
            parts.extend(grass((math.cos(angle)*radius,math.sin(angle)*radius,.39),variant*41+i,low))
        for i in range(3):
            parts.append(crown((-.4+i*.4,.32,.63),(.2,.23,.22),variant*3+i,'foliage_light',True))
    result=combine(parts)
    if not planters:
        for v in result['vertices']:v[2]=max(0,v[2]-.38)
    result['smooth_faces']=[result['materials'][i].startswith('foliage') and kind!='GRASS'
                            for i in result['face_materials']]
    result['evidence']={'urban_planting_version':1,'plant_kind':kind,'variant':variant,'quality':quality,
                        'source_mesh_family':f'{kind}.{variant}.{quality}'}
    return result


def validate_style(parameters):
    style=parameters.get('vegetation.style','CLASSIC')
    if style not in ('CLASSIC','URBAN','PAINTERLY'):
        raise ValueError('Unknown vegetation style')
    for key,low,high,default in (('vegetation.scale',.25,3,1),('vegetation.variation',0,.35,.18)):
        value=parameters.get(key,default)
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
            raise ValueError(key+' is outside its supported range')
    if parameters.get('vegetation.palette','CITY') not in ('CITY','GARDEN','AUTUMN'):
        raise ValueError('Unknown planting palette')
    return style
