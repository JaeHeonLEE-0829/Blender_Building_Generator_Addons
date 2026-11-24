"""Exact bounded linear wire kits; the Environment owns connection instances."""
from functools import lru_cache
from building_creator.assets.catalog import AssetRegistry,AssetResolver
from building_creator.core.values import stable_id,digest,Transform
from building_creator.assets.living import BINDING_FIELDS

PROFILES={'POWER':{'radius':.0125,'type':'UTILITY.POWER'},'TELECOM':{'radius':.009,'type':'UTILITY.TELECOM'}}
VERSION='1.0.0'

@lru_cache(maxsize=1)
def registry():
    r=AssetRegistry()
    for kind,p in PROFILES.items():
        aid=stable_id('ast','utility-linear-wire-v1',kind);diameter=p['radius']*2
        d={'asset_schema_version':'1.0.0','asset_id':aid,'version':VERSION,'type':'PARAMETRIC_ASSET','semantic':'UTILITY.WIRE.'+kind,'display_name':{'en':kind+' conductor','ko':'전력선' if kind=='POWER' else '통신선'},'source':{'kind':'DECLARATIVE','locator':'building_creator.generators.utility_wires:'+kind},'anchors':[{'anchor_id':stable_id('anc',aid,'start'),'role':'LINE.START','transform':Transform(space='LOCAL').to_dict()}],'ports':[{'port_id':stable_id('port',aid,side),'type':p['type'],'direction':[direction,0,0],'required':True,'transform':Transform((x,0,0),space='LOCAL').to_dict()} for side,x,direction in (('START',0,-1),('END',1,1))],'clearance':[{'clearance_id':stable_id('clr',aid,'service'),'purpose':'MAINTENANCE','shape':'BOX','transform':Transform((.5,0,0),space='LOCAL').to_dict(),'dimensions':[1,.5,.5]}],'compatibility':{**{k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')},'size_range':{'min':[3,diameter,.1],'max':[60,diameter,5]}},'lod':{},'thumbnail':{'mode':'AUTO_STUDIO','path':'derived:utility-wire/'+kind,'profile':'PROP_3Q','version':1},'extensions':{'org.buildingcreator.utility_wire':{'version':VERSION,'radius':p['radius'],'segments':32,'sag_model':'PARABOLIC_POLY','start_origin':True,'forward':'X','up':'Z'}}}
        d['content_hash']=digest(d);r.register(d)
    return r

def resolve(kind,length,drop,binding=None):
    if kind not in PROFILES:raise ValueError('지원하지 않는 전선 자산입니다: '+str(kind))
    p=PROFILES[kind];selected={k:v for k,v in binding.items() if k in BINDING_FIELDS} if binding else {'asset_id':stable_id('ast','utility-linear-wire-v1',kind),'asset_version':VERSION,'binding_mode':'EXACT'}
    if selected.get('binding_mode')!='EXACT':raise ValueError('전선은 명시적으로 고정한 자산 버전을 사용합니다.')
    q=AssetResolver(registry()).resolve({'semantic':'UTILITY.WIRE.'+kind,'dimensions':[length,p['radius']*2,drop]},binding=selected)
    if not q.ok:raise ValueError('전선의 치수·연결 계약을 만족하지 않습니다: '+str(q.reasons))
    d=q.asset.to_dict();d['ports'][1]['transform']['position'][0]=length;d['clearance'][0]['dimensions'][0]=length;d['clearance'][0]['transform']['position'][0]=length/2
    return {'binding':q.binding,'radius':p['radius'],'segments':32,'ports':d['ports'],'anchors':d['anchors'],'clearance':d['clearance'],'size_range':d['compatibility']['size_range']}
