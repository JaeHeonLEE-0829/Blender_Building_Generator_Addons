"""Cultivation is a parcel use, not a second parcel/site authority."""
import math

KEY='org.buildingcreator.cultivation'
VERSION='1.0.0'
SURFACE_VERSION='1.1.0'
ROW_VERSION='1.2.0'
ENVIRONMENT_VERSION='1.40.0'
FIELDS=('level','dike_height','dike_width','row_spacing','plant_spacing','crop_height','seed')
EDIT_FIELDS=(*tuple(k for k in FIELDS if k!='level'),'row_yaw')


def record(parcel):return parcel.get('extensions',{}).get(KEY)


def known(value):return isinstance(value,dict) and value.get('version') in (VERSION,SURFACE_VERSION,ROW_VERSION)


def follows(parcel):return isinstance(record(parcel),dict) and record(parcel).get('version') in (SURFACE_VERSION,ROW_VERSION)


def bounds(parcel):
    p=parcel['polygon'];xs=sorted(set(v[0] for v in p));ys=sorted(set(v[1] for v in p))
    if len(p)!=4 or len(xs)!=2 or len(ys)!=2 or set(map(tuple,p))!={(x,y) for x in xs for y in ys}:
        raise ValueError('현재 경작 필지는 로컬 축과 일치하는 사각형입니다. 경작 데이터가 있는 경계를 임의 다각형으로 바꾸지 않습니다.')
    return xs[0],ys[0],xs[1],ys[1]


