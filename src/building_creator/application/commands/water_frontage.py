"""All-or-nothing water-frontage candidates using the existing parcel authority."""
import math
from copy import deepcopy
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.water_frontage import KEY,ENVIRONMENT_VERSION,selected,candidates,bind
from building_creator.core.regions import polygon,overlap
from building_creator.core.road_frontage import boundary_distance
from building_creator.core.parcels import editable
from building_creator.core.values import new_id


def propose(environment,city,region_id,edge_id,*,first=1,last=1,side='LEFT',offset=0.,count=1,width=24.,depth=18.,setback=2.,gap=0.,boundary_setback=0.,entry_angle=0.,name='수로 전면 필지'):
    from building_creator.application.commands.village import upgrade
    from building_creator.application.commands.environment import validate_change
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 기존 환경·도시를 명시하세요.')
    env,town=upgrade(environment,city);d=env.to_dict();region,edge=selected(d,region_id,edge_id)
    if type(boundary_setback) not in (int,float) or not math.isfinite(boundary_setback) or boundary_setback<0:raise ValueError('구역 경계 이격은 유한한 0m 이상 값입니다.')
    scope={k:region[k] for k in ('ground_id','owner_id','frame_id')};scope['region_id']=region_id;editable(d,scope)
    d['version']=latest_version(d['version'],ENVIRONMENT_VERSION);report=[]
    for value in candidates(d,edge,first,last,side,offset,count,width,depth,setback,gap,entry_angle):
        pid=new_id('parcel');p={**deepcopy(scope),'name':name+' '+str(value['segment'])+'-'+str(value['slot']),'shape':'RECTANGLE','polygon':value['polygon'],'point_ids':[new_id('ppt') for _ in value['polygon']],
                              'extensions':{KEY:bind(d,edge_id,value,side=side,setback=setback,width=width,depth=depth)}}
        reasons=value['reasons'][:]
        if boundary_distance(p['polygon'],polygon(region))+1e-7<boundary_setback:reasons.append('선택 구역의 경계 이격을 침범합니다: '+region_id)
        trial=deepcopy(d);trial.setdefault('parcels',{})[pid]=p
        try:
            candidate=EnvironmentDocument(trial)
            if candidate.read_only:raise ValueError('기존 미지원 데이터를 수로 전면으로 자동 전환하지 않습니다.')
        except (ValueError,KeyError,TypeError) as exc:reasons.append(str(exc))
        report.append({'action':'WATER_FRONTAGE','parcel_id':pid,'water_edge_id':edge_id,'before':None,'after':p,'segment':value['segment'],'slot':value['slot'],'reasons':list(dict.fromkeys(reasons))})
    for i,a in enumerate(report):
        for b in report[i+1:]:
            if overlap(a['after']['polygon'],b['after']['polygon'])>1e-7:a['reasons'].append('꺾임/후보 내부 중첩: '+b['parcel_id']);b['reasons'].append('꺾임/후보 내부 중첩: '+a['parcel_id'])
    if any(r['reasons'] for r in report):return env,town,report
    for r in report:d['parcels'][r['parcel_id']]=r['after']
    d['revision']=env.data['revision']+1
    return validate_change(env,EnvironmentDocument(d)),town,report


def internal_access(environment,parcel_id,placement,shape,site):
    """Existing site.access only: parcel-front approach and entrance landing.

    The water reference defines direction, never building/support height. No
    outside road or route across the bank is inferred. Manual paths bypass this.
    """
    from building_creator.core.water_frontage import validate_reference
    from building_creator.core.parcels import contains_polygon
    from building_creator.core.access import clearance,MAX_SLOPE
    from building_creator.generators.environment import tile_layout,surface_sampler
    d=environment.data;p=d['parcels'][parcel_id];validate_reference(d,p);_,edge=selected(d,p['region_id'],p['extensions'][KEY]['water_edge_id']);entry=p['extensions'][KEY]['entry'];front=entry['front'];direction=entry['direction'];gid=p['ground_id'];ground=d['grounds'][gid]
    records=[(key,s) for key,s in d['sites'].items() if s['ground_id']==gid and s.get('placement_id')!=placement['placement_id']];roads=[(key,r) for key,r in d['roads'].items() if r['ground_id']==gid]
    for key,value in records+roads:
        if value.get('frame_id')!=p['frame_id']:raise ValueError('다른 좌표계의 보호 대지·도로를 자동 투영해 진입로를 만들지 않습니다: '+parcel_id+' / '+key)
    scope=next((box for cell,box in tile_layout(ground) if box[0]<=front[0]<=box[2] and box[1]<=front[1]<=box[3]),None)
    if scope is None:raise ValueError('명시한 필지 전면이 지정 지면 범위 밖입니다: '+parcel_id)
    support={**deepcopy(site),'access':[]};strokes=[s for s in d['strokes'] if s['ground_id']==gid]
    level=surface_sampler(ground,scope,[s for _,s in records]+[support],[r for _,r in roads],strokes)(*front)
    x,y=placement['position'][:2];height=site['height'];face=shape.get('front',-math.pi/2);angle=placement['yaw']+shape.get('angle',0)+face;normal=[math.cos(angle),math.sin(angle)]
    wall=min(shape['width']/2/max(abs(math.cos(face)),1e-9),shape['depth']/2/max(abs(math.sin(face)),1e-9));door=[x+normal[0]*wall,y+normal[1]*wall,height]
    approach=[front[i]-direction[i]*1.2 for i in (0,1)];landing=[door[i]+normal[i]*2.5 for i in (0,1)]
    if any(sum((q[i]-door[i])*normal[i] for i in (0,1))<=0 for q in (front,approach)):raise ValueError('건물 출입면이 선택 수로 전면을 향하지 않거나 진입 여유가 부족합니다. 위치·회전을 명시적으로 바꾸세요: '+parcel_id)
    distance=1.2+math.dist(approach,landing);ramp=level+(height-level)*1.2/distance
    path=[]
    for point in ([*front,level],[*approach,ramp],[*landing,height],door):
        if not path or point!=path[-1]:path.append(point)
    if any(math.dist(a[:2],b[:2])<.10 or abs(b[2]-a[2])/math.dist(a[:2],b[:2])>MAX_SLOPE for a,b in zip(path,path[1:])):raise ValueError('수로 전면 내부 진입의 점 간격10cm·종단 경사15% 제한을 벗어납니다: '+parcel_id)
    for corridor in clearance({**site,'access':path,'access_terrain_start':0}):
        if not contains_polygon(p['polygon'],corridor):raise ValueError('수로 전면 내부 통과 폭이 필지 경계 밖입니다. 필지·건물을 자동 조정하지 않습니다: '+parcel_id)
    return path
