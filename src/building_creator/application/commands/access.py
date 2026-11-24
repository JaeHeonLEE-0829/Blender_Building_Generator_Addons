"""Explicit interior control-point edits of the existing site.access authority."""
from copy import deepcopy
import math
from building_creator.core.values import digest,new_id
from building_creator.core.environment import EnvironmentDocument,latest_version,road_strips
from building_creator.core.frames import point
from building_creator.core.parcels import root,contains_polygon
from building_creator.core.regions import overlap,on
from building_creator.core.fences import FLAGS,layout,access,rectangle,support_token
from building_creator.core.access import initialize,protect_points,validate as validate_access
from building_creator.core.road_frontage import KEY as FRONT,resolve
from building_creator.application.commands.parcel_movement import protected,through_gate,KEY_MOVE
from building_creator.application.commands.environment import validate_change

def extra_overlap(corridor,body,old_corridors):
    """Permit the unchanged existing door landing, never new body intrusion."""
    from building_creator.core.regions import triangles
    from building_creator.core.ground_surface import clip_halfplane,polygon_area,uncovered_area
    old=[t for polygon in old_corridors for t in triangles(polygon)];total=0.
    for triangle in triangles(body):
        piece=corridor
        for a,b in zip(triangle,triangle[1:]+triangle[:1]):piece=clip_halfplane(piece,a,b)
        if polygon_area(piece)>1e-12:total+=uncovered_area(piece,old)
    return total

