"""Fixed living props on the existing Asset contract, independent of architecture.

No provider or scene is registered here. Instance ownership belongs to Environment.
Each prop starts at its ground anchor, faces -Y and has +Z up.
"""
from functools import lru_cache
from building_creator.assets.catalog import AssetRegistry,AssetResolver
from building_creator.core.values import stable_id,digest,Transform
from building_creator.assets.road_signs import PROFILES as SIGN_PROFILES
from building_creator.assets.utility_poles import PROFILES as POLE_PROFILES,terminals

PROFILES={
 'VENDING_DRINK':{'name':'음료 자판기','dimensions':[1.,.78,1.85],'service':1.1},
 'VENDING_CUP':{'name':'컵 자판기','dimensions':[.8,.75,1.7],'service':1.1},
 'BENCH':{'name':'등받이 벤치','dimensions':[1.8,.65,.95],'service':.9},
 'BIN':{'name':'투입구 쓰레기통','dimensions':[.55,.55,.95],'service':.65},
 'STREETLIGHT':{'name':'실제 광원 가로등','dimensions':[1.4,1.8,5.2],'service':.75},
 **SIGN_PROFILES,
 **POLE_PROFILES,
}
VERSION='1.0.0'
BINDING_FIELDS=frozenset(('asset_id','asset_version','content_hash','binding_mode','resolver_score'))
CURRENT={kind:('1.0.2' if kind in POLE_PROFILES else '1.0.1' if kind in ('VENDING_DRINK','BENCH') or kind in SIGN_PROFILES else VERSION) for kind in PROFILES}

