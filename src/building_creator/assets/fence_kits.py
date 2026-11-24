"""Fixed parametric boundary kits, using the public Asset contract."""
from functools import lru_cache
from copy import deepcopy
import math
from building_creator.assets.catalog import AssetRegistry,AssetResolver
from building_creator.core.values import stable_id,digest,Transform

KITS=('CONCRETE','METAL','WOOD')
PARTS=('PANEL','POST','CORNER','END')

@lru_cache(maxsize=1)
def registry():
    result=AssetRegistry()
    for kit,role in [(k,p) for k in KITS for p in PARTS]+[('METAL','SWING'),('METAL','SLIDE')]:
        gate=role in ('SWING','SLIDE');linear=role=='PANEL' or gate
        aid=stable_id('ast','boundary-kit-v1',kit,role)
        data={'asset_schema_version':'1.0.0','asset_id':aid,'version':'1.0.0','type':'PARAMETRIC_ASSET','semantic':'BOUNDARY.'+role,
              'display_name':{'en':kit+' '+role},'source':{'kind':'DECLARATIVE','locator':'building_creator.generators.fences:'+kit+':'+role},
              'anchors':[{'anchor_id':stable_id('anc',aid,'ground'),'role':'GROUND.START','transform':Transform(space='LOCAL').to_dict()}],
              'ports':[{'port_id':stable_id('port',aid,key),'type':'BOUNDARY.CONNECT','direction':direction,'required':True,'transform':Transform((x,0,0),space='LOCAL').to_dict()} for key,x,direction in [('START',0,[-1,0,0]),('END',1,[1,0,0])]],
              'clearance':([{'clearance_id':stable_id('clr',aid,'pass'),'purpose':'ACCESS','shape':'BOX','transform':Transform((.5,0,.5),space='LOCAL').to_dict(),'dimensions':[1,2,1]},
                            {'clearance_id':stable_id('clr',aid,'motion'),'purpose':'DOOR_SWING' if role=='SWING' else 'MAINTENANCE','shape':'BOX','transform':Transform((.5,.5,.5),space='LOCAL').to_dict(),'dimensions':[1,1,1]}] if gate else []),
              'compatibility':{**{k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')},'size_range':{'min':[1.2 if gate else .3 if linear else .1,.01,.5],'max':[4 if gate else 2.4 if linear else .5,1,2.8]}},
              'lod':{},'thumbnail':{'mode':'AUTO_STUDIO','path':'derived:boundary/'+kit+'/'+role,'profile':'PROP_3Q','version':1},
              'extensions':{'org.buildingcreator.boundary':{'version':'1.0.0','kit':kit,'part':role,'origin':'GROUND_START','forward':'X','up':'Z','front':'-Y','length_parameter':True}}}
        data['content_hash']=digest(data);result.register(data)
        if role=='PANEL':
            variant=deepcopy(data)
            del variant['content_hash']
            variant['version']='1.1.0'
            variant['display_name']['en']=kit+' PANEL WITH TERMINAL PIER'
            variant['source']['locator']+=':INTEGRAL'
            variant['compatibility']['size_range']['min'][0]=.5
            variant['compatibility']['size_range']['max'][0]=2.5
            variant['extensions']['org.buildingcreator.boundary'].update(
                version='1.1.0',joint_style='INTEGRAL',terminal_pier_length_m=.2)
            variant['content_hash']=digest(variant)
            result.register(variant)
    return result

def resolve(kit,role,length,height,*,joint_style='SEPARATE',design_pitch=None,station_scale=None):
    if joint_style not in ('INTEGRAL','SEPARATE') or (joint_style=='INTEGRAL' and role!='PANEL'):
        raise ValueError('일체형 지주는 담장 패널에서만 지원합니다.')
    if role in ('SWING','SLIDE'):kit='METAL'
    aid=stable_id('ast','boundary-kit-v1',kit,role)
    version='1.1.0' if joint_style=='INTEGRAL' else '1.0.0'
    specified=length
    if design_pitch is not None:
        if (joint_style!='INTEGRAL' and role not in ('SWING','SLIDE')) or station_scale is None or not all(math.isfinite(n) and n>0 for n in (design_pitch,station_scale,length)):
            raise ValueError('패널 또는 대문의 설계 길이와 구간 좌표가 필요합니다.')
        # Projecting both stations onto XY and subtracting their rounded
        # coordinates can shift the recovered span by a few coordinate ULPs.
        # Oversized design pitches still go through the exact asset limit.
        error=min(8*math.ulp(station_scale),1e-9)
        if abs(design_pitch-length)>error:
            raise ValueError('실제 포트 거리와 설계 피치가 일치하지 않습니다.')
        specified=design_pitch
    found=AssetResolver(registry()).resolve({'semantic':'BOUNDARY.'+role,'dimensions':[specified,.2,height]},binding={'asset_id':aid,'asset_version':version,'binding_mode':'EXACT'})
    if not found.ok:raise ValueError('담장 자산 치수·연결 계약을 만족하지 않습니다: '+kit+'/'+role+' '+str(found.reasons))
    data=found.asset.to_dict()
    for p in data['anchors']+data['ports']:p['transform']['position'][0]*=length
    for c in data['clearance']:
        c['dimensions']=[c['dimensions'][0]*length,c['dimensions'][1]*(length/2+.25 if role=='SWING' else .4),max(height,2)]
        c['transform']['position']=[length/2,0 if c['purpose']=='ACCESS' else (length/2+.25)/2 if role=='SWING' else .2,max(height,2)/2]
        if role=='SLIDE' and c['purpose']=='MAINTENANCE':
            c['dimensions'][0]=2*length+.3;c['transform']['position'][0]=length+.15
    return {'binding':found.binding,'anchors':data['anchors'],'ports':data['ports'],'clearance':data['clearance'],'size_range':data['compatibility']['size_range']}
