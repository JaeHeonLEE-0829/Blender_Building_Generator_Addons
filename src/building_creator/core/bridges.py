"""Ordinary bridge authority over explicit ground/water/road references.

Straight deck spans and two authored landings are the initial supported route.
Ground is never flattened. Foundations are stored authoring decisions, not
silently resampled whenever the river bed changes.
"""
from copy import deepcopy
import math
from building_creator.core.values import stable_id,validate_id
from building_creator.core.water_network import FIELDS,position,strip
from building_creator.core.parcels import contains_polygon
from building_creator.core.regions import polygon,overlap

VERSION='1.0.0'
ENVIRONMENT_VERSION='1.38.0'
FLAGS=('locked','detached','user_modified','overrides')


def known(record):return isinstance(record,dict) and record.get('bridge_version')==VERSION


def port_profile(bridge):
    half=bridge['width']/2;outer=half+bridge['sidewalk']
    return [(-half,0),(half,0)]+([(-outer,.15),(-half,.15),(half,.15),(outer,.15)] if bridge['sidewalk'] else [])


def number(record,key,lo,hi):
    value=record.get(key)
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError('교량 치수 범위 밖입니다: '+key+' / '+str(record.get('bridge_id','')))
    return value


def shape(bridge):
    """Stable derived part IDs; never another scene or document authority."""
    a,b=bridge['points'];length=math.dist(a[:2],b[:2]);u=[(b[k]-a[k])/length for k in (0,1)];n=[-u[1],u[0]];ramp=bridge['approach_length'];span=length-2*ramp
    width=bridge['width']+2*bridge['sidewalk'];height=bridge['deck_height'];under=height-bridge['deck_thickness'];bid=bridge['bridge_id']
    def at(distance,z):return [a[0]+u[0]*distance,a[1]+u[1]*distance,z]
    path=[list(a),at(ramp,height),at(length-ramp,height),list(b)]
    def support(role,index,distance,along,across):
        p=at(distance,under);area=strip(at(distance-along/2,under),at(distance+along/2,under),across/2)
        return {'part_id':stable_id('bpr',bid,role,index),'role':role,'position':p,'polygon':area,'along':along,'across':across,'top':under}
    count=max(1,math.floor(span/bridge['pier_spacing']));start=(span-(count-1)*bridge['pier_spacing'])/2
    piers=[support('PIER',i,ramp+start+i*bridge['pier_spacing'],bridge['pier_size'],bridge['pier_size']) for i in range(count)]
    abutments=[support('ABUTMENT',i,distance,.6,width+.4) for i,distance in enumerate((ramp,length-ramp))]
    return {'path':path,'direction':u,'normal':n,'length':length,'span':span,'total_width':width,'footprint':strip(a,b,width/2),
            'piers':piers,'abutments':abutments,'supports':piers+abutments,'part_ids':[stable_id('bpr',bid,'DECK'),stable_id('bpr',bid,'RAIL',0),stable_id('bpr',bid,'RAIL',1)]+[p['part_id'] for p in piers+abutments]}


