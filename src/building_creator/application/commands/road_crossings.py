"""Explicit junction-owned pedestrian connections, never a parallel road model."""
from copy import deepcopy
from building_creator.core.values import new_id
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.road_crossings import VERSION,known,snapshot,layout,opaque
from building_creator.assets.road_crossings import resolve
from building_creator.application.commands.parcel_movement import protected

def propose(environment,city,junction_id,action,*,crossing_id='',road_id='',leg=1,offset=3,band_width=2,ramp_length=1.8,infrastructure_rule='KR'):
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 기존 환경·도시가 필요합니다.')
    d=environment.to_dict();j=d.get('road_junctions',{}).get(junction_id)
    if j is None:raise ValueError('기존 교차로를 명시적으로 선택하세요: '+junction_id)
    if j.get('attachments'):raise ValueError('교차로 부착물의 안전한 매핑이 필요합니다: '+junction_id)
    protected([(junction_id,j),(j['region_id'],d['regions'][j['region_id']]),(j['ground_id'],d['grounds'][j['ground_id']]),*[(m['road_id'],d['roads'][m['road_id']]) for m in j['members']],(j['owner_id'],d.get('villages',{}).get(j['owner_id'],{}))])
    before=None;reasons=[]
    if action=='CREATE':
        cid=new_id('xwalk');value={'crossing_schema_version':VERSION,'crossing_id':cid,'junction_id':junction_id,'junction_binding':snapshot(d,j),'extensions':{}};j.setdefault('crossings',{})[cid]=value
    else:
        cid=crossing_id;value=j.get('crossings',{}).get(cid)
        if not known(value):raise ValueError('지원하는 기존 횡단보도를 명시적으로 선택하세요: '+cid)
        before=deepcopy(value);protected([(cid,value)])
        if value.get('attachments'):raise ValueError('횡단보도 부착물의 안전한 매핑이 필요합니다: '+cid)
        if action=='REMOVE':
            if opaque(value):raise ValueError('횡단보도의 중첩 미지 데이터·사용자 기록을 먼저 보존하세요: '+cid)
            del j['crossings'][cid]
            if not j['crossings']:j.pop('crossings')
        elif action!='EDIT':raise ValueError('지원하지 않는 횡단보도 편집입니다: '+action)
    if action!='REMOVE':
        member=next((m for m in j['members'] if m['road_id']==road_id),None)
        if member is None:reasons.append('교차로에서 연결할 기존 도로를 명시적으로 선택하세요: '+road_id)
        else:
            value.update(road_id=road_id,segment_id=member['segment_id'],leg=leg,offset=offset,band_width=band_width,ramp_length=ramp_length,infrastructure_rule=infrastructure_rule)
            try:
                road=d['roads'][road_id];value.setdefault('asset_binding',resolve(road['width']+2*ramp_length,band_width)['binding']);layout(d,j,value)
                if value==before:raise ValueError('횡단보도 변경이 없습니다. 중복 확정하지 않습니다: '+cid)
            except (ValueError,TypeError) as exc:reasons.append(str(exc))
    d['version']=latest_version(d['version'],'1.18.0');d['revision']+=1
    if not reasons:
        try:desired=EnvironmentDocument(d)
        except (ValueError,TypeError) as exc:reasons.append(str(exc));desired=environment
    else:desired=environment
    report={'action':action,'junction_id':junction_id,'crossing_id':cid,'before':before,'after':deepcopy(j.get('crossings',{}).get(cid)),'reasons':reasons,'road_ids':[m['road_id'] for m in j['members']],'references':[{'junction_id':junction_id,'road_id':m['road_id'],'segment_id':m['segment_id']} for m in j['members']],'fixed':['기존 필지·대지·건물·식생·지면 높이·도로 선형·보호 높이'],'changed_junction_surface':True}
    return {'environment':desired,'city':city,'blocked':bool(reasons),'report':report}