def validate(document):
    d=document.data
    from building_creator.core.regions import overlap
    from building_creator.core.parcels import root
    from building_creator.core.frames import point
    for pid,p in d.get('parcels',{}).items():
        v=record(p)
        if v is None:continue
        if not known(v) or not document._local and d['version'] not in (ENVIRONMENT_VERSION,'1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):raise ValueError('경작 필지는 명시적인 Environment1.40 또는 혼합1.41과 지원 자원 버전이 필요합니다: '+pid)
        ground=d['grounds'][p['ground_id']]
        if ground['kind']!='TERRAIN' or ground.get('applications') or ground.get('application_target'):raise ValueError('기존 외부·복사·적용 지면을 경작지로 자동 변경하지 않습니다: '+pid)
        if follows(p):
            if v.get('support')!='TERRAIN':raise ValueError('경작 지형 추종은 명시적인 TERRAIN 지지만 지원합니다: '+pid)
            from building_creator.core.environment import bounds_of
            x0,y0,x1,y1=bounds_of(p['polygon'])
        else:x0,y0,x1,y1=bounds(p)
        for field,lo,hi in [('level',-1000,1000),('dike_height',.1,1.5),('dike_width',.25,2),('row_spacing',.5,3),('plant_spacing',.4,3),('crop_height',.15,1.8)]:
            value=v.get(field)
            if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError('경작 치수 범위 밖입니다: '+pid+' / '+field)
        if type(v.get('seed')) is not int:raise ValueError('경작 시드는 정수입니다: '+pid)
        if v['version']==ROW_VERSION and (type(v.get('row_yaw')) not in (int,float) or not math.isfinite(v['row_yaw']) or not -math.pi<=v['row_yaw']<=math.pi):raise ValueError('경작 줄 방향은 유한한 로컬 Z 회전 -180–180도입니다: '+pid)
        if min(x1-x0,y1-y0)<2*v['dike_width']+3:raise ValueError('둑·경작 열을 수용할 필지 너비가 부족합니다: '+pid)
        if math.ceil((x1-x0)/v['row_spacing'])*math.ceil((y1-y0)/v['plant_spacing'])>(50000 if follows(p) else 10000):raise ValueError('경작 격자 후보 한도를 초과합니다. 품질을 낮춰 대체하지 않습니다: '+pid)
        # The explicit flat support is checked at every terrain vertex and all
        # boundary corners. No hidden flattening or widening of protected soil.
        roads=[r for r in d['roads'].values() if r['ground_id']==p['ground_id']];sites=[s for s in d['sites'].values() if s['ground_id']==p['ground_id']];strokes=[s for s in d['strokes'] if s['ground_id']==p['ground_id']]
        if follows(p):
            from building_creator.core.cultivation_surface import validate_support
            validate_support(document,p)
        else:
            from building_creator.generators.environment import constrained_height
            step=ground['cell_size'];xs=[x0,x1,*[i*step for i in range(math.ceil(x0/step),math.floor(x1/step)+1)]];ys=[y0,y1,*[i*step for i in range(math.ceil(y0/step),math.floor(y1/step)+1)]]
            if any(abs(constrained_height(ground,x,y,sites,roads,strokes)-v['level'])>1e-7 for x in xs for y in ys):raise ValueError('경작 필지의 지정 평면 지지를 보존할 수 없습니다. 지면·보호 높이를 자동 변경하지 않습니다: '+pid)
        if any(s.get('parcel_id')==pid for s in sites):raise ValueError('경작 중인 필지에는 건물 보호 대지를 겹치지 않습니다. 명시적 용도 전환이 필요합니다: '+pid)
        if p.get('yard') or any(f.get('parcel_id')==pid for f in d.get('fences',{}).values()):raise ValueError('마당·담장이 있는 필지를 경작지로 덮어쓰지 않습니다: '+pid)
        if not document._local:
            from building_creator.core.water_surface import layout
            poly=[point(d['frames'][p['frame_id']],q) for q in p['polygon']]
            for wid,water in layout(d).items():
                if root(d,water['ground_id'])==root(d,p['ground_id']) and overlap(poly,[point(d['frames'][water['frame_id']],q) for q in water['outline']])>1e-7:raise ValueError('배수 하상·강변과 경작 필지가 충돌합니다: '+pid+' / '+wid)
            from building_creator.core.vegetation import rows,plant_radius
            from building_creator.core.environment import polygon_distance
            for gid,settings in d.get('vegetation',{}).items():
                if root(d,gid)!=root(d,p['ground_id']):continue
                frame=d['frames'][settings['frame_id']]
                for kind,row in rows(settings):
                    xy=point(frame,row[:3])[:2]
                    if polygon_distance(*xy,poly)<plant_radius(kind,row[3])-1e-7:raise ValueError('경작 필지가 기존 식생과 충돌합니다. 자동 이동·삭제하지 않습니다: '+pid+' / '+str(row[6] if len(row)>6 else kind+' '+str(row[:2])))


def assert_change(previous,desired):
    if previous is None:return
    from building_creator.core.cultivation_use import KEY as HISTORY,history,known as known_history
    for pid,p in previous.data.get('parcels',{}).items():
        if HISTORY not in p.get('extensions',{}):continue
        saved=history(p);after=desired.data.get('parcels',{}).get(pid)
        candidates=[after] if after else [q for q in desired.data.get('parcels',{}).values() if all(q.get(k)==p.get(k) for k in ('owner_id','frame_id','ground_id','region_id'))]
        if not known_history(saved) or not any(q is not None and known_history(history(q)) and all(history(q)['records'].get(k)==v for k,v in saved['records'].items()) for q in candidates):raise ValueError('원본 경작 보관 설정을 삭제·덮어쓰지 않습니다. 명시적 병합에서도 같은 소유 범위에 정확히 보존해야 합니다: '+pid)
    for pid,p in previous.data.get('parcels',{}).items():
        v=record(p)
        if v is None or desired.data.get('parcels',{}).get(pid)==p:continue
        after=desired.data.get('parcels',{}).get(pid)
        new=record(after) if after else None
        if any(any(item.get(k) for k in ('locked','detached','user_modified','overrides')) for item in (p,v,previous.data['grounds'][p['ground_id']],previous.data['regions'][p['region_id']],previous.data.get('frames',{}).get(p.get('frame_id'),{}),previous.data.get('villages',{}).get(p.get('owner_id'),{}))):raise ValueError('잠금·분리·직접 수정 경작 필지를 보존합니다: '+pid)
        from building_creator.core.cultivation_use import authorized_retirement
        if authorized_retirement(p,after):continue
        if new is not None:
            from building_creator.core.cultivation_use import check_protected
            check_protected(desired,pid)
        structural=set(EDIT_FIELDS)-{'row_yaw'}
        if v['version']==ROW_VERSION:structural.add('row_yaw')
        # Only this explicit schema conversion is allowed. The original level,
        # scope and unknown data remain byte-value exact; reading never upgrades.
        if v['version']==VERSION and new and new.get('version') in (SURFACE_VERSION,ROW_VERSION) and new.get('support')=='TERRAIN':
            if 'support' in v:raise ValueError('이전 경작 자료의 알 수 없는 support 값을 덮어쓰지 않습니다: '+pid)
            structural.update(('version','support'))
        if v['version'] in (VERSION,SURFACE_VERSION) and new and new.get('version')==ROW_VERSION and new.get('support')=='TERRAIN':
            if 'row_yaw' in v:raise ValueError('이전 경작 자료의 알 수 없는 row_yaw 값을 덮어쓰지 않습니다: '+pid)
            structural.update(('version','row_yaw'))
        if new is None or {k:x for k,x in new.items() if k not in structural}!={k:x for k,x in v.items() if k not in structural}:raise ValueError('경작 용도·보호 높이·미지 데이터를 제거/교체하지 않습니다. 명시적 용도 편집이 필요합니다: '+pid)