def propose(environment,city,parcel_id,site_id,action,index,position,shapes):
    r={'action':'ACCESS','parcel_id':parcel_id,'placement_ids':[],'fixed_placement_ids':[],'site_ids':[],'fence_ids':[],
       'revalidated_fences':[],'road_ids':[],'before':{},'after':{},'reasons':[],'bodies':[],
       'fixed':['건물·설계·필지·보호 대지 높이','기존 도로→대문 통과 구간과 건물 출입 연결','담장·대문·마당·식생·다른 소유자·미지 데이터']}
    q={'environment':environment,'city':city,'report':r,'blocked':True}
    try:
        if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 기존 환경·도시 문서가 필요합니다.')
        d=environment.to_dict();p=d.get('parcels',{}).get(parcel_id);s=d['sites'].get(site_id)
        if not p or not s or s.get('parcel_id')!=parcel_id:raise ValueError('기존 필지와 그 필지의 진입 site를 명시적으로 선택하세요: '+str([parcel_id,site_id]))
        pid=s.get('placement_id');pose=city.data['placements'].get(pid)
        if not pose or pose.get('site_id')!=site_id:raise ValueError('기존 건물·대지 진입 참조가 끊어졌습니다: '+site_id)
        if any(s.get(k)!=p[k] or pose.get(k)!=p[k] for k in ('owner_id','frame_id')) or s['ground_id']!=p['ground_id']:raise ValueError('진입 대상의 소유자·프레임·지면이 다릅니다: '+site_id)
        # The user explicitly edits this existing manual path. All other site
        # protection flags remain binding; no automatic path is substituted.
        protected([(parcel_id,p),(site_id,{k:v for k,v in s.items() if k!='access_manual'}),(pid,pose),
                   (p['region_id'],d['regions'][p['region_id']]),(p['owner_id'],d.get('villages',{}).get(p['owner_id'],{})),
                   (p['ground_id'],d['grounds'][p['ground_id']]),(root(d,p['ground_id']),d['grounds'][root(d,p['ground_id'])])])
        if s.get('attachments'):raise ValueError('진입로 부착물의 제어점 매핑을 먼저 확인하세요: '+site_id)
        if d['grounds'][root(d,p['ground_id'])].get('applications'):raise ValueError('0.8.11 적용 지형의 진입 편집은 적용을 Undo한 뒤 수행하세요: '+site_id)
        front=p.get('extensions',{}).get(FRONT)
        if not front:raise ValueError('명시적인 기존 도로 전면 연결이 필요합니다. 가까운 도로로 추측하지 않습니다: '+parcel_id)
        road=d['roads'].get(front.get('road_id'));resolve(road,front);protected([(front['road_id'],road)])
        old=deepcopy(s.get('access',[]))
        if len(old)<4 or math.dist(old[0][:2],front['entry']['road_edge'])>.05:raise ValueError('기존 도로→진입로 연결과 건물 출입 앵커가 필요합니다: '+site_id)
        attached={fid:f for fid,f in d.get('fences',{}).items() if parcel_id in ([m['parcel_id'] for m in f['shared']['members']] if f.get('shared') else [f['parcel_id']])}
        protected(list(attached.items()));gates=[f for f in attached.values() if f.get('gate',{}).get('site_id')==site_id]
        if len(gates)>1:raise ValueError('여러 대문 진입의 공동 제어점 편집은 아직 지원하지 않습니다: '+site_id)
        if gates:prefix=len(through_gate(d,gates[0],old))
        else:
            from building_creator.application.commands.frontage_reconnection import crossing
            hit,_=crossing(p['polygon'],old);segment=next((i for i,(a,b) in enumerate(zip(old,old[1:])) if on(a,b,hit)),None)
            if segment is None:raise ValueError('기존 필지 진입 교차 구간 참조가 없습니다: '+site_id)
            prefix=segment+2
        meta=initialize(s,site_id);before_ids=list(meta['point_ids']);r.update(site_ids=[site_id],fixed_placement_ids=[pid],fence_ids=sorted(attached),road_ids=[front['road_id']],immutable_prefix_point_ids=before_ids[:prefix],immutable_building_point_ids=before_ids[-2:])
        r['before']={'parcel':deepcopy(p),'sites':{site_id:deepcopy(environment.data['sites'][site_id])},'placements':{pid:deepcopy(pose)},'fences':deepcopy(attached)}
        if type(index) is not int or not 0<=index<len(old):raise ValueError('편집할 진입 제어점 번호가 범위 밖입니다.')
        if action=='ADD':
            if not prefix-1<=index<len(old)-2:raise ValueError('도로·대문 통과 구간과 건물 출입 앵커 사이에만 점을 추가할 수 있습니다: '+site_id)
            protect_points(s,[index,index+1]);where=index+1
        elif action in ('MOVE','DELETE'):
            if not prefix<=index<len(old)-2:raise ValueError('도로→대문 구간과 마지막 건물 출입 앵커 두 점은 유지합니다. 도로 재연결/건물 이동을 사용하세요: '+site_id+' / '+before_ids[index])
            protect_points(s,[index]);where=index
        else:raise ValueError('진입 제어점 추가·이동·삭제를 명시하세요.')
        if action in ('ADD','MOVE'):
            if not isinstance(position,(tuple,list)) or len(position)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in position):raise ValueError('새 진입 점은 유한한 월드 XYZ 좌표입니다.')
            value=point(d['frames'][p['frame_id']],position,inverse=True)
            if action=='ADD':s['access'].insert(where,value);meta['point_ids'].insert(where,new_id('apt'))
            else:s['access'][where]=value
        else:
            key=meta['point_ids'].pop(where);value=s['access'].pop(where);state=meta.setdefault('point_state',{}).pop(key,{})
            meta.setdefault('retired_points',{})[key]={**deepcopy(state),'position':value}
        if old==s['access']:raise ValueError('진입 경로 변경이 없습니다. 중복 확정하지 않습니다: '+site_id)
        r['point_change']={'action':action,'point_id':meta['point_ids'][where] if action=='ADD' else before_ids[index],
                           'before':None if action=='ADD' else point(d['frames'][p['frame_id']],old[index]),
                           'after':None if action=='DELETE' else point(d['frames'][p['frame_id']],s['access'][where])}
        if 'access_terrain_start' in s and where<s['access_terrain_start']:s['access_terrain_start']+=1 if action=='ADD' else -1 if action=='DELETE' else 0
        r['after']={'parcel':deepcopy(p),'sites':{site_id:deepcopy(s)},'placements':{pid:deepcopy(pose)},'fences':deepcopy(attached)}
        if s['access'][:prefix]!=old[:prefix] or s['access'][-2:]!=old[-2:]:raise ValueError('기존 도로·대문·건물 출입 앵커가 달라졌습니다: '+site_id)
        def direction(a,b):
            length=math.dist(a[:2],b[:2])
            if length<.10:raise ValueError('진입로 점 간격은 10cm 이상입니다.')
            return [(b[i]-a[i])/length for i in (0,1)]
        if (math.dist(direction(old[prefix-1],old[prefix]),direction(s['access'][prefix-1],s['access'][prefix]))>1e-7 or
            math.dist(direction(old[-3],old[-2]),direction(s['access'][-3],s['access'][-2]))>1e-7):raise ValueError('도로·대문과 건물 출입 접합부의 기존 폭·방향을 유지해야 합니다. 양끝에 직선 제어점을 추가하고 그 사이를 편집하세요: '+site_id)
        from building_creator.core.access import clearance
        corridors=clearance(s)
        old_corridors=clearance(environment.data['sites'][site_id])
        r['access_corridors']=corridors[prefix-1:-1]
        for a,b in zip(s['access'],s['access'][1:]):
            length=math.dist(a[:2],b[:2])
            if length<.10 or abs(b[2]-a[2])/length>.15:raise ValueError('진입로 점 간격은 10cm 이상, 종단 경사는 15% 이하입니다: '+site_id)
        for corridor in r['access_corridors']:
            if not contains_polygon(p['polygon'],corridor):raise ValueError('편집한 진입로의 통과 여유 2.1m가 필지 범위 밖입니다: '+parcel_id)
            for sid,other in d['sites'].items():
                if sid==site_id or root(d,other['ground_id'])!=root(d,p['ground_id']):continue
                local=[point(d['frames'][p['frame_id']],point(d['frames'][other['frame_id']],v),inverse=True) for v in other['polygon']]
                if overlap(corridor,local)>1e-7:raise ValueError('진입로 통과 여유가 다른 보호 대지와 충돌합니다: '+sid)
            from building_creator.core.parcel_layout import placed
            for other_id,other in city.data['placements'].items():
                body=shapes.get(other['design_id'],{}).get('body')
                if not body:raise ValueError('기존 건물의 실제 형상·출입 여유 정보가 필요합니다: '+other_id)
                local=[point(d['frames'][p['frame_id']],point(d['frames'][other['frame_id']],v),inverse=True) for v in placed(body,other['position'][:2],other['yaw'])]
                intrusion=extra_overlap(corridor,local,old_corridors) if other_id==pid else overlap(corridor,local)
                if intrusion>1e-7:raise ValueError('진입로 통과 여유가 실제 건물·출입 형상과 새로 충돌합니다: '+site_id+' / '+other_id)
            from building_creator.core.vegetation import rows,plant_radius
            from building_creator.core.environment import polygon_distance
            for settings in d['vegetation'].values():
                other=d['frames'][settings['frame_id']]
                for kind,row in rows(settings):
                    local=point(d['frames'][p['frame_id']],point(other,row[:3]),inverse=True)
                    if polygon_distance(*local[:2],corridor)<plant_radius(kind,row[3])-1e-6:raise ValueError('진입로 통과 여유가 기존 식생과 충돌합니다. 식생을 자동 제거하지 않습니다: '+str(row[6] if len(row)>6 else row[:3]))
        # No regeneration: the same actual path becomes explicitly authored.
        s['access_manual']=True;meta['access_hash']=digest(s['access']);validate_access(s)
        proof=s.setdefault('extensions',{}).get(KEY_MOVE,{})
        if proof and proof.get('version')!='1.0.0':raise ValueError('미지원 진입 이동 기록을 보존합니다: '+site_id)
        s['extensions'][KEY_MOVE]={**deepcopy(proof),'version':'1.0.0','access_hash':digest(s['access'])}
        for fid,f in d.get('fences',{}).items():
            current=support_token(d,f)
            if current!=f['support_token']:
                if fid not in attached:raise ValueError('선택하지 않은 이웃 담장의 지면 의존성이 달라집니다: '+fid)
                protected([(fid,f)]);f['support_token']=current;r['revalidated_fences'].append(fid)
            access(d,f,layout(d,f))
        from building_creator.core.yards import refresh
        refresh(environment.data,d,r)
        d['version']=latest_version(d['version'],'1.15.0');d['revision']+=1;desired=validate_change(environment,EnvironmentDocument(d))
        r['after']={'parcel':deepcopy(p),'sites':{site_id:deepcopy(s)},'placements':{pid:deepcopy(pose)},'fences':deepcopy(attached)}
        r['point_ids_before']=before_ids;r['point_ids_after']=list(meta['point_ids']);q.update(environment=desired,blocked=False)
    except (ValueError,KeyError,TypeError,IndexError,ZeroDivisionError) as exc:r['reasons'].append(str(exc))
    return q
