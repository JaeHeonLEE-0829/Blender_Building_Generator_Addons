"""Explicit replacement of an existing parcel's road/access binding. Pure data."""
from copy import deepcopy
import math
from building_creator.core.environment import EnvironmentDocument,segment_distance,contains,road_strips
from building_creator.core.road_frontage import KEY,bind,VERSION
from building_creator.core.roads import identities
from building_creator.core.parcels import root,contains_polygon
from building_creator.core.regions import polygon,overlap
from building_creator.core.fences import layout,access,rectangle,support_token
from building_creator.core.values import digest
from building_creator.application.commands.parcel_movement import protected,close,KEY_MOVE
from building_creator.application.commands.environment import placement_connection,validate_change

TARGET='entry_target'

def crossing(poly,path):
    """Find the sole outside-to-inside parcel boundary crossing, no nearest edge."""
    hits=[]
    for x,y in zip(path,path[1:]):
        dx,dy=y[0]-x[0],y[1]-x[1]
        for a,b in zip(poly,poly[1:]+poly[:1]):
            ex,ey=b[0]-a[0],b[1]-a[1];den=dx*ey-dy*ex
            if abs(den)<1e-9:continue
            qx,qy=a[0]-x[0],a[1]-x[1];t=(qx*ey-qy*ex)/den;u=(qx*dy-qy*dx)/den
            if 1e-8<t<1-1e-8 and -1e-8<=u<=1+1e-8:
                value=[x[0]+t*dx,x[1]+t*dy]
                if not any(math.dist(value,h[0])<1e-6 for h in hits):hits.append((value,[-dx/math.hypot(dx,dy),-dy/math.hypot(dx,dy)]))
    if len(hits)!=1:raise ValueError('진입 경로가 선택 필지 경계를 유일하게 통과해야 합니다. 복잡한 경로는 수동 편집이 필요합니다.')
    return hits[0]

