"""Parametric pedestrian crossing kit, ground start / +X travel / +Z up."""
from functools import lru_cache
from building_creator.assets.catalog import AssetRegistry,AssetResolver
from building_creator.core.values import stable_id,digest,Transform

VERSION='1.0.0'

@lru_cache(maxsize=1)
def registry():
    result=AssetRegistry();aid=stable_id('ast','road-crossing-v1','ZEBRA')
    data={'asset_schema_version':'1.0.0','asset_id':aid,'version':VERSION,'type':'PARAMETRIC_ASSET','semantic':'ROAD.PEDESTRIAN_CROSSING',
          'display_name':{'en':'Zebra crossing with curb ramps','ko':'접근 경사 연결 횡단보도'},'source':{'kind':'DECLARATIVE','locator':'building_creator.generators.road_crossings:ZEBRA'},
          'anchors':[{'anchor_id':stable_id('anc',aid,'start'),'role':'GROUND.START','transform':Transform(space='LOCAL').to_dict()}],
          'ports':[{'port_id':stable_id('port',aid,key),'type':'PEDESTRIAN.ACCESS','direction':direction,'required':True,'transform':Transform((x,0,0),space='LOCAL').to_dict()} for key,x,direction in [('START',0,[-1,0,0]),('END',1,[1,0,0])]],
          'clearance':[{'clearance_id':stable_id('clr',aid,'walk'),'purpose':'ACCESS','shape':'BOX','transform':Transform((.5,0,1.025),space='LOCAL').to_dict(),'dimensions':[1,1,2.35]}],
          'compatibility':{**{k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')},'size_range':{'min':[3.5,1.2,.15],'max':[40,5,.15]}},
          'lod':{},'thumbnail':{'mode':'AUTO_STUDIO','path':'derived:road/ZEBRA','profile':'PROP_3Q','version':1},
          'extensions':{'org.buildingcreator.road_crossing':{'version':VERSION,'origin':'GROUND_START','forward':'X','up':'Z','stripe_width':.45,'stripe_gap':.45,'paint_thickness':.004}}}
    data['content_hash']=digest(data);result.register(data);return result

def resolve(length,width,binding=None):
    # The public common binding schema is closed. Validate every known field
    # through it, while the Environment instance retains opaque provider fields
    # unchanged and protects them from deletion. They cannot choose another
    # asset because exact asset/version/content identity is still verified.
    selected={k:v for k,v in binding.items() if k in {'asset_id','asset_version','content_hash','binding_mode','resolver_score'}} if binding else None
    aid=stable_id('ast','road-crossing-v1','ZEBRA');found=AssetResolver(registry()).resolve({'semantic':'ROAD.PEDESTRIAN_CROSSING','dimensions':[length,width,.15]},binding=selected or {'asset_id':aid,'asset_version':VERSION,'binding_mode':'EXACT'})
    if not found.ok:raise ValueError('횡단보도 자산의 실제 치수·연결 계약을 만족하지 않습니다: '+str(found.reasons))
    data=found.asset.to_dict()
    for p in data['anchors']+data['ports']:p['transform']['position'][0]*=length
    for c in data['clearance']:c['dimensions'][:2]=[length,width];c['transform']['position'][0]=length/2
    return {'binding':found.binding,'anchors':data['anchors'],'ports':data['ports'],'clearance':data['clearance'],'size_range':data['compatibility']['size_range']}
