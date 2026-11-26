"""Bounded ordinary bridge parts using the public parametric Asset contract."""
from functools import lru_cache
from building_creator.assets.catalog import AssetRegistry,AssetResolver
from building_creator.core.values import stable_id,digest,Transform

PARTS=('DECK','RAMP','RAIL','PIER','ABUTMENT')


@lru_cache(maxsize=1)
def registry():
    result=AssetRegistry()
    for kind in ('ROAD','PEDESTRIAN','VEHICLE'):
        for role in PARTS:
            aid=stable_id('ast','ordinary-bridge-kit-1',kind,role);linear=role in ('DECK','RAMP','RAIL')
            dimensions={'DECK':([2,1,.2],[80,22,2]),'RAMP':([1,1,.2],[30,22,2]),'RAIL':([1,.04,.9],[140,.3,1.5]),'PIER':([.2,.2,.1],[2,2,40]),'ABUTMENT':([.6,1,.1],[.6,22.4,40])}[role]
            data={'asset_schema_version':'1.0.0','asset_id':aid,'version':'1.0.0','type':'PARAMETRIC_ASSET','semantic':'BRIDGE.'+role,
                  'display_name':{'en':kind+' '+role},'source':{'kind':'DECLARATIVE','locator':'building_creator.generators.bridges:'+kind+':'+role},
                  'anchors':[{'anchor_id':stable_id('anc',aid,'origin'),'role':'GROUND.START','transform':Transform(space='LOCAL').to_dict()}],
                  'ports':[{'port_id':stable_id('port',aid,key),'type':'BRIDGE.CONNECT','direction':direction,'required':True,'transform':Transform((x,0,0),space='LOCAL').to_dict()} for key,x,direction in (('START',0,[-1,0,0]),('END',1,[1,0,0]))] if linear else [],
                  'clearance':[{'clearance_id':stable_id('clr',aid,'pass'),'purpose':'ACCESS','shape':'BOX','transform':Transform((.5,0,1),space='LOCAL').to_dict(),'dimensions':[1,1,2]}] if role in ('DECK','RAMP') else [],
                  'compatibility':{**{k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')},'size_range':{'min':dimensions[0],'max':dimensions[1]}},
                  'lod':{},'thumbnail':{'mode':'AUTO_STUDIO','path':'derived:bridge/'+kind+'/'+role,'profile':'PROP_3Q','version':1},
                  'extensions':{'org.buildingcreator.bridge':{'version':'1.0.0','kind':kind,'part':role,'origin':'GROUND_START','forward':'X','up':'Z','front':'-Y','length_parameter':linear}}}
            data['content_hash']=digest(data);result.register(data)
    return result


def resolve(kind,role,dimensions):
    aid=stable_id('ast','ordinary-bridge-kit-1',kind,role)
    result=AssetResolver(registry()).resolve({'semantic':'BRIDGE.'+role,'dimensions':list(dimensions)},binding={'asset_id':aid,'asset_version':'1.0.0','binding_mode':'EXACT'})
    if not result.ok:raise ValueError('교량 자산의 치수·연결 계약을 만족하지 않습니다: '+kind+'/'+role+' / '+str(result.reasons))
    data=result.asset.to_dict()
    for port in data['ports']:port['transform']['position'][0]*=dimensions[0]
    for volume in data['clearance']:volume['dimensions']=[dimensions[0],dimensions[1],2];volume['transform']['position']=[dimensions[0]/2,0,1]
    return {'binding':result.binding,'dimensions':list(dimensions),'anchors':data['anchors'],'ports':data['ports'],'clearance':data['clearance'],'size_range':data['compatibility']['size_range']}