def propose(environment,city,parcel_id,road_id,segment_id,site_id,along,shapes,gate_id=''):
    r={'action':'RECONNECT','parcel_id':parcel_id,'placement_ids':[],'site_ids':[],'fence_ids':[],'revalidated_fences':[],
       'road_ids':[],'before':{},'after':{},'reasons':[],'bodies':[],
       'fixed':['건물·설계·필지 경계·담장·대문·마당','도로·보호 높이','기존 식생·사용자 수정·잠금·미지 데이터']}
    q={'environment':environment,'city':city,'report':r,'blocked':True}
    try:
        if environment.read_only or city.read_only:raise ValueError('편집 가능한 기존 환경·도시가 필요합니다.')
        d=environment.to_dict();parcel=d.get('parcels',{}).get(parcel_id);site=d['sites'].get(site_id);road=d['roads'].get(road_id)
        if not parcel or not site or not road:raise ValueError('필지·도로·진입 대상 site를 명시적으로 선택하세요: '+str([parcel_id,road_id,site_id]))
        if site.get('parcel_id')!=parcel_id:raise ValueError('선택 진입 대상이 필지에 속하지 않습니다: '+site_id+' / '+parcel_id)
        pid=site.get('placement_id');pose=city.data['placements'].get(pid)
        if not pose or pose.get('site_id')!=site_id:raise ValueError('기존 건물·대지 참조가 끊어졌습니다: '+site_id)
        r.update(placement_ids=[pid],site_ids=[site_id])
        for item in (site,road,pose):
            if any(item.get(k)!=parcel[k] for k in ('owner_id','frame_id')) or ('ground_id' in item and item['ground_id']!=parcel['ground_id']):raise ValueError('재연결 대상의 소유자·프레임·지면이 다릅니다: '+str([parcel_id,road_id,site_id]))
        if road.get('region_id',parcel['region_id'])!=parcel['region_id']:raise ValueError('선택 도로가 다른 구역입니다: '+road_id)
        protected([(parcel_id,parcel),(site_id,site),(pid,pose),(road_id,road),(parcel['owner_id'],d.get('villages',{}).get(parcel['owner_id'],{})),(parcel['region_id'],d['regions'][parcel['region_id']]),(parcel['ground_id'],d['grounds'][parcel['ground_id']]),(root(d,parcel['ground_id']),d['grounds'][root(d,parcel['ground_id'])])],allow_authored_access=True)
        if d['grounds'][root(d,parcel['ground_id'])].get('applications'):raise ValueError('0.8.11 적용 지형의 진입 재연결은 적용을 Undo한 뒤 수행하세요: '+parcel_id)
        point_ids,segment_ids=identities(road,road_id)
        if segment_id not in segment_ids:raise ValueError('선택한 도로 구간 참조가 끊어졌습니다: '+road_id+' / '+segment_id)
        from building_creator.core.road_curves import curved
        index=segment_ids.index(segment_id);a,b=road['points'][index:index+2];is_curve=curved(road,segment_id)
        if is_curve:
            from building_creator.core.curve_frontage import segment_profile
            curve_points,curve_miters,curve_stations=segment_profile(road,index);length=curve_stations[-1]
        else:length=math.dist(a[:2],b[:2])
        if type(along) not in (int,float) or not math.isfinite(along) or not 1.05<=along<=length-1.05:raise ValueError('도로 접속 위치는 선택 구간 안쪽 1.05m 여유를 확보해야 합니다: '+segment_id)
        fids={fid:f for fid,f in d.get('fences',{}).items() if parcel_id in ([m['parcel_id'] for m in f['shared']['members']] if f.get('shared') else [f['parcel_id']])}
        r['fence_ids']=sorted(fids);protected(list(fids.items()))
        for fid,f in fids.items():protected([(eid,e) for eid,e in f['edges'].items()]+[(f.get('gate',{}).get('gate_id',''),f.get('gate',{}))])
        gates=[f for f in fids.values() if f.get('gate',{}).get('site_id')==site_id]
        if len(gates)>1 or (gates and gates[0]['gate']['gate_id']!=gate_id) or (gate_id and not gates):raise ValueError('기존 진입 대상 대문 ID를 명시적으로 선택하세요: '+site_id+' / '+str([f.get('gate',{}).get('gate_id') for f in gates]))
        old_front=deepcopy(parcel.get('extensions',{}).get(KEY,{}));old_path=deepcopy(site.get('access',[]))
        from building_creator.core.road_frontage import SUPPORTED
        if old_front and old_front.get('version') not in SUPPORTED:raise ValueError('미지원 전면 기록을 보존합니다. 자동으로 현재 형식으로 덮어쓰지 않습니다: '+parcel_id)
        if len(old_path)<2:raise ValueError('기존 자동 진입 경로가 필요합니다. 수동 경로를 새로 추측하지 않습니다: '+site_id)
        proof=site.get('extensions',{}).get(KEY_MOVE)
        if proof is not None:
            generated=proof.get('version')=='1.0.0' and proof.get('access_hash')==digest(old_path)
        else:
            from building_creator.core.road_frontage import CURVED_VERSION
            _,canonical,_=placement_connection(environment,city,pid,shapes[pose['design_id']],site['ground_id'],site.get('margin',3),False,parcel_id,preserve_road=old_front.get('version')==CURVED_VERSION)
            generated=close(old_path,canonical.get('access',[]))
        from building_creator.core.access import known,metadata,protect_points,translated
        authored=known(site)
        if not generated or (site.get('access_manual') and not authored):raise ValueError('수동·직접 편집된 진입 경로는 자동 덮어쓰지 않습니다: '+site_id)
        if authored:protect_points(site,[0])
        r['before']={'parcel':deepcopy(parcel),'sites':{site_id:deepcopy(site)},'placements':{pid:deepcopy(pose)},'fences':deepcopy(fids)}
        if is_curve:
            from building_creator.core.curve_frontage import at_station
            center,n=at_station(curve_points,curve_miters,curve_stations,along)
        else:
            u=[(b[i]-a[i])/length for i in (0,1)];n=[-u[1],u[0]];center=[a[i]+u[i]*along for i in (0,1)]
        # The target is the user's existing access/gate, never another parcel.
        side=1 if sum((old_path[-1][i]-center[i])*n[i] for i in (0,1))>0 else -1;edge=road['width']/2+road.get('sidewalk',0)
        start=[center[i]+side*n[i]*edge for i in (0,1)]
        if is_curve:
            from building_creator.core.roads import support
            distance,level=support(road,*start)
            if distance>1e-6:raise ValueError('곡선의 선택 지점에 실제 도로 표면이 없습니다: '+segment_id)
            start.append(level+.15)
        else:start.append(a[2]+along/length*(b[2]-a[2])+.15)
        prior_target=old_front.get(TARGET,{})
        prefix=bool(prior_target.get('external_prefix'))
        if math.dist(start,old_path[0])<1e-7:new_path=old_path
        elif prefix and prior_target.get('site_id')==site_id:new_path=[start,*old_path[1:]]
        else:new_path=[start,*old_path];prefix=True
        front_point,direction=crossing(parcel['polygon'],new_path)
        # Retain every old internal point/crossing and protected gate level.
        site['access']=new_path
        # The new exterior connector is a raised path over the existing ground.
        # It must not reorder old ramp constraints and deform soil at a fixed
        # gate. The access list remains the sole path authority; this index only
        # selects its existing soil-influencing suffix, never a second path.
        if prefix:site['access_terrain_start']=site.get('access_terrain_start',0)+1 if len(new_path)>len(old_path) else max(1,site.get('access_terrain_start',0))
        if authored:
            if len(new_path)>len(old_path):
                from building_creator.core.values import new_id
                metadata(site)['point_ids'].insert(0,new_id('apt'))
            translated(site)
        from building_creator.core.regions import meet
        for i,(x,y) in enumerate(zip(new_path,new_path[1:])):
            if i:
                old=new_path[i-1];v=[x[k]-old[k] for k in (0,1)];w=[y[k]-x[k] for k in (0,1)]
                if abs(v[0]*w[1]-v[1]*w[0])<1e-8 and sum(v[k]*w[k] for k in (0,1))<0:raise ValueError('진입 연결이 기존 경로를 되짚습니다. 복잡한 연결은 명시적 경로 편집이 필요합니다: '+site_id)
            for j,(a0,b0) in enumerate(zip(new_path,new_path[1:])):
                if j>i+1 and meet(x,y,a0,b0):raise ValueError('새 진입 연결이 기존 경로와 자기 교차합니다: '+site_id)
        for x,y in zip(new_path,new_path[1:]):
            length_xy=math.dist(x[:2],y[:2])
            if length_xy<.01 or abs(y[2]-x[2])/length_xy>.15:raise ValueError('진입로 퇴화 또는 종단 경사 15% 초과: '+site_id)
        head=rectangle(new_path[0],new_path[1],1.05)
        from building_creator.core.road_junctions import project
        from building_creator.core.roads import support
        _,road_level=support(project(d)[road_id],*start[:2])
        if abs(start[2]-road_level-.15)>.001:raise ValueError('선택 접속 위치의 실제 교차로/도로 종단 높이가 기록과 다릅니다: '+road_id)
        if not contains_polygon(polygon(d['regions'][parcel['region_id']]),head) or not all(contains(d['grounds'][parcel['ground_id']]['bounds'],*v) for v in head):raise ValueError('재연결 통과 여유가 구역·지면 범위 밖입니다: '+site_id)
        for sid,s in d['sites'].items():
            if root(d,s['ground_id'])==root(d,site['ground_id']) and sid!=site_id:
                from building_creator.core.frames import point
                poly=[point(d['frames'][parcel['frame_id']],point(d['frames'][s['frame_id']],v),inverse=True) for v in s['polygon']]
                if overlap(head,poly)>1e-7:raise ValueError('재연결 구간이 다른 보호 대지와 충돌합니다: '+sid)
        for other,par in d['parcels'].items():
            if other!=parcel_id and par['frame_id']==parcel['frame_id'] and overlap(head,par['polygon'])>1e-7:raise ValueError('재연결 구간이 선택하지 않은 필지를 침범합니다: '+other)
        for other,rr in d['roads'].items():
            if other==road_id or root(d,rr['ground_id'])!=root(d,site['ground_id']):continue
            from building_creator.core.frames import point
            if any(overlap(head,[point(d['frames'][parcel['frame_id']],point(d['frames'][rr['frame_id']],v),inverse=True) for v in strip])>1e-7 for strip in road_strips(rr)):raise ValueError('재연결 구간이 다른 도로·보도를 가로지릅니다. 복잡한 연결은 명시적 경로 편집이 필요합니다: '+other)
        if is_curve:
            from building_creator.core.curve_frontage import project_station
            values=[station for v in parcel['polygon'] for station in project_station(curve_points,curve_stations,v)]
        else:values=[sum((v[i]-a[i])*u[i] for i in (0,1)) for v in parcel['polygon']]
        span=[min(values),max(values)]
        if min(span)<0 or max(span)>length:raise ValueError('필지 전면 투영이 선택한 도로 구간 밖입니다: '+segment_id)
        front=deepcopy(old_front);front.update(version=VERSION,road_id=road_id,segment=index+1,span=span,
            road_snapshot={k:deepcopy(road.get(k,0)) for k in ('points','width','sidewalk')},side='LEFT' if side>0 else 'RIGHT',
            entry={'front':front_point,'road_edge':start[:2],'direction':direction},road_setback=math.dist(front_point,start[:2]),
            entry_target={'version':'1.0.0','site_id':site_id,'gate_id':gate_id,'external_prefix':prefix})
        if 'segment_ids' in road:front=bind(front,road,index)
        parcel.setdefault('extensions',{})[KEY]=front
        site.setdefault('extensions',{})[KEY_MOVE]={**deepcopy(proof or {}),'version':'1.0.0','access_hash':digest(new_path)}
        for fid,f in d.get('fences',{}).items():
            token=support_token(d,f)
            if token!=f['support_token']:
                protected([(fid,f)])
                if f['owner_id']!=parcel['owner_id']:raise ValueError('다른 소유자 담장의 지면 의존성 변경입니다: '+fid)
                f['support_token']=token;r['revalidated_fences'].append(fid)
        for f in fids.values():access(d,f,layout(d,f))
        if front==old_front and new_path==old_path:raise ValueError('선택한 연결이 이미 같습니다. 중복 재실행하지 않습니다: '+parcel_id)
        from building_creator.core.environment import latest_version
        from building_creator.core.yards import refresh as refresh_yards
        refresh_yards(environment.data,d,r)
        d['version']=latest_version(d['version'],'1.32.0' if is_curve else '1.13.0');d['revision']+=1
        desired=validate_change(environment,EnvironmentDocument(d))
        r['after']={'parcel':deepcopy(parcel),'sites':{site_id:deepcopy(site)},'placements':{pid:deepcopy(pose)},'fences':deepcopy(fids)}
        r['old_front']=old_front;r['new_front']=deepcopy(front);r['road_ids']=sorted({road_id,*([old_front['road_id']] if old_front.get('road_id') in d['roads'] else [])})
        from building_creator.core.parcel_layout import placed
        shape=shapes[pose['design_id']];body=placed(shape['body'],pose['position'][:2],pose['yaw']) if shape.get('body') else []
        r['bodies']=[{'placement_id':pid,'parcel_id':parcel_id,'body':body,'site':deepcopy(site),'reasons':[]}]
        q.update(environment=desired,blocked=False)
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:r['reasons'].append(str(exc))
    return q
