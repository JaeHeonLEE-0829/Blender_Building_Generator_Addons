"""Fixed design-vehicle clearance rules using the existing public Asset model.

These are explicit engineering envelopes, not claims about every real vehicle.
They supply no visible vehicle or automatic route/traffic simulation.
"""
from functools import lru_cache
from building_creator.assets.catalog import AssetRegistry,AssetResolver
from building_creator.core.values import stable_id,digest,Transform

KIND='SERVICE_8M'
VERSION='1.0.0'


@lru_cache(maxsize=1)
def registry():
    aid=stable_id('ast','industrial-design-vehicle',KIND,VERSION)
    value={'asset_schema_version':'1.0.0','asset_id':aid,'version':VERSION,'type':'RULE_PRESET','semantic':'INDUSTRIAL.VEHICLE_CLEARANCE',
           'display_name':{'ko':'8m 서비스 차량 여유 규칙','en':'8m service design-vehicle envelope'},'source':{'kind':'DECLARATIVE','locator':'building_creator.assets.industrial_vehicle:SERVICE_8M'},
           'anchors':[{'anchor_id':stable_id('anc',aid,'rear-axle'),'role':'GROUND.REAR_AXLE','transform':Transform(space='LOCAL').to_dict()}],
           'ports':[{'port_id':stable_id('port',aid,'forward'),'type':'SERVICE.TRAVEL','direction':[1,0,0],'required':True,'transform':Transform(space='LOCAL').to_dict()}],
           'clearance':[{'clearance_id':stable_id('clr',aid,'service'),'purpose':'MAINTENANCE','shape':'BOX','transform':Transform((2.5,0,2.),space='LOCAL').to_dict(),'dimensions':[8.6,3.1,4.]}],
           'compatibility':{**{k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')},'size_range':{'min':[8.,2.5,3.6],'max':[8.,2.5,3.6]}},
           'lod':{},'thumbnail':{'mode':'AUTO_STUDIO','path':'derived:industrial/service-envelope','profile':'PROP_3Q','version':1},
           'extensions':{'org.buildingcreator.design_vehicle':{'version':VERSION,'length':8.,'width':2.5,'height':3.6,'wheelbase':4.5,'rear_overhang':1.5,'min_rear_axle_turn_radius':8.,'side_clearance':.3,'overhead_clearance':.4,'travel_axis':'+X','up':'+Z'}}}
    value['content_hash']=digest(value);result=AssetRegistry();result.register(value);return result


def resolve(kind=KIND,binding=None):
    if kind!=KIND:raise ValueError('명시한 서비스 차량 여유 규칙을 지원하지 않습니다: '+str(kind))
    aid=stable_id('ast','industrial-design-vehicle',KIND,VERSION)
    exact={'asset_id':aid,'asset_version':VERSION,'binding_mode':'EXACT'}
    found=AssetResolver(registry()).resolve({'semantic':'INDUSTRIAL.VEHICLE_CLEARANCE','dimensions':[8.,2.5,3.6]},binding=binding or exact)
    if not found.ok:raise ValueError('서비스 차량 Asset 치수·내용·버전 바인딩을 보존하세요: '+str(found.reasons))
    value=found.asset.to_dict()
    return {'binding':found.binding,'anchors':value['anchors'],'ports':value['ports'],'clearance':value['clearance'],'size_range':value['compatibility']['size_range'],'vehicle':value['extensions']['org.buildingcreator.design_vehicle']}