@lru_cache(maxsize=1)
def registry():
    result=AssetRegistry()
    for kind,p in PROFILES.items():
        aid=stable_id('ast','living-prop-v1',kind);w,d,h=p['dimensions'];space=p['service']
        value={'asset_schema_version':'1.0.0','asset_id':aid,'version':VERSION,'type':'PARAMETRIC_ASSET','semantic':'LIVING.'+kind,
               'display_name':{'en':kind,'ko':p['name']},'source':{'kind':'DECLARATIVE','locator':'building_creator.generators.living:'+kind},
               'anchors':[{'anchor_id':stable_id('anc',aid,'ground'),'role':'GROUND.ORIGIN','transform':Transform(space='LOCAL').to_dict()}],
               'ports':[{'port_id':stable_id('port',aid,'front'),'type':'PEDESTRIAN.ACCESS','direction':[0,-1,0],'required':True,'transform':Transform((0,-d/2,0),space='LOCAL').to_dict()}],
               'clearance':[{'clearance_id':stable_id('clr',aid,'service'),'purpose':'MAINTENANCE' if kind!='BENCH' else 'ACCESS','shape':'BOX','transform':Transform((0,-d/2-space/2,1),space='LOCAL').to_dict(),'dimensions':[w,space,2.]}],
               'compatibility':{**{k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')},'size_range':{'min':list(p['dimensions']),'max':list(p['dimensions'])}},
               'lod':{},'thumbnail':{'mode':'AUTO_STUDIO','path':'derived:living/'+kind,'profile':'PROP_3Q','version':1},
               'extensions':{'org.buildingcreator.living':{'version':VERSION,'kind':kind,'origin':'GROUND','front':'-Y','up':'Z','dimensions':p['dimensions'],'resizing':'FIXED'}}}
        if kind=='STREETLIGHT':
            emitter=[0,-.67,4.92]
            value['anchors'].append({'anchor_id':stable_id('anc',aid,'emitter'),'role':'LIGHT.EMITTER','transform':Transform(tuple(emitter),space='LOCAL').to_dict()})
            value['ports'].append({'port_id':stable_id('port',aid,'power'),'type':'UTILITY.POWER','direction':[0,1,0],'required':True,'transform':Transform((0,.07,.2),space='LOCAL').to_dict()})
            value['extensions']['org.buildingcreator.living']['light']={'type':'AREA','position':emitter,'size':.45,'direction':[0,0,-1]}
        if kind in SIGN_PROFILES:
            value['ports'][0].update(type='ROAD.SIGN_VIEW',direction=[0,-1,0])
            value['extensions']['org.buildingcreator.living']['road_sign']={'version':'1.0.0','rules':['KR','JP'],'travel':['FORWARD','REVERSE'],'speed_values':list(range(10,81,10)),'arrows':['STRAIGHT','LEFT','RIGHT'],'mount':'EXPLICIT_SIDEWALK','ground_origin':True,'front':'-Y','up':'Z'}
        if kind in POLE_PROFILES:
            value['ports']=[{'port_id':stable_id('port',aid,t['channel']),'type':t['type'],'direction':[0,1,0],'required':True,'transform':Transform(tuple(t['position']),space='LOCAL').to_dict()} for t in terminals(kind)]
            value['extensions']['org.buildingcreator.living']['utility_pole']={'version':'1.0.0','rule':POLE_PROFILES[kind]['rule'],'terminals':[{'channel':t['channel'],'port_id':stable_id('port',aid,t['channel'])} for t in terminals(kind)],'connections':'EXPLICIT_PORTS_ONLY'}
        value['content_hash']=digest(value);result.register(value)
        if kind in ('VENDING_DRINK','BENCH') or kind in SIGN_PROFILES or kind in POLE_PROFILES:
            from copy import deepcopy
            improved=deepcopy(value);improved.pop('content_hash');improved['version']='1.0.1'
            improved['extensions']['org.buildingcreator.living'].update(version='1.0.1',mesh_revision=2)
            if kind=='BENCH':improved['extensions']['org.buildingcreator.living']['seat_support']='FULL_DEPTH_RAILS_CONTACT_ALL_FIVE_SLATS'
            if kind in SIGN_PROFILES:improved['extensions']['org.buildingcreator.living']['road_sign']['mount']='EXPLICIT_SIDEWALK_TWO_POLE_CLAMPS'
            if kind in POLE_PROFILES:improved['extensions']['org.buildingcreator.living']['utility_pole']['shaft']='BELOW_CROSSARM_TERMINALS_EXPOSED'
            improved['thumbnail']['version']=2;improved['content_hash']=digest(improved);result.register(improved)
            if kind in POLE_PROFILES:
                axis=deepcopy(improved);axis.pop('content_hash');axis['version']='1.0.2';axis['thumbnail']['version']=3
                ext=axis['extensions']['org.buildingcreator.living'];ext.update(version='1.0.2',mesh_revision=3);ext['utility_pole']['telecom']='SIDE_BRACKET_CLEAR_BIDIRECTIONAL_AXIS'
                for port,terminal in zip(axis['ports'],terminals(kind,clear_axis=True)):port['transform']['position']=list(terminal['position'])
                axis['content_hash']=digest(axis);result.register(axis)
    return result

def resolve(kind,binding=None):
    if kind not in PROFILES:raise ValueError('지원하지 않는 생활시설 자산입니다: '+str(kind))
    aid=stable_id('ast','living-prop-v1',kind)
    if binding and binding.get('binding_mode')!='EXACT':raise ValueError('생활시설은 명시적으로 고정한 자산 버전만 사용합니다.')
    selected={k:v for k,v in binding.items() if k in BINDING_FIELDS} if binding else None
    result=AssetResolver(registry()).resolve({'semantic':'LIVING.'+kind,'dimensions':PROFILES[kind]['dimensions']},binding=selected or {'asset_id':aid,'asset_version':CURRENT[kind],'binding_mode':'EXACT'})
    if not result.ok:raise ValueError('생활시설 자산 계약을 만족하지 않습니다: '+str(result.reasons))
    data=result.asset.to_dict()
    value={'binding':result.binding,'dimensions':list(PROFILES[kind]['dimensions']),'anchors':data['anchors'],'ports':data['ports'],'clearance':data['clearance'],'size_range':data['compatibility']['size_range']}

    if 'light' in data['extensions']['org.buildingcreator.living']:value['light']=data['extensions']['org.buildingcreator.living']['light']
    if 'utility_pole' in data['extensions']['org.buildingcreator.living']:value['utility_pole']=data['extensions']['org.buildingcreator.living']['utility_pole']
    return value
