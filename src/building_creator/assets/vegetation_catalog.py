"""Finite built-in vegetation on the existing versioned Asset contract.

The scatter row remains authoritative; the resource version selects this
immutable catalog. There is no second placement or distribution document.
"""
from functools import lru_cache
from building_creator.assets.catalog import AssetRegistry,AssetResolver
from building_creator.core.values import stable_id,digest,Transform
from building_creator.core.vegetation_catalog import entries,FAMILIES,encode

VERSION='1.1.0'

def identity(kind,expression,family,variant):
    encode(kind,family,variant)
    if expression not in ('ANIME','REALISTIC'):raise ValueError('지원하지 않는 식생 표현입니다.')
    return stable_id('ast','vegetation-families-v5',kind,expression,FAMILIES[kind][family][0],variant)

@lru_cache(maxsize=4)
def registry(expression,resource_version=6):
    if resource_version not in (5,6):raise ValueError('지원하지 않는 식생 자원 카탈로그입니다.')
    if resource_version==5:from building_creator.generators.vegetation.family_pack import geometry
    else:from building_creator.generators.vegetation.family_pack_dense import geometry
    version='1.0.0' if resource_version==5 else VERSION
    from building_creator.assets.spatial import bounds
    result=AssetRegistry()
    for kind,family,variant in entries():
        aid=identity(kind,expression,family,variant);mesh=geometry(kind,expression,encode(kind,family,variant));lo,hi=bounds(mesh['vertices']);size=[hi[i]-lo[i] for i in range(3)]
        value={'asset_schema_version':'1.0.0','asset_id':aid,'version':version,'type':'PARAMETRIC_ASSET','semantic':'ENVIRONMENT.VEGETATION.'+kind,
               'display_name':{'ko':FAMILIES[kind][family][1]+' · '+str(variant+1),'en':kind+' '+FAMILIES[kind][family][0]+' '+str(variant+1)},
               'source':{'kind':'DECLARATIVE','locator':('building_creator.generators.vegetation.family_pack' if resource_version==5 else 'building_creator.generators.vegetation.family_pack_dense')+':'+kind+':'+expression+':'+str(encode(kind,family,variant))},
               'anchors':[{'anchor_id':stable_id('anc',aid,'root'),'role':'GROUND.ORIGIN','transform':Transform(space='ASSET').to_dict()}],
               'ports':[{'port_id':stable_id('port',aid,'root'),'type':'GROUND.CONTACT','direction':[0,0,-1],'required':True,'transform':Transform(space='ASSET').to_dict()}],
               'clearance':[{'clearance_id':stable_id('clr',aid,'body'),'purpose':'MAINTENANCE','shape':'BOX','transform':Transform(tuple((lo[i]+hi[i])/2 for i in range(3)),space='ASSET').to_dict(),'dimensions':size}],
               'compatibility':{**{k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','required_capabilities')},'render_styles':[expression],'size_range':{'min':size,'max':size}},
               'lod':{},'thumbnail':{'mode':'AUTO_STUDIO','path':'derived:vegetation/'+aid,'profile':'PROP_3Q','version':1},
               'extensions':{'org.buildingcreator.vegetation_resource':{'version':version,'resource_version':resource_version,'kind':kind,'family':FAMILIES[kind][family][0],'variant':variant,'expression':expression,'geometry_hash':digest(mesh),'bounds':[lo,hi],'origin':'GROUND','up':'Z','sizing':'AUTHORED_UNIT_UNIFORM_INSTANCE_SCALE'}}}
        value['content_hash']=digest(value);result.register(value)
    return result

def resolve(kind,expression,family,variant,resource_version=6):
    version='1.0.0' if resource_version==5 else VERSION
    aid=identity(kind,expression,family,variant);reg=registry(expression,resource_version);asset=reg.get(aid,version).to_dict()
    answer=AssetResolver(reg).resolve({'semantic':asset['semantic'],'render_style':expression,'dimensions':asset['compatibility']['size_range']['min']},binding={'asset_id':aid,'asset_version':version,'binding_mode':'EXACT'})
    if not answer.ok:raise ValueError('식생 자산 계약을 만족하지 않습니다: '+str(answer.reasons))
    return answer.asset.to_dict(),answer.binding
