"""Explicit vehicle approach conversion through the existing site transaction."""
import math
from copy import deepcopy
from building_creator.core.values import digest,new_id
from building_creator.core.environment import EnvironmentDocument,latest_version,road_strips
from building_creator.core.access_surface import KEY,VERSION,VERSIONS,ENTRY_VERSION,ENVIRONMENT_VERSION,MIN_WIDTH,MAX_WIDTH,TOP_OFFSET
from building_creator.core.access import initialize,protect_points,validate as validate_access,clearance
from building_creator.core.road_frontage import KEY as FRONTAGE,resolve
from building_creator.core.parcels import root,contains_polygon
from building_creator.core.fences import layout,access,support_token,rectangle
from building_creator.application.commands.parcel_movement import protected,KEY_MOVE
from building_creator.application.commands.environment import validate_change


def propose(environment,city,parcel_id,site_id,gate_id,*,width=3.2,transition=3.,end_index=1,shapes=None,entry_action='KEEP',entry=None):
    r={'action':'ACCESS_SURFACE','parcel_id':parcel_id,'placement_ids':[],'fixed_placement_ids':[],'site_ids':[],'fence_ids':[],'revalidated_fences':[],'road_ids':[],'before':{},'after':{},'reasons':[],'bodies':[],
       'fixed':['건물·설계·필지·보호 대지 높이','대문 접합 높이·형상·도로·다른 소유자','기존 사용자 경로·미지 데이터·식생·마당 실측 표면']}
    q={'environment':environment,'city':city,'report':r,'blocked':True}
    try:
        if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 기존 환경·도시 문서가 필요합니다.')
        if entry_action not in ('KEEP','SET','CLEAR'):raise ValueError('차량 회전의 유지/명시 작성/제거 작업을 선택하세요.')
        if type(width) not in (int,float) or not math.isfinite(width) or not MIN_WIDTH<=width<=MAX_WIDTH:raise ValueError('차량 포장 폭은3.1–3.7m입니다. 대문·차량을 자동 축소하지 않습니다.')
        if type(transition) not in (int,float) or not math.isfinite(transition) or transition<.1:raise ValueError('명시적 도로 높이 전환 길이는 유한한10cm 이상 값입니다.')
        d=environment.to_dict();p=d.get('parcels',{}).get(parcel_id);s=d['sites'].get(site_id)
        if p is None or s is None or s.get('parcel_id')!=parcel_id:raise ValueError('기존 필지와 소속 대지를 명시적으로 선택하세요: '+str(site_id))
        pid=s.get('placement_id');pose=city.data['placements'].get(pid)
        if pose is None or pose.get('site_id')!=site_id:raise ValueError('기존 건물·대지 점유 참조가 끊어졌습니다: '+site_id)
        if any(s.get(k)!=p[k] or pose.get(k)!=p[k] for k in ('owner_id','frame_id')) or s['ground_id']!=p['ground_id']:raise ValueError('차량 진입 대상의 소유자·프레임·지면이 다릅니다: '+site_id)
        existing=s.get('extensions',{}).get(KEY)
        if s.get('access_manual') and existing is None:raise ValueError('사용자가 직접 편집한 진입로를 차량용으로 다시 만들지 않습니다: '+site_id)
        scope=[(parcel_id,p),(site_id,s),(pid,pose),(p['region_id'],d['regions'][p['region_id']]),(p['frame_id'],d['frames'][p['frame_id']]),
               (p['owner_id'],d.get('villages',{}).get(p['owner_id'],{})),(p['ground_id'],d['grounds'][p['ground_id']]),(root(d,p['ground_id']),d['grounds'][root(d,p['ground_id'])])]
        protected(scope,allow_authored_access=existing is not None)
        if s.get('attachments'):raise ValueError('진입로 부착물의 명시적 매핑이 필요합니다: '+site_id)
        if existing is not None:
            if not isinstance(existing,dict) or existing.get('version') not in VERSIONS:raise ValueError('미지원 차량 포장 기록을 변경하지 않습니다: '+site_id)
            protected([(site_id+' / 차량 포장',existing)])
            if existing.get('attachments'):raise ValueError('차량 포장 부착물의 명시적 대응이 필요합니다: '+site_id)
        elif entry_action!='KEEP':raise ValueError('기존 진입로를 먼저 차량 포장으로 명시적으로 확정하세요: '+site_id)
        front=p.get('extensions',{}).get(FRONTAGE)
        if front is None:raise ValueError('명시적 기존 도로 전면을 먼저 연결하세요: '+parcel_id)
        road=d['roads'].get(front['road_id']);segment=resolve(road,front);protected([(front['road_id'],road)])
        attached={fid:f for fid,f in d.get('fences',{}).items() if f.get('parcel_id')==parcel_id and not f.get('shared')}
        gates=[(fid,f) for fid,f in attached.items() if f.get('gate',{}).get('gate_id')==gate_id and f['gate']['site_id']==site_id]
        if len(gates)!=1:raise ValueError('해당 대지의 기존 대문을 명시적으로 선택하세요: '+str(gate_id))
        protected(list(attached.items()));fid,f=gates[0];protected([(gate_id,f['gate']),*list(f['edges'].items())])
        from building_creator.core.fence_assets import KEY as FENCE_ASSETS
        gate_part=next(v for v in layout(d,f) if v['role'] in ('SWING','SLIDE'))
        if gate_part['part_id'] in f.get('extensions',{}).get(FENCE_ASSETS,{}).get('panels',{}):raise ValueError('사용자 대문의 차량 통과·작동 여유는 명시적 매핑이 필요합니다: '+gate_id)
        from building_creator.assets.fence_kits import resolve as gate_asset
        passing=next(v for v in gate_asset(gate_part['kit'],gate_part['role'],gate_part['length'],gate_part['height'])['clearance'] if v['purpose']=='ACCESS')
        if passing['dimensions'][0]<width+.3:raise ValueError('대문의 실제 통과 여유가 차량 포장 폭과 양쪽0.15m 여유보다 작습니다: '+gate_id)
        old=deepcopy(s.get('access',[]))
        if len(old)<4 or type(end_index) is not int or not 1<=end_index<len(old)-2:raise ValueError('건물 출입 두 점 앞의 기존 차량 포장 끝점을 선택하세요: '+site_id)
        r.update(site_ids=[site_id],fixed_placement_ids=[pid],fence_ids=sorted(attached),road_ids=[front['road_id']]);r['before']={'parcel':deepcopy(p),'sites':{site_id:deepcopy(s)},'placements':{pid:deepcopy(pose)},'fences':deepcopy(attached)}
        incoming_end=old[end_index]
        meta=initialize(s,site_id);ids=meta['point_ids'];before_ids=list(ids)
        if existing is not None:
            from building_creator.core.access_surface import end_index as actual_end
            if actual_end(s)!=end_index or existing['transition_length']!=transition or existing['gate_id']!=gate_id:raise ValueError('기존 차량 포장은 폭 편집만 지원합니다. 경사 전환·끝점·대문을 추측해 다시 연결하지 않습니다: '+site_id)
            protect_points(s,list(range(end_index+1)))
        else:
            protect_points(s,list(range(end_index+1)));a,b=old[0],old[1];length=math.dist(a[:2],b[:2])
            if not .1<transition<length-.1:raise ValueError('도로 경사 전환점은 기존 첫 진입 선분 안에 있어야 합니다: '+site_id)
            from building_creator.core.roads import support
            distance,level=support(road,*a[:2])
            if distance>1e-7:raise ValueError('기존 도로 가장자리의 실제 접합 위치가 아닙니다: '+site_id)
            t=transition/length;ramp=[a[i]+t*(b[i]-a[i]) for i in range(3)]
            s['access'][0][2]=level-TOP_OFFSET;s['access'].insert(1,ramp);ids.insert(1,new_id('apt'));end_index+=1
        s['access_manual']=True;meta['access_hash']=digest(s['access'])
        value={**deepcopy(existing or {}),'version':existing['version'] if existing else VERSION,'width':width,'road_id':front['road_id'],'segment_id':road['segment_ids'][segment],'gate_id':gate_id,'end_point_id':ids[end_index],'ramp_point_id':ids[1],'transition_length':transition}
        old_turn=deepcopy(value.get('entry_turn'))
        if old_turn is not None:
            protected([(site_id+' / 차량 회전',old_turn)])
            if old_turn.get('attachments'):raise ValueError('차량 회전 부착물의 명시적 대응이 필요합니다: '+site_id)
        if entry_action=='SET':
            if not isinstance(entry,dict) or entry.get('version')!='1.0.0':raise ValueError('차량·반경·진입 방향의 명시적 회전 입력이 필요합니다.')
            value['version']=ENTRY_VERSION;value['entry_turn']={**deepcopy(old_turn or {}),**deepcopy(entry)}
        elif entry_action=='CLEAR':
            if old_turn is None:raise ValueError('제거할 기존 차량 회전 포장이 없습니다: '+site_id)
            if set(old_turn)-{'version','asset_binding','radius','arrival'}:raise ValueError('차량 회전 기록의 미지 데이터·부착물을 버리지 않습니다: '+site_id)
            value.pop('entry_turn');value['version']=VERSION
        if existing==value:raise ValueError('차량 포장 변경이 없습니다: '+site_id)
        s.setdefault('extensions',{})[KEY]=value;validate_access(s)
        from building_creator.core.vehicle_entry import derived
        entry_surface=derived(d,s);r.update(entry_before=old_turn,entry_after=deepcopy(value.get('entry_turn')),entry_surface=entry_surface)
        corridors=clearance(s);r['access_corridors']=corridors;r['immutable_prefix_point_ids']=[];r['immutable_building_point_ids']=before_ids[-2:]
        from building_creator.application.commands.access import extra_overlap
        from building_creator.core.parcel_layout import placed
        from building_creator.core.frames import point
        from building_creator.core.regions import overlap,polygon
        incoming=rectangle(old[0],incoming_end,width/2+.15);frame=d['frames'][p['frame_id']];gid=root(d,p['ground_id'])
        def local(other,poly):return [point(frame,point(d['frames'][other['frame_id']],v),inverse=True)[:2] for v in poly]
        ground=d['grounds'][p['ground_id']]
        if ground['kind']!='TERRAIN':raise ValueError('차량 포장은 환경 소유 지형에서만 지원합니다: '+site_id)
        bounds=ground['bounds'];ground_ring=[[bounds[0],bounds[1]],[bounds[2],bounds[1]],[bounds[2],bounds[3]],[bounds[0],bounds[3]]]
        for i,corridor in enumerate(corridors+([entry_surface['paving_polygon']] if entry_surface else [])):
            if i<len(corridors) and not contains_polygon(p['polygon'],corridor) and not (i<end_index and contains_polygon(incoming,corridor)):raise ValueError('명시한 기존 진입 구간 밖으로 차량 포장을 확장하지 않습니다: '+parcel_id)
            if not contains_polygon(ground_ring,corridor) or not contains_polygon(polygon(d['regions'][p['region_id']]),corridor):raise ValueError('차량 진입의 지면·구역 범위가 부족합니다: '+site_id)
            for other_id,other in d['sites'].items():
                if other_id==site_id or root(d,other['ground_id'])!=gid:continue
                protected_polys=[other['polygon'],*(clearance(other) if len(other.get('access',[]))>1 else [])]
                other_entry=derived(d,other)
                if other_entry:protected_polys.append(other_entry['paving_polygon'])
                if any(overlap(corridor,local(other,poly))>1e-7 for poly in protected_polys):raise ValueError('차량 포장이 다른 보호 대지·진입로와 충돌합니다: '+other_id)
            for other_id,other in d['parcels'].items():
                if other_id!=parcel_id and root(d,other['ground_id'])==gid and overlap(corridor,local(other,other['polygon']))>1e-7:raise ValueError('선택하지 않은 이웃 필지의 영역을 차량 포장에 사용하지 않습니다: '+other_id)
            from building_creator.core.facilities import areas
            for other_id,other in d.get('facilities',{}).items():
                if root(d,other['ground_id'])==gid and any(overlap(corridor,local(other,poly))>1e-7 for poly in areas(other)):raise ValueError('차량 포장이 실제 시설·정비 여유와 충돌합니다: '+other_id)
            for road_id,other in d['roads'].items():
                if root(d,other['ground_id'])==gid and any(overlap(corridor,local(other,poly))>1e-7 for poly in road_strips(other)):raise ValueError('차량 진입 포장이 기존 도로·보도를 침범합니다: '+road_id)
            from building_creator.core.vegetation import rows,plant_radius
            from building_creator.core.environment import polygon_distance
            for plant_gid,settings in d.get('vegetation',{}).items():
                if root(d,plant_gid)!=gid:continue
                for kind,row in rows(settings):
                    at=local(settings,[row[:3]])[0]
                    if polygon_distance(*at,corridor)<plant_radius(kind,row[3])-1e-6:raise ValueError('차량 포장이 기존 식생과 충돌합니다. 자동 제거하지 않습니다: '+str(row[6] if len(row)>6 else row[:3]))
            for other_id,other in city.data['placements'].items():
                body=(shapes or {}).get(other['design_id'],{}).get('body')
                if not body:raise ValueError('기존 건물의 실제 형상·출입 여유 정보가 필요합니다: '+other_id)
                body_ring=local(other,placed(body,other['position'][:2],other['yaw']))
                intrusion=extra_overlap(corridor,body_ring,clearance(environment.data['sites'][site_id])) if other_id==pid else overlap(corridor,body_ring)
                if intrusion>1e-7:raise ValueError('차량 포장이 실제 건물·출입 형상과 새로 충돌합니다: '+site_id+' / '+other_id)
        from building_creator.core.utility_connections import layout as wires
        wire_regions=[(corridor,min(v[2] for v in s['access'][i:i+2])+TOP_OFFSET,max(v[2] for v in s['access'][i:i+2])+TOP_OFFSET+4.) for i,corridor in enumerate(corridors[:end_index])]
        if entry_surface:wire_regions.append((entry_surface['clearance_polygon'],min(v[1] for v in entry_surface['stations']),max(v[1] for v in entry_surface['stations'])+4.))
        for span_id,span in d.get('utility_spans',{}).items():
            for curve in wires(d,span):
                points=[point(frame,point(curve['frame'],v),inverse=True) for v in curve['points']];radius=curve['asset']['radius']
                for corridor,z0,z1 in wire_regions:
                    for a,b in zip(points,points[1:]):
                        if max(a[2],b[2])+radius<z0 or min(a[2],b[2])-radius>z1:continue
                        if math.dist(a[:2],b[:2])<1e-8:
                            if polygon_distance(*a[:2],corridor)<=radius:raise ValueError('차량 진입의4m 상부 여유가 실제 전선과 충돌합니다: '+span_id)
                        elif overlap(corridor,rectangle(a,b,radius))>1e-7:raise ValueError('차량 진입의4m 상부 여유가 실제 전선과 충돌합니다: '+span_id)
        proof=s['extensions'].get(KEY_MOVE,{})
        if proof and proof.get('version')!='1.0.0':raise ValueError('미지원 기존 진입 이동 기록을 보존합니다: '+site_id)
        s['extensions'][KEY_MOVE]={**deepcopy(proof),'version':'1.0.0','access_hash':digest(s['access'])}
        for fence_id,fence in d.get('fences',{}).items():
            token=support_token(d,fence)
            if token!=fence['support_token']:
                if fence_id not in attached:raise ValueError('선택하지 않은 이웃 담장 의존성이 달라집니다: '+fence_id)
                protected([(fence_id,fence)]);fence['support_token']=token;r['revalidated_fences'].append(fence_id)
            access(d,fence,layout(d,fence))
        from building_creator.core.yards import refresh
        refresh(environment.data,d,r);d['version']=latest_version(d['version'],ENVIRONMENT_VERSION);d['revision']+=1;desired=EnvironmentDocument(d)
        if desired.read_only:raise ValueError('미지원 차량 포장 문서를 보존합니다.')
        desired=validate_change(environment,desired)
        r['after']={'parcel':deepcopy(p),'sites':{site_id:deepcopy(s)},'placements':{pid:deepcopy(pose)},'fences':deepcopy(attached)};r.update(point_ids_before=before_ids,point_ids_after=list(ids),surface_before=deepcopy(existing),surface_after=value,road_anchor_before=old[0],road_anchor_after=deepcopy(s['access'][0]));q.update(environment=desired,blocked=False)
    except (ValueError,KeyError,TypeError,IndexError,ZeroDivisionError) as exc:r['reasons'].append(str(exc))
    return q