def validate_record(bridge,*,require_foundations=True):
    bid=bridge.get('bridge_id','');validate_id(bid,'brdg')
    if not known(bridge):raise ValueError('미지원 교량 기록을 보존합니다: '+bid)
    if bridge.get('kind') not in ('ROAD','PEDESTRIAN'):raise ValueError('도로교 또는 보행교를 명시하세요: '+bid)
    points=bridge.get('points');ids=bridge.get('point_ids')
    if not isinstance(points,list) or len(points)!=2 or not isinstance(ids,list) or len(ids)!=2 or len(set(ids))!=2:raise ValueError('교량은 두 명시적 진입점과 안정적 점 ID가 필요합니다: '+bid)
    for pid,p in zip(ids,points):validate_id(pid,'brpt');position(p)
    for key,lo,hi in (('width',1.,16.),('sidewalk',0.,3.),('deck_thickness',.2,2.),('approach_length',1.,30.),('pier_spacing',2.,20.),('pier_size',.2,2.),('rail_height',.9,1.5),('water_clearance',.2,20.),('wave_allowance',0.,5.),('channel_clearance',.25,20.),('foundation_embed',.3,10.)):
        number(bridge,key,lo,hi)
    number(bridge,'deck_height',-10000.,10000.)
    if bridge['kind']=='PEDESTRIAN' and bridge['sidewalk']!=0:raise ValueError('보행교는 전체 폭을 통과 폭으로 사용합니다. 별도 보도 폭은0입니다: '+bid)
    if bridge['kind']=='ROAD' and bridge['width']<3:raise ValueError('도로교 차도 폭은3m 이상입니다: '+bid)
    length=math.dist(points[0][:2],points[1][:2]);span=length-2*bridge['approach_length']
    if not 2<=span<=80:raise ValueError('교량의 직선 상판 길이는2–80m이며 양 끝 진입 길이와 구분합니다: '+bid)
    if bridge['pier_size']>=bridge['pier_spacing']:raise ValueError('교각 간격보다 교각이 크거나 같습니다: '+bid)
    limit=.1 if bridge['kind']=='ROAD' else 1.
    if any(abs(bridge['deck_height']-p[2])/bridge['approach_length']>limit+1e-10 for p in points):raise ValueError('교량 진입 종단 경사 제한을 넘습니다: '+bid+' / '+str(limit*100)+'%')
    geometry=shape(bridge)
    if not require_foundations:return geometry
    foundations=bridge.get('foundations',{})
    if set(foundations)!={p['part_id'] for p in geometry['supports']}:raise ValueError('교각·교대 기초의 명시적 대응이 필요합니다. 기초 재설정을 선택하세요: '+bid)
    for part in geometry['supports']:
        f=foundations[part['part_id']]
        if f.get('position')!=part['position'][:2] or type(f.get('bottom')) not in (int,float) or not math.isfinite(f['bottom']) or f['bottom']>=part['top']-.1:raise ValueError('교량 기초 위치·높이가 유효하지 않습니다. 자동 이동하지 않습니다: '+part['part_id'])
    return geometry


def road_bindings(data,bridge):
    """Reuse the existing road's endpoint/segment/physical binding contract."""
    from building_creator.core.road_connections import endpoint,binding
    refs=bridge.get('road_endpoints',[])
    if bridge['kind']=='PEDESTRIAN':
        if refs:raise ValueError('보행교의 도로 끝점 연결은 아직 지원하지 않습니다. 지면 진입점을 명시하세요: '+bridge['bridge_id'])
        return []
    if not isinstance(refs,list) or len(refs)!=2 or refs[0]==refs[1]:raise ValueError('도로교 양쪽의 서로 다른 기존 도로 끝점을 명시하세요: '+bridge['bridge_id'])
    values=[endpoint(data,r.get('road_id'),r.get('point_id')) for r in refs];geometry=shape(bridge)
    for index,value in enumerate(values):
        if any(value[k]!=bridge[k] for k in FIELDS):raise ValueError('교량과 도로의 구역·지면·소유자·프레임이 다릅니다: '+value['road_id'])
        if value['position']!=bridge['points'][index] or value['width']!=bridge['width'] or value['sidewalk']!=bridge['sidewalk']:raise ValueError('교량 진입점·도로 폭·보도 폭 참조가 달라졌습니다. 명시적으로 다시 연결하세요: '+value['road_id'])
        from building_creator.core.frames import point
        frame=data['frames'][bridge['frame_id']];a,b=[point(frame,p) for p in bridge['points']];distance=math.dist(a[:2],b[:2]);direction=[(b[k]-a[k])/distance for k in (0,1)];sign=1 if index==0 else -1
        if math.dist(value['outward'],[sign*v for v in direction])>1e-7:raise ValueError('교량은 정렬된 직선 도로 끝점을 지원합니다. 곡선을 자동으로 펴지 않습니다: '+value['road_id'])
    from building_creator.core.road_lanes import markings
    if values[0]['traffic']!=values[1]['traffic'] or sorted((values[0]['sign']*x,role) for x,role in markings(data['roads'][values[0]['road_id']]))!=sorted((-values[1]['sign']*x,role) for x,role in markings(data['roads'][values[1]['road_id']])):raise ValueError('교량 양 끝의 통행·차로 도색을 안전하게 이어갈 수 없습니다: '+bridge['bridge_id'])
    return [binding(v) for v in values]


