"""All selected parcels succeed together, or no layout is published."""
from copy import deepcopy
import math
from building_creator.core.parcel_layout import KEY,VERSION,random_key,choose,poses,envelope,placed
from building_creator.core.parcels import available,contains_polygon,root
from building_creator.core.city import CityDocument,placement,footprint,corners
from building_creator.core.frames import point
from building_creator.core.regions import overlap
from building_creator.core.values import new_id
from building_creator.core.design_identity import rebase
from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.village import upgrade

def propose(environment,city,targets,items,seed,*,height=0,margin=3,obstacles=()):
    if not targets or len(targets)>512 or len(set(targets))!=len(targets):raise ValueError('서로 다른 기존 필지 1–512개를 명시적으로 선택하세요.')
    if not items or len(items)>64 or len({i['key'] for i in items})!=len(items):raise ValueError('이미지 브라우저에서 프리셋 1–64개를 명시적으로 선택하세요.')
    if type(seed) is not int or not -(2**31)<=seed<2**31 or not math.isfinite(height) or not math.isfinite(margin) or margin<0:raise ValueError('유효한 배치 시드·높이·보호 여유를 지정하세요.')
    env,town=upgrade(environment,city or CityDocument());d=env.data;report=[];groups={};result_env,result_city=env,town
    recipe={'version':VERSION,'seed':seed,'height':height,'margin':margin,'presets':[{'key':i['key'],'weight':i['weight'],'checksum':i.get('checksum','')} for i in sorted(items,key=lambda i:i['key'])]}
    # Validation of the distribution happens even when every target is missing.
    choose(items,seed,'validate-weights')
    for pid in sorted(targets):
        parcel=d.get('parcels',{}).get(pid);key=random_key(parcel) if parcel else pid
        selected=choose(items,seed,key);record={'parcel_id':pid,'name':parcel.get('name',pid) if parcel else pid,'preset_key':selected['key'],'preset_name':selected['name'],'reasons':[],'position':None,'yaw':None,'placement_id':new_id('plc'),'site_id':new_id('site'),'design_id':None,'body':None,'site_polygon':None,'pose_attempts':0}
        report.append(record)
        try:
            if selected.get('error'):raise ValueError(selected['error'])
            if any(i.get('error') for i in items):raise ValueError('프리셋 목록의 부적합 자료를 먼저 해결하세요: '+next(i['name']+': '+i['error'] for i in items if i.get('error')))
            parcel=available(d,pid);road_ext=parcel.get('extensions',{}).get('org.buildingcreator.road_frontage',{})
            dependencies=[parcel,d['regions'][parcel['region_id']],d['grounds'][parcel['ground_id']],d['grounds'][root(d,parcel['ground_id'])],d['villages'].get(parcel['owner_id'],{})]
            if road_ext and road_ext.get('road_id') in d['roads']:dependencies.append(d['roads'][road_ext['road_id']])
            if any(x.get(k) for x in dependencies for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·사용자 수정 필지 또는 의존성을 먼저 확인하세요.')
            group=(parcel['owner_id'],selected['key'])
            if group not in groups:
                bid=new_id('bldg');bp,plan=rebase(selected['blueprint'],bid,selected['plan']);groups[group]=(bp,plan)
            bp,plan=groups[group];record['design_id']=bp.building_id;shape=footprint(bp.parameters);body=envelope(plan);frame=d['frames'][parcel['frame_id']]
            attempts=poses(d,parcel,shape,seed);failures=[]
            for xy,yaw in attempts:
                record['pose_attempts']+=1;local=[*xy,height-frame['origin'][2]]
                p=placement(bp.building_id,local,yaw,placement_id=record['placement_id']);p.update(site_id=record['site_id'],owner_id=parcel['owner_id'],frame_id=parcel['frame_id'],environment_id=env.building_id)
                p['extensions'][KEY]={**deepcopy(recipe),'parcel_key':key,'chosen_preset':selected['key'],'chosen_checksum':selected.get('checksum','')}
                plot=[list(v[:2]) for v in corners({**p,'clearance':0},shape,extra=margin)];actual=placed(body,xy,yaw)
                if record['position'] is None:record.update(position=local,yaw=yaw,body=actual,site_polygon=plot)
                try:
                    if not contains_polygon(parcel['polygon'],plot):raise ValueError('보호 대지 전체가 필지에 맞지 않습니다. 건물을 축소하지 않습니다.')
                    if not contains_polygon(parcel['polygon'],actual):raise ValueError('실제 형상·출입 여유가 필지 밖입니다. 장식·부품을 생략하지 않습니다.')
                    world=[point(frame,v) for v in actual]
                    if any(overlap(world,o)>1e-7 for o in obstacles):raise ValueError('기존 건물의 실제 형상과 충돌합니다.')
                    trial=town.edited(lambda a:(a['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':selected['name'],'owner_id':parcel['owner_id']}),a['placements'].__setitem__(p['placement_id'],p)))
                    trial_env,trial_city=connect_placement(env,trial,p['placement_id'],shape,parcel['ground_id'],margin=margin,parcel_id=pid)
                    record.update(position=local,yaw=yaw,body=actual,site_polygon=plot,placement=trial_city.data['placements'][p['placement_id']],site=trial_env.data['sites'][record['site_id']],design=trial_city.data['designs'][bp.building_id]);break
                except ValueError as exc:failures.append(str(exc))
            else:raise ValueError('한정된 결정적 위치·회전 후보에 배치할 수 없습니다: '+' / '.join(dict.fromkeys(failures)))
        except (ValueError,KeyError) as exc:record['reasons'].append(str(exc))
    for i,a in enumerate(report):
        if a['reasons']:continue
        pa=d['parcels'][a['parcel_id']];world_a=[point(d['frames'][pa['frame_id']],v) for v in a['body']]
        for b in report[i+1:]:
            if b['reasons']:continue
            pb=d['parcels'][b['parcel_id']];world_b=[point(d['frames'][pb['frame_id']],v) for v in b['body']]
            if overlap(world_a,world_b)>1e-7:
                a['reasons'].append('새 배치 실제 형상 충돌: '+b['parcel_id']);b['reasons'].append('새 배치 실제 형상 충돌: '+a['parcel_id'])
    if not any(r['reasons'] for r in report):
        for r in report:
            result_city=result_city.edited(lambda a,r=r:(a['designs'].__setitem__(r['design_id'],deepcopy(r['design'])),a['placements'].__setitem__(r['placement_id'],deepcopy(r['placement']))))
            result_env=result_env.edited(lambda a,r=r:a['sites'].__setitem__(r['site_id'],deepcopy(r['site'])))
        from building_creator.application.commands.environment import validate_change
        try:result_env=validate_change(env,result_env)
        except ValueError as exc:
            for r in report:r['reasons'].append(str(exc))
    blueprints={bp.building_id:bp for bp,plan in groups.values()};plans={bp.building_id:plan for bp,plan in groups.values()}
    return {'environment':result_env,'city':result_city,'report':report,'blueprints':blueprints,'source_plans':plans,'blocked':any(r['reasons'] for r in report),'recipe':recipe}
