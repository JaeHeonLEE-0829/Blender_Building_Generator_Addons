from building_creator.core.environment import latest_version
"""All-or-nothing authored parcel candidates from explicitly selected road segments."""
from copy import deepcopy
import math
from building_creator.application.commands.village import upgrade
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument,road_strips
from building_creator.core.parcels import VERSION,editable
from building_creator.core.regions import polygon,overlap
from building_creator.core.road_frontage import KEY,VERSION as FRONTAGE_VERSION,candidates,boundary_distance
from building_creator.core.values import new_id

def propose(environment,city,region_id,road_id,*,first=1,last=1,side='LEFT',offset=0,count=1,width=12,depth=12,setback=1,gap=0,boundary_setback=0,entry_angle=0,name='도로 전면 필지'):
    env,town=upgrade(environment,city or CityDocument());d=env.to_dict();d['version']=latest_version(d['version'],VERSION);d.setdefault('parcels',{})
    region=d['regions'].get(region_id);road=d['roads'].get(road_id)
    if region is None or road is None:raise ValueError('기존 구역과 기존 도로를 명시적으로 선택하세요.')
    if any(region.get(k)!=road.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('구역·도로의 지면·소유자·프레임이 일치하지 않습니다.')
    if type(boundary_setback) not in (int,float) or not math.isfinite(boundary_setback) or boundary_setback<0:raise ValueError('구역 경계 이격은 유한한 0m 이상 값입니다.')
    item={k:region[k] for k in ('ground_id','owner_id','frame_id')};item['region_id']=region_id;editable(d,item)
    for value in (road,region,d['grounds'][item['ground_id']],d.get('villages',{}).get(item['owner_id'],{})):
        if any(value.get(k) for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·사용자 수정된 도로·구역·지면·소유자를 먼저 확인하세요.')
    report=[]
    for value in candidates(road,first,last,side,offset,count,width,depth,setback,gap,entry_angle):
        pid=new_id('parcel');p=deepcopy(item);p.update(name=name+' '+str(value['segment'])+'-'+str(value['slot']),shape='RECTANGLE' if len(value['polygon'])==4 else 'POLYGON',polygon=value['polygon'],point_ids=[new_id('ppt') for _ in value['polygon']],extensions={KEY:{'version':FRONTAGE_VERSION,'road_id':road_id,'segment':value['segment'],'slot':value['slot'],'side':side,'span':value['span'],'width':width,'depth':depth,'road_setback':setback,'boundary_setback':boundary_setback,'entry_angle':entry_angle,'entry':value['entry'],'road_snapshot':{k:deepcopy(road.get(k,0)) for k in ('points','width','sidewalk')}}})
        if road.get('segment_ids'):
            from building_creator.core.road_frontage import bind
            p['extensions'][KEY]=bind(p['extensions'][KEY],road,value['segment']-1)
        from building_creator.core.road_frontage import CURVED_VERSION
        if p['extensions'][KEY]['version']==CURVED_VERSION:d['version']=latest_version(d['version'],'1.32.0')
        reasons=value['reasons'][:]
        if boundary_distance(p['polygon'],polygon(region))+1e-7<boundary_setback:reasons.append('선택 구역의 경계 이격을 침범합니다.')
        if any(overlap(p['polygon'],strip)>1e-7 for strip in road_strips(road,setback)):reasons.append('선택 도로·보도 이격 범위를 침범합니다.')
        trial=deepcopy(d);trial['parcels'][pid]=p
        try:EnvironmentDocument(trial)
        except ValueError as exc:reasons.append(str(exc))
        report.append({'action':'FRONTAGE','parcel_id':pid,'before':None,'after':p,'segment':value['segment'],'slot':value['slot'],'reasons':list(dict.fromkeys(reasons))})
    for i,a in enumerate(report):
        for b in report[i+1:]:
            if overlap(a['after']['polygon'],b['after']['polygon'])>1e-7:
                a['reasons'].append('꺾임/후보 내부 중첩: '+b['parcel_id']);b['reasons'].append('꺾임/후보 내부 중첩: '+a['parcel_id'])
    if any(x['reasons'] for x in report):return env,town,report
    for r in report:d['parcels'][r['parcel_id']]=r['after']
    d['revision']=env.data['revision']+1
    return EnvironmentDocument(d),town,report
