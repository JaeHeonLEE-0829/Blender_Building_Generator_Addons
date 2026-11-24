"""Optional v1 landscape controls; absent keys preserve existing designs exactly."""
import math
from building_creator.core.values import seed_for

DEFAULTS={'vegetation.kind':'MIXED','vegetation.tree_weight':60.,'vegetation.shrub_weight':20.,
          'vegetation.grass_weight':20.,'vegetation.tree_height':1.,'vegetation.tree_width':1.,
          'vegetation.shrub_scale':1.,'vegetation.grass_scale':1.,'vegetation.planter_height':.38,
          'vegetation.seed':0,'vegetation.side':'ALL','vegetation.entrance_space':0.}

def validate(p):
    if p.get('vegetation.controls_version',1)!=1: raise ValueError('Unsupported landscape controls version')
    if p.get('vegetation.kind','MIXED') not in ('MIXED','TREE','SHRUB','GRASS'):
        raise ValueError('Choose trees, shrubs, grass or mixed planting')
    if p.get('vegetation.side','ALL') not in ('ALL','FRONT','BACK','LEFT','RIGHT'):
        raise ValueError('Unknown planting side')
    for field in ('tree_weight','shrub_weight','grass_weight','tree_height','tree_width','shrub_scale','grass_scale','planter_height','entrance_space'):
        key='vegetation.'+field; v=p.get(key,DEFAULTS[key])
        lo,hi=(0,100) if field.endswith('weight') else ((0,20) if field=='entrance_space' else ((.05,1.5) if field=='planter_height' else (.5,2.5)))
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi: raise ValueError(key+' is outside its supported range')
    if p.get('vegetation.kind','MIXED')=='MIXED' and sum(p.get('vegetation.'+k+'_weight',DEFAULTS['vegetation.'+k+'_weight']) for k in ('tree','shrub','grass'))==0:
        raise ValueError('나무·관목·풀 비중 중 하나 이상을 0보다 크게 설정하세요 / Set at least one plant weight above zero')
    if type(p.get('vegetation.seed',0)) is not int or p.get('vegetation.seed',0)<0: raise ValueError('Invalid landscape seed')

def kind(p,rank,index,seed):
    chosen=p.get('vegetation.kind','MIXED')
    if chosen!='MIXED':return chosen
    weights=[p.get('vegetation.'+k+'_weight',DEFAULTS['vegetation.'+k+'_weight']) for k in ('tree','shrub','grass')]
    if weights==[60,20,20]:return ('TREE','TREE','SHRUB','GRASS','TREE')[rank%5]
    cursor=seed_for(seed,'plant-kind',index)/2**64*sum(weights)
    for name,weight in zip(('TREE','SHRUB','GRASS'),weights):
        cursor-=weight
        if cursor<0:return name
    return 'GRASS'

def dimensions(p,kind):
    if kind=='TREE':return p.get('vegetation.tree_width',1.),p.get('vegetation.tree_height',1.)
    value=p.get('vegetation.'+kind.lower()+'_scale',1.)
    return value,value

def reshape(mesh,p):
    """Resize plants independently of their planter; update custom leaf normals too."""
    width,height=dimensions({'vegetation.'+k:v for k,v in p.items()},p['plant_kind'])
    raised=p.get('planters',True); planter_height=p.get('planter_height',.38)
    if width==height==1 and (not raised or planter_height==.38):return mesh
    base=.38 if raised else 0.; delta=planter_height-.38 if raised else 0.
    plant=set(); planter=set()
    for face,mi in zip(mesh['faces'],mesh['face_materials']):
        (planter if mesh['materials'][mi] in ('planter','planter_rim','soil') else plant).update(face)
    for i in plant:
        x,y,z=mesh['vertices'][i];mesh['vertices'][i]=[x*width,y*width,base+(z-base)*height+delta]
    if raised:
        for i in planter:mesh['vertices'][i][2]*=planter_height/.38
    if 'corner_normals' in mesh:
        for fi,mi in enumerate(mesh['face_materials']):
            if mesh['materials'][mi] in ('planter','planter_rim','soil'):continue
            for ni,n in enumerate(mesh['corner_normals'][fi]):
                v=[n[0]/width,n[1]/width,n[2]/height];length=math.sqrt(sum(x*x for x in v))
                if length:mesh['corner_normals'][fi][ni]=[x/length for x in v]
    mesh.setdefault('evidence',{})['landscape_controls_version']=1
    return mesh