def validate(data,*,local=False):
    from building_creator.core.environment import contains
    from building_creator.core.parcels import root
    from building_creator.core.frames import point
    from building_creator.core.water_surface import layout as water_layout
    waters=water_layout(data);used=set();placed=[]
    for bid,bridge in sorted(data.get('bridges',{}).items()):
        if bid!=bridge.get('bridge_id'):raise ValueError('교량 ID가 원래 기록과 다릅니다: '+bid)
        geometry=validate_record(bridge);region=data.get('regions',{}).get(bridge.get('region_id'));ground=data['grounds'].get(bridge.get('ground_id'))
        if region is None or ground is None or any(bridge.get(k)!=region.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('교량의 구역·소유자·프레임·지면 참조가 끊어졌습니다: '+bid)
        if ground['kind']!='TERRAIN' or ground.get('applications') or ground.get('application_target'):raise ValueError('현재 교량은 환경 소유 삼각형 지형을 지원합니다. 외부/복사/연결/적용 지면은 보존합니다: '+bid)
        areas=[geometry['footprint']]+[p['polygon'] for p in geometry['supports']]
        if any(not contains_polygon(polygon(region),area) or not all(contains(ground['bounds'],*p) for p in area) for area in areas):raise ValueError('교량·기초·진입 범위가 지정 지면·구역 밖입니다: '+bid)
        if not local:
            from building_creator.core.road_connections import binding
            captured=bridge.get('road_binding')
            if not isinstance(captured,list) or any(not isinstance(v,dict) for v in captured) or [binding(v) for v in captured]!=road_bindings(data,bridge):raise ValueError('교량의 저장된 도로 끝점·구간·폭 참조가 바뀌었습니다: '+bid)
        for ref in bridge.get('road_endpoints',[]):
            key=(ref['road_id'],ref['point_id'])
            if key in used:raise ValueError('다른 교량이 이미 사용하는 도로 끝점입니다: '+bid+' / '+str(key))
            used.add(key)
        selected=bridge.get('water_ids',[])
        if not isinstance(selected,list) or len(set(selected))!=len(selected):raise ValueError('교량이 지날 기존 수계 ID를 명시적으로 선택하세요: '+bid)
        available={s['identity']:s for s in waters.values()}
        for wid in selected:
            water=available.get(wid)
            if not water or any(water[k]!=bridge[k] for k in FIELDS):raise ValueError('교량의 명시적 수계 참조가 끊어졌거나 다른 소유 범위입니다: '+bid+' / '+wid)
        # All supports are centred on the straight span between the landings.
        # Only a wider support can meet a bank that misses that entire span.
        overhangs=[p for p in geometry['supports'] if p['across']>geometry['total_width']]
        crossed_water=False;crossed_edge=False
        for water in waters.values():
            if water['ground_id']!=bridge['ground_id']:continue
            deck_overlap=overlap(geometry['footprint'],water['outline'])>1e-8
            if water['identity'] not in selected:
                if deck_overlap:raise ValueError('선택하지 않은 수계에도 교량이 영향을 줍니다: '+bid+' / '+water['identity'])
                for support in overhangs:
                    if overlap(support['polygon'],water['outline'])>1e-8:
                        raise ValueError('교량 기초가 선택하지 않은 수계를 침범합니다: '+bid+' / '+support['part_id']+' / '+water['identity'])
            if not deck_overlap:continue
            for a,b in ((geometry['path'][0],geometry['path'][1]),(geometry['path'][-2],geometry['path'][-1])):
                if overlap(strip(a,b,geometry['total_width']/2),water['outline'])>1e-8:raise ValueError('교량 진입 경사가 수계·강변 안에 있습니다. 지면을 자동 평탄화하지 않습니다: '+bid+' / '+water['identity'])
            from building_creator.core.ground_surface import clip_halfplane,polygon_area
            levels=[]
            for face in water['water_faces']:
                piece=[water['water_vertices'][i] for i in face]
                for a,b in zip(geometry['footprint'],geometry['footprint'][1:]+geometry['footprint'][:1]):piece=clip_halfplane(piece,a,b)
                if polygon_area(piece)>1e-10:levels.extend(p[2] for p in piece)
            under=bridge['deck_height']-bridge['deck_thickness']
            if levels:
                crossed_water=True
                crossed_edge|=water['identity'] in data.get('water_edges',{})
                if under-max(levels)-bridge['wave_allowance']<bridge['water_clearance']-1e-9:raise ValueError('상판 하부·수위·변위의 지정 여유 공간이 부족합니다: '+bid+' / '+water['identity'])
        if selected and not crossed_water:raise ValueError('선택한 실제 수면 위를 지나는 교량 경로가 아닙니다: '+bid)
        if selected and not crossed_edge:raise ValueError('현재 교량은 기존 수계 구간의 실제 수면을 건너야 합니다. 연결점 끝마감만 지나는 교량은 지원하지 않습니다: '+bid)
        from building_creator.core.water_network import route
        for wid in selected:
            edge=data.get('water_edges',{}).get(wid)
            if not edge:continue
            if bridge['channel_clearance']>edge['width']:raise ValueError('유지할 수로 폭이 실제 수면 폭보다 큽니다: '+bid+' / '+wid)
            path=route(data,edge)
            corridor=[strip(a,b,bridge['channel_clearance']/2) for a,b in zip(path,path[1:])]
            for support in geometry['supports']:
                if any(overlap(support['polygon'],area)>1e-8 for area in corridor):
                    subject='교대가' if support['role']=='ABUTMENT' else '교각이'
                    raise ValueError(subject+' 지정 수로 유지 공간을 침범합니다: '+bid+' / '+support['part_id']+' / '+wid)
        world=(lambda area:area) if local else (lambda area:[point(data['frames'][bridge['frame_id']],p)[:2] for p in area]);gid=bridge['ground_id'] if local else root(data,bridge['ground_id']);world_areas=[world(poly) for poly in areas];placed.append((bid,gid,world_areas))
        def protected(identity,record,polys):
            other=record['ground_id'] if local else root(data,record['ground_id'])
            if other!=gid:return
            frame=None if local else data['frames'][record['frame_id']]
            if any(overlap(area,poly if local else [point(frame,p)[:2] for p in poly])>1e-8 for poly in polys for area in world_areas):raise ValueError('교량·진입·교각·교대가 기존 보호 대상과 충돌합니다: '+bid+' / '+identity)
        from building_creator.core.environment import road_strips
        for category in ('sites','parcels'):
            for key,record in data.get(category,{}).items():
                protected(key,record,[record['polygon']])
                if category=='sites':protected(key,record,[strip(a,b,.95) for a,b in zip(record.get('access',[]),record.get('access',[])[1:])])
        for rid,r in data['roads'].items():protected(rid,r,road_strips(r))
        from building_creator.core.fences import layout as fence_layout
        for fid,f in data.get('fences',{}).items():protected(fid,f,[p['footprint'] for p in fence_layout(data,f)])
        from building_creator.core.facilities import areas as facility_areas
        for fid,f in data.get('facilities',{}).items():protected(fid,f,facility_areas(f))
    for i,(bid,gid,areas) in enumerate(placed):
        for other,ogid,other_areas in placed[i+1:]:
            if gid==ogid and any(overlap(area,other_area)>1e-8 for area in areas for other_area in other_areas):raise ValueError('기존 교량과 영향 범위가 겹칩니다: '+bid+' / '+other)


def project_roads(data,roads):
    """Derived open caps only. Ordinary roads and soil inputs stay unchanged."""
    if not data.get('bridges'):return roads
    result=deepcopy(roads)
    for bridge in data['bridges'].values():
        for endpoint in bridge.get('road_endpoints',[]):
            r=result[endpoint['road_id']];r.setdefault('_open_ends',[]).append('START' if endpoint['point_id']==r['point_ids'][0] else 'END');r['_open_ends']=sorted(set(r['_open_ends']))
    return result
