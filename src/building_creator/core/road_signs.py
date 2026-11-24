"""Direction-bound signs on existing facility/road/junction authorities."""
import math
from building_creator.assets.road_signs import VERSION,PROFILES,FIELDS,parameters

def known(value):return isinstance(value,dict) and value.get('version')==VERSION

def validate(d,facility):
    """No nearest road, inferred exit, automatic scaling or target replacement."""
    from building_creator.core.facility_surface import known as known_surface,resolve
    from building_creator.core.road_junctions import shape
    kind=facility['asset_kind'];value=parameters(facility.get('road_sign'));fid=facility['facility_id'];binding=facility.get('surface_binding')
    if kind not in PROFILES:raise ValueError('지원하지 않는 실제 도로 표지 자산입니다: '+fid)
    if facility.get('asset_copy'):
        from building_creator.application.commands.facility_asset_candidates import candidate
        from building_creator.assets.sign_contract import validate as sign_art
        projection=candidate(facility['asset_copy'],kind)
        sign_art(facility['asset_copy']['asset'],projection['ports'],value)
    if not known_surface(binding):raise ValueError('도로 표지는 기존 도로·구간의 보도 또는 도로변 지면과 진행 방향을 명시적으로 연결해야 합니다: '+fid)
    resolve(d,binding,facility);rid=binding['road_id'];road=d['roads'][rid];index=road['segment_ids'].index(binding['segment_id']);a,b=road['points'][index:index+2];length=math.dist(a[:2],b[:2]);axis=[(b[k]-a[k])/length for k in (0,1)];travel=1 if value['travel']=='FORWARD' else -1
    if binding['mode']=='ROADSIDE':
        from building_creator.core.road_lanes import layout
        lanes=layout(road);driving_side=lanes.get('forward_side') if lanes is not None else road.get('traffic')
        if driving_side!=('RIGHT' if value['rule']=='KR' else 'LEFT'):raise ValueError('도로변 표지의 한국/일본 규칙과 기존 도로의 정방향 차로 측이 다릅니다. 도로를 자동 변경하지 않습니다: '+fid+' / '+rid)
    side=('RIGHT' if value['rule']=='KR' else 'LEFT') if travel==1 else ('LEFT' if value['rule']=='KR' else 'RIGHT');facing='OPPOSITE' if travel==1 else 'ALONG'
    if binding['side']!=side or binding['facing']!=facing:raise ValueError('표지의 명시한 진행 방향·기반 시설 규칙에는 '+side+' 보도/도로변 / '+facing+' 정면이 필요합니다. 자동 회전·재연결하지 않습니다: '+fid+' / '+rid)
    jid=value['junction_id'];junction=d.get('road_junctions',{}).get(jid)
    if kind!='SIGN_SPEED' or jid:
        if not junction or not any(m['road_id']==rid and m['segment_id']==binding['segment_id'] for m in junction['members']):raise ValueError('표지의 명시적 교차로·도로·구간 참조가 끊어졌습니다: '+fid+' / '+jid)
        if any(junction.get(k)!=facility.get(k) for k in ('owner_id','frame_id','ground_id','region_id')):raise ValueError('표지와 대상 교차로의 소유자·프레임·지면·구역이 다릅니다: '+fid+' / '+jid)
        station=sum((junction['center'][k]-a[k])*axis[k] for k in (0,1));distance=travel*(station-binding['station'])
        if not 1<=distance<=60:raise ValueError('표지 대상은 명시한 진행 방향의 1–60m 앞에 있어야 합니다: '+fid+' / '+jid)
        member=next(n for n,m in enumerate(junction['members']) if m['road_id']==rid);extent=shape(d,junction)[2 if member==0 else 3]
        if distance<=extent+1:raise ValueError('표지 받침·사용 여유를 교차부 안에 놓지 않습니다: '+fid+' / '+jid)
    if kind=='SIGN_CROSSING':
        from building_creator.core.road_crossings import known as known_crossing,layout
        from building_creator.core.road_junctions import basis,position
        child=junction.get('crossings',{}).get(value['crossing_id'])
        if not known_crossing(child) or child['road_id']!=rid or child['segment_id']!=binding['segment_id']:raise ValueError('횡단 표지의 명시한 횡단보도·진행 도로 참조가 끊어졌습니다: '+fid+' / '+value['crossing_id'])
        item=layout(d,junction,child);u,v=basis(d,junction);center=position(*item['center'],junction['center'][2],junction['center'],u,v);distance=travel*(sum((center[k]-a[k])*axis[k] for k in (0,1))-binding['station'])
        if not 1<=distance<=60:raise ValueError('명시한 횡단보도가 표지 진행 방향 1–60m 앞에 있지 않습니다: '+fid+' / '+value['crossing_id'])
    if kind=='SIGN_DIRECTION':
        exit_id=value['exit_road_id'];member=next((m for m in junction['members'] if m['road_id']==exit_id),None)
        if member is None:raise ValueError('방향 표지의 기존 출구 도로를 명시적으로 선택하세요: '+fid+' / '+exit_id)
        direction=[travel*x for x in axis]
        if value['arrow']=='LEFT':direction=[-direction[1],direction[0]]
        if value['arrow']=='RIGHT':direction=[direction[1],-direction[0]]
        target=d['roads'][exit_id];i=target['segment_ids'].index(member['segment_id']);available=False
        for p in target['points'][i:i+2]:
            delta=[p[k]-junction['center'][k] for k in (0,1)];span=math.hypot(*delta)
            if span>1 and sum(delta[k]*direction[k] for k in (0,1))/span>1-1e-6:available=True
        if not available:raise ValueError('선택한 교차로·출구 도로에는 표지 화살표의 실제 연결 방향이 없습니다: '+fid+' / '+jid+' / '+exit_id)
    return {'facility_id':fid,'road_id':rid,'segment_id':binding['segment_id'],'rule':value['rule'],'travel':value['travel'],'junction_id':jid,'crossing_id':value['crossing_id'],'exit_road_id':value['exit_road_id']}
