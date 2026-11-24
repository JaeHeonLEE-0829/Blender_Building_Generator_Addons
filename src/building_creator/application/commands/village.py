"""Explicit village migration, capture and merge; proposals never touch a scene."""
from copy import deepcopy
from building_creator.core.environment import EnvironmentDocument, VILLAGE_VERSION, bounds_of
from building_creator.core.city import CityDocument
from building_creator.core.frames import point, validate, resolve
from building_creator.core.values import new_id, digest, seed_for, canonical_json
from building_creator.generators.environment import EnvironmentGenerator

FORMAT='org.buildingcreator.village_preset'
CATEGORIES=('grounds','regions','roads','sites','water_nodes','water_edges','parcels','facilities','vegetation')
SOURCE_RECORD='org.buildingcreator.village.source_documents'


def _water_point_guard(environment,vid=None):
    for eid,edge in environment.data.get('water_edges',{}).items():
        if vid is not None and edge.get('owner_id')!=vid:continue
        locked=sorted(pid for pid,value in edge.get('point_locks',{}).items() if value)
        if locked:raise ValueError('잠긴 수계 제어점은 마을 좌표계 변경·이동·삭제 전에 명시적으로 해제하세요: '+eid+' / '+', '.join(locked))


def upgrade(environment,city):
    """Identity world frame, no geometry/ID/extension migration on read."""
    if environment.read_only or city.read_only:raise ValueError('Newer documents are read-only')
    if environment.data['version'] in (VILLAGE_VERSION,'1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.39.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):
        if city.data['version']!='1.2.0':raise ValueError('Environment/city frame transition is incomplete')
        return environment,city
    if city.data['version']=='1.2.0':
        raise ValueError('마을 도시의 좌표계 환경 문서가 없습니다. 원본을 복원하거나 명시적으로 다시 연결하세요.')
    fid=new_id('frame');owner=environment.building_id
    def env(d):
        d['version']=VILLAGE_VERSION
        d.update(villages={},frames={fid:{'origin':[0,0,0],'yaw':0,'owner_id':owner}},connections={})
        d.setdefault('parcels',{});d.setdefault('facilities',{})
        for category in CATEGORIES:
            for value in d[category].values():value.update(owner_id=owner,frame_id=fid)
        for value in d['strokes']:value.update(owner_id=owner,frame_id=fid)
    def town(d):
        d['version']='1.2.0'
        for value in d['designs'].values():value['owner_id']=owner
        for value in d['placements'].values():value.update(owner_id=owner,frame_id=fid,environment_id=owner)
    return environment.edited(env),city.edited(town)


def group_existing(environment,city,name,pivot=None,*,_development_regions=None):
    """Freeze the original scatter stream before converting world coordinates.

    This command groups a legacy environment once. Already grouped environments
    require explicit ownership selection instead of accidentally absorbing A/B.
    """
    # A known scene-owned facility can follow the same explicit coordinate
    # conversion as its region and road; its asset binding remains untouched.
    # Unknown attachment schemas and edited instances cannot be reinterpreted.
    from building_creator.application.commands import village_bridges
    village_bridges.selected(environment.data,changing=True)
    _water_point_guard(environment)
    from building_creator.core.facilities import known as known_facility
    from building_creator.application.commands.parcel_movement import protected
    for category in ('water_nodes','water_edges'):
        protected(list(environment.data.get(category,{}).items()))
    from building_creator.core.facility_surface import FIELDS as SURFACE_FIELDS
    from building_creator.core.utility_connections import layout as utility_layout
    from building_creator.application.commands.utility_connections import opaque as opaque_utility
    for sid,span in environment.data.get('utility_spans',{}).items():
        utility_layout(environment.data,span)
        protected([(sid,span)])
        if opaque_utility(span):raise ValueError('전선의 미지 데이터·부착물은 좌표계 변환 전에 명시적으로 처리하세요: '+sid)
    for key,fence in environment.data.get('fences',{}).items():
        protected([(key,fence),*((eid,edge) for eid,edge in fence.get('edges',{}).items()),
                   (fence.get('gate',{}).get('gate_id',key),fence.get('gate',{}))])
        if fence.get('attachments'):
            raise ValueError('담장 부착물의 좌표계 매핑을 먼저 명시적으로 처리하세요: '+key)
    for key,item in environment.data.get('facilities',{}).items():
        if not known_facility(item) or item.get('attachments'):
            raise ValueError('생활시설의 미지원 자원·부착물은 좌표계 전환 전에 명시적으로 처리해야 합니다: '+key)
        protected([(key,item)])
        binding=item.get('surface_binding')
        if binding and set(binding)-SURFACE_FIELDS:
            raise ValueError('보도 연결의 미지 데이터는 좌표계 변환을 추측하지 않습니다: '+key)
    if environment.data.get('villages'):raise ValueError('이미 마을이 있습니다. 기존 마을을 선택하세요.')
    if any(g['kind']=='EXTERNAL' for g in environment.data['grounds'].values()):
        raise ValueError('외부 지면은 장면 소유로 유지해야 합니다. 편집 가능한 복사본을 먼저 가져오세요.')
    if any(item.get('locked') or item.get('detached') for category in ('grounds','sites','roads') for item in environment.data[category].values()):
        raise ValueError('보호된 지면·대지·도로는 좌표계 전환 전에 명시적으로 해제해야 합니다.')
    from building_creator.core.road_frontage import KEY as FRONTAGE_KEY,CURVED_VERSION,resolve as resolve_frontage
    for parcel in environment.data.get('parcels',{}).values():
        front=parcel.get('extensions',{}).get(FRONTAGE_KEY,{})
        if front.get('version')==CURVED_VERSION:resolve_frontage(environment.data['roads'].get(front['road_id']),front)
    from building_creator.core.road_crossings import lifecycle_guard
    lifecycle_guard(environment.data)
    kinds={r['kind'] for r in environment.data['regions'].values()}-{'RESIDENTIAL'}
    if kinds:
        from building_creator.core.environment import REGIONS
        allowed=(set(REGIONS)-{'RESIDENTIAL'}) if _development_regions is None else set(_development_regions)
        if not kinds.issubset(allowed):raise ValueError('거주지 최종 게이트 이전에는 다른 환경 마을 작성도 명시적 개발 프로세스에서만 지원합니다.')
        from building_creator.application.commands.village_landscapes import group
        return group(environment,city,name,pivot,CATEGORIES)
    if environment.data.get('frames') and any(f['origin']!=[0,0,0] or f['yaw']!=0 for f in environment.data['frames'].values()):
        raise ValueError('보존된 지형의 좌표계를 명시적으로 선택해야 합니다. 기존 좌표계는 덮어쓰지 않습니다.')
    source=EnvironmentGenerator().generate(environment)
    if pivot is None:
        grounds=list(environment.data['grounds'].values())
        if not grounds:raise ValueError('묶을 지면이 없습니다.')
        bounds=bounds_of([p for g in grounds for p in (g['bounds'][:2],g['bounds'][2:])])
        pivot=[(bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2,grounds[0]['origin'][2]]
    e,c=upgrade(environment,city)
    vid,fid=new_id('vlg'),new_id('frame')
    frame={'origin':list(pivot),'yaw':0,'owner_id':vid}
    validate(frame)
    d=e.to_dict();town=c.to_dict()
    d['villages'][vid]={'name':str(name).strip() or '마을','frame_id':fid,
        'seed':environment.data['seed'],'expression':environment.data['expression'],
        'resource_version':environment.data.get('resource_version',1),'extensions':{}}
    d['frames']={fid:frame}
    for category in CATEGORIES:
        for item in d[category].values():
            item.update(owner_id=vid,frame_id=fid)
            for field in ('origin','center'):
                if field in item:item[field]=point(frame,item[field],inverse=True)
            for field in ('polygon','points','access'):
                if field in item:item[field]=[point(frame,p,inverse=True) for p in item[field]]
            if category=='roads':
                from building_creator.core.road_curves import reframe_handles
                reframe_handles(item,lambda p:point(frame,p,inverse=True))
            if category=='parcels':
                from building_creator.core.road_frontage import KEY,SUPPORTED,BOUND_VERSION,CURVED_VERSION
                front=item.get('extensions',{}).get(KEY,{})
                if front.get('version') in SUPPORTED:
                    for k in ('front','road_edge'):front['entry'][k]=point(frame,front['entry'][k],inverse=True)
                    front['road_snapshot']['points']=[point(frame,p,inverse=True) for p in front['road_snapshot']['points']]
                    if front['version'] in (BOUND_VERSION,CURVED_VERSION):
                        front['binding']['points']=[point(frame,p,inverse=True) for p in front['binding']['points']]
                        if front['version']==CURVED_VERSION:front['binding']['handles']=[point(frame,p,inverse=True) for p in front['binding']['handles']]
                from building_creator.core.yards import known as known_yard,patches as yard_patches
                yard=item.get('yard')
                if yard and not known_yard(yard):raise ValueError('미지원 마당 좌표를 추측해서 변환하지 않습니다: '+str(item.get('parcel_id','')))
                for patch in yard_patches(yard):
                    protected([(patch['yard_id'],patch)])
                    patch['polygon']=[point(frame,p,inverse=True) for p in patch['polygon']]
                    patch['surface']=[[point(frame,p,inverse=True) for p in tri] for tri in patch['surface']]
                    patch['surface_hash']=digest(patch['surface'])
            if category=='roads':
                from building_creator.core.roads import KEY
                for value in item.get('extensions',{}).get(KEY,{}).get('retired_points',{}).values():value['position']=point(frame,value['position'],inverse=True)
            if category=='facilities':
                item['position']=point(frame,item['position'],inverse=True)
                item['support']=[[point(frame,p,inverse=True) for p in triangle] for triangle in item['support']]
                item['support_hash']=digest(item['support'])
                if item.get('surface_binding'):
                    item['surface_binding']['points']=[point(frame,p,inverse=True) for p in item['surface_binding']['points']]
            if category=='water_nodes':item['position']=point(frame,item['position'],inverse=True)
            if category=='water_edges':item['control_points']=[point(frame,p,inverse=True) for p in item['control_points']]
            if category=='sites':
                from building_creator.core.access import metadata as access_metadata,VERSION as ACCESS_VERSION
                record=access_metadata(item)
                if record:
                    if record.get('version')!=ACCESS_VERSION:raise ValueError('미지원 진입로 기록을 좌표계 변환하지 않습니다: '+str(item.get('site_id','')))
                    for pid,state in record.get('point_state',{}).items():
                        protected([(pid,state)])
                        if state.get('attachments'):raise ValueError('진입로 점 부착물의 좌표계 매핑이 필요합니다: '+pid)
                    for value in record.get('retired_points',{}).values():value['position']=point(frame,value['position'],inverse=True)
                    record['access_hash']=digest(item.get('access',[]))
                from building_creator.application.commands.parcel_movement import KEY_MOVE,VERSION as MOVE_VERSION
                proof=item.get('extensions',{}).get(KEY_MOVE)
                if proof:
                    if proof.get('version')!=MOVE_VERSION:raise ValueError('미지원 진입 경로 기록을 좌표계 변환하지 않습니다: '+str(item.get('site_id','')))
                    proof['access_hash']=digest(item.get('access',[]))
            if 'height' in item:item['height']-=pivot[2]
            if 'bounds' in item:
                a,b=point(frame,item['bounds'][:2],inverse=True),point(frame,item['bounds'][2:],inverse=True)
                item['bounds']=[*a,*b]
    village_bridges.group(d,frame,vid)
    for j in d.get('road_junctions',{}).values():
        j.update(owner_id=vid,frame_id=fid);j['center']=point(frame,j['center'],inverse=True)
        for child in j.get('crossings',{}).values():
            binding=child['junction_binding'];binding['center']=point(frame,binding['center'],inverse=True)
            for member in binding['members']:member['points']=[point(frame,p,inverse=True) for p in member['points']]
    from building_creator.core.curve_frontage import segment_profile
    for parcel in d.get('parcels',{}).values():
        front=parcel.get('extensions',{}).get(FRONTAGE_KEY,{})
        if front.get('version')==CURVED_VERSION:
            road=d['roads'][front['road_id']];i=road['segment_ids'].index(front['binding']['segment_id'])
            _,miters,_=segment_profile(road,i);front['binding']['boundary_miters']=[list(miters[0]),list(miters[-1])]
    for gid,g in d['grounds'].items():
        old=environment.data['grounds'][gid]
        if g['kind']=='MESH':
            g['mesh']['vertices']=[point(frame,p,inverse=True) for p in g['mesh']['vertices']]
            g['mesh_hash']=digest(g['mesh'])
        grid=old.get('grid_origin',(0,0))
        g['grid_origin']=[grid[0]-pivot[0],grid[1]-pivot[1]]
        settings=d['vegetation'].get(gid)
        if settings is None:continue
        settings['layout_version']=3
        settings['frozen_points']={}
        settings['exclusions']=[[point(frame,p,inverse=True) for p in polygon] for polygon in settings.get('exclusions',[])]
        from building_creator.core.vegetation import reframe
        reframe(settings,lambda p:point(frame,p,inverse=True))
        for component in source.components:
            if not component.component['semantic'].startswith('scatter:'+gid+':'):continue
            for kind,rows in component.payload['geometry']['groups'].items():
                target=settings['frozen_points'].setdefault(kind,[])
                for row in rows:
                    variant=row[5] if len(row)>5 else seed_for(42,row[0],row[1])%3
                    key=row[6] if len(row)>6 else digest([settings.get('seed',0),kind,row[:2]])
                    target.append([*point(frame,row[:3],inverse=True),row[3],row[4],variant,key,*deepcopy(row[7:])])
        settings['layout_hash']=digest(settings['frozen_points'])
    for stroke in d['strokes']:
        stroke.update(owner_id=vid,frame_id=fid)
        stroke['center']=point(frame,stroke['center'],inverse=True)
    for fence in d.get('fences',{}).values():
        fence.update(owner_id=vid,frame_id=fid)
        fence['boundary_snapshot']['polygon']=[point(frame,p,inverse=True) for p in fence['boundary_snapshot']['polygon']]
        for member in fence.get('shared',{}).get('members',[]):
            member['boundary_snapshot']['polygon']=[point(frame,p,inverse=True) for p in member['boundary_snapshot']['polygon']]
        fence['samples']={key:[z-frame['origin'][2] for z in values] for key,values in fence['samples'].items()}
        if fence.get('gate'):fence['gate']['level']-=frame['origin'][2]
    from building_creator.core.fences import support_token
    from building_creator.core.yards import patches as yard_patches,token as yard_token
    for fence in d.get('fences',{}).values():fence['support_token']=support_token(d,fence)
    for pid,parcel in d.get('parcels',{}).items():
        for patch in yard_patches(parcel.get('yard')):patch['support_token']=yard_token(d,pid)
    from building_creator.core.utility_connections import endpoint as utility_endpoint
    for span in d.get('utility_spans',{}).values():
        source,target=(span['source_facility_id'],span['target_facility_id'])
        span['frame_id']=d['facilities'][source]['frame_id']
        for saved,facility_id in zip(span['endpoint_binding'],(source,target)):
            current=utility_endpoint(d,facility_id)
            for key,value in current.items():
                if key=='ports':
                    ports={p['channel']:p for p in value}
                    for prior in saved[key]:prior.update(deepcopy(ports[prior['channel']]))
                elif isinstance(value,dict) and isinstance(saved.get(key),dict):saved[key].update(deepcopy(value))
                else:saved[key]=deepcopy(value)
        utility_layout(d,span)
    for p in town['placements'].values():
        p.update(owner_id=vid,frame_id=fid)
        p['position']=point(frame,p['position'],inverse=True)
    used={p['design_id'] for p in town['placements'].values()}
    for bid,design in town['designs'].items():
        if bid in used:design['owner_id']=vid
    d['revision']+=1;town['revision']+=1
    return EnvironmentDocument(d),CityDocument(town),vid


def _check_connections(environment,vid,allowed_links=(),*,allow_internal_spans=False):
    spans=[];internal=[]
    for sid,span in environment.data.get('utility_spans',{}).items():
        owners=[environment.data['facilities'][span[key]].get('owner_id') for key in ('source_facility_id','target_facility_id')]
        if vid not in owners:continue
        if not allow_internal_spans or owners!=[vid,vid]:spans.append(sid);continue
        from building_creator.core.utility_connections import layout
        from building_creator.application.commands.utility_connections import opaque
        from building_creator.application.commands.parcel_movement import protected
        layout(environment.data,span)
        protected([(sid,span),*((fid,environment.data['facilities'][fid]) for fid in (span['source_facility_id'],span['target_facility_id']))])
        if opaque(span) or any(environment.data['facilities'][fid].get('attachments') for fid in (span['source_facility_id'],span['target_facility_id'])):
            raise ValueError('전선·전신주의 미지 데이터 또는 부착물을 먼저 보존하세요: '+sid)
        internal.append(sid)
    links=[cid for cid,item in environment.data.get('connections',{}).items() if vid in item.get('village_ids',[])]
    if spans or links:raise ValueError('장면 소유 연결 영향을 먼저 명시적으로 처리하세요. 마을과 함께 조용히 이동/삭제하지 않습니다: '+', '.join(sorted(links+spans)))
    if any(g.get('kind')=='LINK' and ((g.get('owner_id')==vid and gid not in allowed_links) or (g.get('owner_id')!=vid and environment.data['grounds'][g['target_ground_id']].get('owner_id')==vid)) for gid,g in environment.data['grounds'].items()):
        raise ValueError('기존 지면에 연결된 마을은 지면 연결을 먼저 변경해야 합니다. 보호 높이는 자동으로 바꾸지 않습니다.')
    return internal


def transform(environment,vid,origin,yaw):
    return _transform(environment,vid,origin,yaw)


def _transform(environment,vid,origin,yaw,allowed_links=()):
    from building_creator.application.commands import village_bridges
    village_bridges.selected(environment.data,vid,changing=True)
    from building_creator.application.commands.village_coasts import selected as selected_coasts
    selected_coasts(environment.data,vid,changing=True)
    _water_point_guard(environment,vid)
    internal=_check_connections(environment,vid,allowed_links,allow_internal_spans=not bool(allowed_links))
    from building_creator.core.road_crossings import lifecycle_guard
    lifecycle_guard(environment.data,vid)
    village=environment.data['villages'][vid]
    if village.get('locked'):raise ValueError('잠긴 마을입니다: '+vid)
    for category in (*CATEGORIES,'fences'):
        for key,item in environment.data.get(category,{}).items():
            if item.get('owner_id')==vid and (item.get('locked') or item.get('detached')):
                raise ValueError('보호된 마을 항목입니다: '+key)
    def change(d):
        frame=d['frames'][village['frame_id']]
        frame.update(origin=list(origin),yaw=yaw)
        validate(frame)
        village_bridges.refresh(d,vid)
        # These are still scene-owned links; only their explicitly bound
        # endpoint frame snapshots move with the same village. Do not infer
        # new poles, ports, ownership or wire IDs.
        from building_creator.core.utility_connections import endpoint
        for sid in internal:
            span=d['utility_spans'][sid]
            for saved,fid in zip(span['endpoint_binding'],(span['source_facility_id'],span['target_facility_id'])):
                current=endpoint(d,fid)
                for key,value in current.items():
                    if key=='ports':
                        ports={p['channel']:p for p in value}
                        for old in saved[key]:old.update(deepcopy(ports[old['channel']]))
                    elif isinstance(value,dict) and isinstance(saved.get(key),dict):saved[key].update(deepcopy(value))
                    else:saved[key]=deepcopy(value)
    desired=environment.edited(change)
    validate_placement(desired)
    return desired


def validate_placement(environment):
    from building_creator.core.city import overlaps
    from building_creator.application.commands.environment import validate_change
    validate_change(None,environment)
    grounds=[]
    for gid,g in environment.data['grounds'].items():
        if g['kind']=='LINK':continue
        frame=resolve(environment.data['frames'],g['frame_id'])
        x0,y0,x1,y1=g['bounds']
        grounds.append((gid,g,[point(frame,p) for p in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]))
    for i,(gid,g,poly) in enumerate(grounds):
        for oid,other,other_poly in grounds[i+1:]:
            if g['owner_id']!=other['owner_id'] and overlaps(poly,other_poly):
                raise ValueError('다른 지면과 겹칩니다. 자체 지형은 겹치지 않게 배치하거나 기존 지면 연결 모드를 명시적으로 선택하세요: '+gid+' / '+oid)


def capture(environment,city,vid,blueprints,name=None,*,include_connections=False,cross_snapshot=None,cross_road_snapshot=None):
    if environment.read_only or city.read_only:
        raise ValueError('읽기 전용 문서에서 마을 프리셋을 새로 만들 수 없습니다.')
    from building_creator.application.commands import village_bridges
    village_bridges.selected(environment.data,vid)
    from building_creator.application.commands.village_coasts import selected as selected_coasts
    selected_coasts(environment.data,vid)
    from building_creator.application.commands import village_attachments as attachments
    spans=attachments.capture_connections(environment,vid,include_connections,include_cross=bool(cross_snapshot))
    if cross_snapshot is not None:
        from building_creator.application.commands.village_cross_utility_bundle import validate
        if not include_connections:raise ValueError('마을 간 전선 보관은 전선 포함을 명시적으로 선택하세요.')
        validate(cross_snapshot,environment.building_id,vid)
    if cross_road_snapshot is not None:
        from building_creator.application.commands.village_cross_road_bundle import validate
        validate(cross_road_snapshot,environment.building_id,vid)
    # Ground/multi-village links still require an explicit resource mapping.
    for g in environment.data['grounds'].values():
        if g.get('kind')=='LINK' and (g.get('owner_id')==vid or environment.data['grounds'][g['target_ground_id']].get('owner_id')==vid):raise ValueError('연결 지면의 자원 매핑이 필요합니다. 원본 .blend를 유지합니다.')
    related=[cid for cid,v in environment.data.get('connections',{}).items() if vid in v.get('village_ids',[])]
    if related:raise ValueError('다른 마을과의 연결은 단독 묶음에서 추측으로 제거하지 않습니다: '+', '.join(sorted(related)))
    if environment.data['version'] not in (VILLAGE_VERSION,'1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.39.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):raise ValueError('먼저 기존 환경을 마을로 묶으세요.')
    village=environment.data['villages'][vid];fid=village['frame_id']
    archived=attachments.archived_fences(environment.data,vid)
    from building_creator.application.commands import ground_resources
    copied_grounds=[g for g in environment.data['grounds'].values() if g.get('owner_id')==vid and g['kind']=='MESH']
    for g in copied_grounds:
        if ground_resources.KEY not in g.get('extensions',{}):raise ValueError('독립 지면 재질·이미지의 저장 원본을 먼저 명시적으로 갱신하세요. 원본 .blend는 유지합니다.')
        ground_resources.validate(g['extensions'][ground_resources.KEY],g['material_refs'])
    preserved=village.get('extensions',{}).get(SOURCE_RECORD,{})
    d=environment.to_dict()
    for category in CATEGORIES:d[category]={k:v for k,v in d[category].items() if v['owner_id']==vid}
    if 'coasts' in d:d['coasts']=deepcopy(selected_coasts(environment.data,vid))
    if 'bridges' in d:d['bridges']={k:deepcopy(v) for k,v in village_bridges.selected(environment.data,vid).items()}
    d['fences']=attachments.capture_fences(environment,vid,set(d['parcels']))
    if d.get('region_junctions'):
        selected=set(d['regions'])
        for j in d['region_junctions'].values():
            owners={rid in selected for rid,_ in j['members']}
            if len(owners)>1:raise ValueError('다른 마을과 공유된 구역 경계는 단독 묶음으로 저장하지 않습니다. .blend 저장을 사용하세요.')
        d['region_junctions']={k:v for k,v in d['region_junctions'].items() if all(r in selected for r,_ in v['members'])}
    d['road_junctions']={k:j for k,j in d.get('road_junctions',{}).items() if j['owner_id']==vid}
    d['strokes']=[s for s in d['strokes'] if s['owner_id']==vid]
    if any(g['kind']=='EXTERNAL' for g in d['grounds'].values()):
        raise ValueError('외부 지면 참조를 독립 마을 자원으로 저장할 수 없습니다.')
    portable_village=deepcopy(village)
    portable_record=portable_village.get('extensions',{}).get(SOURCE_RECORD)
    if isinstance(portable_record,dict):portable_record.pop('texture_guard_binding',None)
    d['frames']={fid:d['frames'][fid]};d['villages']={vid:portable_village};d['connections']={};d.pop('utility_spans',None)
    if spans:d['utility_spans']=spans
    town=city.to_dict();town['placements']={k:v for k,v in town['placements'].items() if v['owner_id']==vid}
    used={p['design_id'] for p in town['placements'].values()}|{bid for bid,design in town['designs'].items() if design.get('owner_id')==vid}
    town['designs']={k:v for k,v in town['designs'].items() if k in used}
    for design in town['designs'].values():design['owner_id']=vid
    if any(blueprints.get(bid) is None or blueprints[bid].read_only for bid in used):
        raise ValueError('마을의 건물 설계가 누락되었거나 새 버전입니다. 원본을 유지합니다.')
    extras=preserved.get('blueprints_extras',{})
    if not isinstance(extras,dict):raise ValueError('마을의 미지 설계 보존 기록 형식을 변경하지 않습니다.')
    if any(extras[bid]!=blueprints[bid].to_dict() for bid in set(extras)&used):raise ValueError('미지 설계 보존 기록과 현재 설계 ID가 충돌합니다. 원본을 덮어쓰지 않습니다.')
    designs={**deepcopy(extras),**{bid:blueprints[bid].to_dict() for bid in used}}
    # Scene-level unknown data cannot be merged semantically. Retain it within
    # the owning village, and restore it when exporting that village again.
    d.update(deepcopy(preserved.get('environment_extras',{})))
    town.update(deepcopy(preserved.get('city_extras',{})))
    if 'environment_extensions' in preserved:d['extensions']=deepcopy(preserved['environment_extensions'])
    if 'city_extensions' in preserved:town['extensions']=deepcopy(preserved['city_extensions'])
    payload={**deepcopy(preserved.get('payload_extras',{})),'environment':d,'city':town,'blueprints':designs}
    if cross_snapshot is not None:
        from building_creator.application.commands.village_cross_utility_bundle import KEY
        if KEY in payload and payload[KEY]!=cross_snapshot:raise ValueError('기존 마을 간 전선 보관 기록을 덮어쓰지 않습니다.')
        payload[KEY]=deepcopy(cross_snapshot)
    if cross_road_snapshot is not None:
        from building_creator.application.commands.village_cross_road_bundle import KEY
        if KEY in payload and payload[KEY]!=cross_road_snapshot:raise ValueError('기존 마을 간 도로 보관 기록을 덮어쓰지 않습니다.')
        payload[KEY]=deepcopy(cross_road_snapshot)
    from building_creator.application.commands.village_cross_utility_bundle import KEY as CROSS_KEY,VERSION as CROSS_VERSION
    from building_creator.application.commands.village_cross_road_bundle import KEY as ROAD_KEY,VERSION as ROAD_VERSION
    return {**deepcopy(preserved.get('preset_extras',{})),
        'format':FORMAT,'version':ROAD_VERSION if ROAD_KEY in payload else CROSS_VERSION if CROSS_KEY in payload else '1.5.0' if copied_grounds else attachments.VERSION if d.get('fences') or spans or archived else '1.0.0','name':name or village['name'],'payload':payload,'sha256':digest(payload),
        'extensions':deepcopy(preserved.get('preset_extensions',{}))}


def merge(environment,city,preset,origin,yaw=0,*,validate=True):
    """Merge into the full scene pair. Internal sharing survives; imports fork IDs."""
    from building_creator.application.commands import village_resources
    _independent_format(preset)
    payload=deepcopy(preset['payload'])
    if digest(payload)!=preset['sha256']:raise ValueError('Village checksum mismatch')
    if preset['version']==village_resources.VERSION or (preset['version'] in ('1.3.0','1.4.0','1.5.0','1.6.0') and 'resources' in payload):village_resources.validate(payload.get('resources'))
    if preset['version']=='1.4.0' or (preset['version'] in ('1.5.0','1.6.0') and 'texture_resources' in payload):
        from building_creator.application.commands.village_textures import validate as validate_textures
        sources=payload['blueprints'];active=payload['city']['designs']
        validate_textures(payload.get('texture_resources'),{bid:sources[bid] for bid in active},allow_unused=bool(set(sources)-set(active)))
    elif 'texture_resources' in payload:raise ValueError('표면 텍스처 원본에는 명시적인1.4 묶음 형식이 필요합니다.')
    if any(payload['blueprints'][bid].get('generator',{}).get('generator_api_version')==5 for bid in payload['city']['designs']):
        if preset['version']!='1.6.0' or 'texture_resources' not in payload:raise ValueError('사용자 Asset 이미지에는 명시적인1.6 묶음과 실제 원본이 필요합니다.')
    incoming=EnvironmentDocument(payload['environment']);town=CityDocument(payload['city'])
    from building_creator.application.commands import ground_resources
    for ground in incoming.data['grounds'].values():
        if ground['kind']=='MESH':
            if preset['version'] not in ('1.5.0','1.6.0') or ground_resources.KEY not in ground.get('extensions',{}):raise ValueError('독립 사용자 지면에는 명시적인1.5 마을 묶음과 실제 재질 원본이 필요합니다.')
            ground_resources.validate(ground['extensions'][ground_resources.KEY],ground['material_refs'])
    return _merge_documents(environment,city,preset,payload,incoming,town,None,origin,yaw,validate)


def _independent_format(preset):
    from building_creator.application.commands import village_attachments as attachments, village_resources
    if preset.get('version') in ('1.7.0','1.8.0'):raise ValueError('마을 간 전선·도로가 포함된 원래 장면 복구 묶음입니다. 독립 가져오기로 다른 마을에 자동 연결하지 않습니다.')
    if preset.get('format')!=FORMAT or preset.get('version') not in ('1.0.0',attachments.VERSION,village_resources.VERSION,'1.3.0','1.4.0','1.5.0','1.6.0'):raise ValueError('Unsupported village preset')


def _merge_documents(environment,city,preset,payload,incoming,town,source_designs,origin,yaw,validate):
    """Remap the private source snapshot and validate the resulting destination."""
    from building_creator.application.commands import ground_resources
    from building_creator.application.commands.designs import _rebase
    from building_creator.core.blueprint.model import BuildingBlueprint
    from building_creator.application.commands import village_attachments as attachments, village_bridges, village_resources
    if preset['version']=='1.0.0':
        if incoming.data.get('utility_spans'):raise ValueError('장면 소유 전선 연결에는 명시적 1.1 묶음 매핑이 필요합니다: '+', '.join(sorted(incoming.data['utility_spans'])))
        if incoming.data.get('fences'):raise ValueError('담장 자원 묶음은 명시적 1.1 형식으로 저장하세요. 원본은 보존합니다.')
    if incoming.read_only or town.read_only or len(incoming.data.get('villages',{}))!=1:raise ValueError('Invalid village bundle')
    e,c=upgrade(environment,city)
    vid=new_id('vlg');fid=new_id('frame');old_vid=next(iter(incoming.data['villages']))
    old_fid=incoming.data['villages'][old_vid]['frame_id']
    mapping={incoming.building_id:e.building_id,town.building_id:c.building_id,old_vid:vid,old_fid:fid}
    for category in CATEGORIES:
        if category=='vegetation':continue  # Keyed by ground ID, not a second identity.
        for key in incoming.data[category]:mapping[key]=new_id(key.split('_',1)[0])
    for stroke in incoming.data['strokes']:mapping[stroke['stroke_id']]=new_id('stroke')
    for edge in incoming.data.get('water_edges',{}).values():
        for key in edge['point_ids']:mapping[key]=new_id('wpt')
    village_bridges.selected(incoming.data,old_vid)
    village_bridges.allocate(incoming.data,mapping)
    from building_creator.application.commands import village_coasts
    village_coasts.selected(incoming.data,old_vid)
    village_coasts.allocate(incoming.data,mapping)
    for ground in incoming.data['grounds'].values():
        if ground['kind']=='MESH':
            for key in ground['material_refs']:
                if key and key not in mapping:mapping[key]=new_id('groundmat')
    for region in [*incoming.data['regions'].values(),*incoming.data.get('parcels',{}).values()]:
        for pid in region.get('point_ids',[]):mapping[pid]=new_id(pid.split('_',1)[0])
        from building_creator.core.yards import patches as yard_patches
        for yard in yard_patches(region.get('yard')):
            for key in [yard['yard_id'],*yard['point_ids']]:mapping[key]=new_id(key.split('_',1)[0])
    from building_creator.core.access import metadata as access_metadata,KEY as ACCESS_EDIT
    for site in incoming.data['sites'].values():
        edit=access_metadata(site)
        if not edit:continue
        if any(v.get('attachments') for v in edit.get('point_state',{}).values()):raise ValueError('진입로 제어점 부착물 자원의 명시적 패키징이 필요합니다.')
        for key in [*edit['point_ids'],*edit.get('retired_points',{})]:mapping[key]=new_id('apt')
    from building_creator.core.roads import KEY as ROAD_EDIT
    for road in incoming.data['roads'].values():
        edit=road.get('extensions',{}).get(ROAD_EDIT,{})
        for key in [*road.get('point_ids',[]),*road.get('segment_ids',[]),*edit.get('retired_points',{}),*edit.get('retired_segments',{})]:mapping[key]=new_id(key.split('_',1)[0])
    for jid in incoming.data.get('road_junctions',{}):mapping[jid]=new_id('rjct')
    for j in incoming.data.get('road_junctions',{}).values():
        for xid in j.get('crossings',{}):mapping[xid]=new_id('xwalk')
    for jid in incoming.data.get('region_junctions',{}):mapping[jid]=new_id('rjn')
    for pid in town.data['placements']:mapping[pid]=new_id('plc')
    attachments.allocate(incoming.data,mapping)
    archived=attachments.archived_fences(incoming.data,old_vid)
    if set(archived)&set(incoming.data.get('fences',{})):raise ValueError('보존 담장 ID가 기존 담장과 충돌합니다.')
    attachments.allocate({'fences':archived},mapping)
    designs={}
    for bid in town.data['designs']:
        fresh=new_id('bldg');mapping[bid]=fresh
        bp=source_designs[bid] if source_designs is not None else BuildingBlueprint(payload['blueprints'][bid])
        if bp.read_only:raise ValueError('Village contains a newer building design')
        designs[fresh]=BuildingBlueprint(_rebase(bp.to_dict(),fresh))
    def remap(value,field=None):
        if field=='coasts':return village_coasts.remap(value,mapping)
        if field=='bridges':return village_bridges.remap(value,mapping)
        if field=='fences':return attachments.remap_fences(value,mapping)
        if field=='utility_spans':return attachments.remap_connections(value,mapping)
        if field=='facilities':
            from building_creator.core.facilities import known
            result={}
            for key,item in value.items():
                v=deepcopy(item)
                if not known(v) or v.get('attachments'):raise ValueError('생활시설 부착물·미지원 자원의 명시적 패키징이 필요합니다: '+key)
                for k in ('facility_id','owner_id','frame_id','ground_id','region_id'):v[k]=mapping.get(v[k],v[k])
                if 'surface_binding' in v:
                    binding=v['surface_binding']
                    for k in ('road_id','segment_id'):binding[k]=mapping.get(binding[k],binding[k])
                    binding['point_ids']=[mapping.get(k,k) for k in binding['point_ids']]
                if 'road_sign' in v:
                    from building_creator.core.road_signs import known as known_sign
                    if not known_sign(v['road_sign']):raise ValueError('미지원 도로 표지 참조를 추측해서 가져오지 않습니다: '+key)
                    for k in ('junction_id','crossing_id','exit_road_id'):v['road_sign'][k]=mapping.get(v['road_sign'][k],v['road_sign'][k])
                # Asset/anchor/port IDs and opaque extensions are provider data,
                # never remapped as if they were environment instance identity.
                result[mapping.get(key,key)]=v
            return result
        if field=='road_junctions':
            result={}
            for key,junction in value.items():
                j=deepcopy(junction)
                for k in ('owner_id','frame_id','ground_id','region_id'):j[k]=mapping.get(j[k],j[k])
                for m in j['members']:
                    for k in ('road_id','segment_id','point_id'):
                        if k in m:m[k]=mapping.get(m[k],m[k])
                if j.get('crossings'):
                    from building_creator.core.road_crossings import known
                    children={}
                    for xid,child in j['crossings'].items():
                        if not known(child) or child.get('attachments'):raise ValueError('횡단보도의 미지원 자원·부착물을 먼저 명시적으로 묶으세요: '+xid)
                        for k in ('crossing_id','junction_id','road_id','segment_id'):child[k]=mapping.get(child[k],child[k])
                        for member in child['junction_binding']['members']:
                            for k in ('road_id','segment_id'):member[k]=mapping.get(member[k],member[k])
                            member['point_ids']=[mapping.get(pid,pid) for pid in member['point_ids']]
                        children[mapping.get(xid,xid)]=child
                    j['crossings']=children
                result[mapping.get(key,key)]=j
            return result
        if field=='extensions':
            result=deepcopy(value)
            from building_creator.core.access_surface import KEY as ACCESS_SURFACE,VERSIONS as ACCESS_SURFACE_SCHEMAS
            paving=result.get(ACCESS_SURFACE)
            if paving is not None:
                if not isinstance(paving,dict) or paving.get('version') not in ACCESS_SURFACE_SCHEMAS:raise ValueError('미지원 차량 진입 포장 참조를 추측해 가져오지 않습니다.')
                for key in ('road_id','segment_id','gate_id','end_point_id','ramp_point_id'):paving[key]=mapping[paving[key]]
            from building_creator.core.industrial_clearance import KEY as INDUSTRIAL,VERSION as INDUSTRIAL_SCHEMA
            use=result.get(INDUSTRIAL)
            if use is not None:
                if not isinstance(use,dict) or use.get('version')!=INDUSTRIAL_SCHEMA:raise ValueError('미지원 운용 공간 참조를 추측해서 가져오지 않습니다.')
                for key in ('site_id','gate_id'):use[key]=mapping[use[key]]
            from building_creator.core.facility_archive import KEY as FACILITY_ARCHIVE,MAPPING_KEY as FACILITY_MAPPING,known as known_archive,mapping_known,references
            archive=result.get(FACILITY_ARCHIVE)
            if archive is not None:
                if not known_archive(archive):raise ValueError('미지원 보존 시설 기록을 변경하지 않습니다.')
                previous=result.get(FACILITY_MAPPING,{'version':'1.0.0','facilities':{}})
                if not mapping_known(previous):raise ValueError('미지원 보존 시설 참조 매핑을 변경하지 않습니다.')
                projections={}
                for archived_id,item in archive['facilities'].items():
                    prior=previous['facilities'].get(archived_id,{})
                    refs=references(item);projected={}
                    for old in refs:
                        current=prior.get(old,old)
                        if old==archived_id:projected[old]=new_id('fac')
                        elif current in mapping:projected[old]=mapping[current]
                        elif old in prior:projected[old]=current
                    projections[archived_id]=projected
                result[FACILITY_MAPPING]={'version':'1.0.0','facilities':projections}
            from building_creator.core.fence_topology import KEY as FENCE_TOPOLOGY
            topology=result.get(FENCE_TOPOLOGY)
            if isinstance(topology,dict) and 'namespaces' in topology:
                topology['namespaces']={mapping[k]:{**deepcopy(v),**{field:mapping.get(v[field],v[field]) for field in ('region_id','ground_id','owner_id','frame_id')}} for k,v in topology['namespaces'].items()}
            if ground_resources.KEY in result:
                resources=result[ground_resources.KEY]
                result[ground_resources.KEY]=ground_resources.remap(resources,{key:mapping[key] for key in resources['bindings']})
            from building_creator.core.road_frontage import KEY,SUPPORTED,BOUND_VERSION,CURVED_VERSION
            front=result.get(KEY,{})
            if isinstance(front,dict) and front.get('version') in SUPPORTED:
                front['road_id']=mapping.get(front['road_id'],front['road_id'])
                target=front.get('entry_target',{})
                if target.get('version')=='1.0.0':
                    for k in ('site_id','gate_id'):
                        if k in target:target[k]=mapping.get(target[k],target[k])
                if front['version'] in (BOUND_VERSION,CURVED_VERSION):
                    b=front['binding'];b['segment_id']=mapping.get(b['segment_id'],b['segment_id']);b['point_ids']=[mapping.get(k,k) for k in b['point_ids']]
            from building_creator.core.water_frontage import KEY as WATER_FRONTAGE,VERSION as WATER_FRONTAGE_VERSION
            water=result.get(WATER_FRONTAGE)
            if water is not None:
                if not isinstance(water,dict) or water.get('version')!=WATER_FRONTAGE_VERSION:raise ValueError('미지원 수로 전면 기록을 추측해 매핑하지 않습니다.')
                water['water_edge_id']=mapping[water['water_edge_id']]
                water['binding']['point_ids']=[mapping[k] for k in water['binding']['point_ids']]
            edit=result.get(ROAD_EDIT,{})
            from building_creator.core.road_curves import KEY as CURVES,remap as remap_curves
            if CURVES in result:result[CURVES]=remap_curves(result[CURVES],mapping)
            for category in ('retired_points','retired_segments'):
                if category in edit:edit[category]={mapping.get(k,k):deepcopy(v) for k,v in edit[category].items()}
            for r in edit.get('retired_segments',{}).values():r['point_ids']=[mapping.get(k,k) for k in r['point_ids']]
            path=result.get(ACCESS_EDIT,{})
            if isinstance(path,dict) and path.get('version')=='1.0.0':
                path['point_ids']=[mapping.get(k,k) for k in path['point_ids']]
                for key in ('point_state','retired_points'):
                    if key in path:path[key]={mapping.get(k,k):deepcopy(v) for k,v in path[key].items()}
            return result
        if isinstance(value,dict):return {mapping.get(k,k):remap(v,k) for k,v in value.items()}
        if isinstance(value,list):return [remap(v) for v in value]
        return mapping.get(value,value) if isinstance(value,str) else value
    from building_creator.application.commands.village_blockout import KEY as BLOCKOUT,known as known_blockout
    d=e.to_dict();a=remap(incoming.to_dict());b=remap(town.to_dict())
    e_known={'format','version','environment_id','revision','seed','expression','resource_version','frames','villages','connections','strokes','extensions','region_junctions','road_junctions','fences','utility_spans','bridges','coasts',*CATEGORIES}
    c_known={'format','version','city_id','revision','designs','placements','extensions'}
    a['villages'][vid].setdefault('extensions',{})[SOURCE_RECORD]={
        **deepcopy(a['villages'][vid].get('extensions',{}).get(SOURCE_RECORD,{})),
        'environment_extensions':deepcopy(incoming.data.get('extensions',{})),
        'city_extensions':deepcopy(town.data.get('extensions',{})),
        'environment_extras':{k:deepcopy(v) for k,v in incoming.data.items() if k not in e_known},
        'city_extras':{k:deepcopy(v) for k,v in town.data.items() if k not in c_known},
        'preset_extensions':deepcopy(preset.get('extensions',{})),
        'payload_extras':{k:deepcopy(v) for k,v in payload.items() if k not in ('environment','city','blueprints') and not (preset['version'] in (village_resources.VERSION,'1.3.0','1.4.0','1.5.0','1.6.0') and k=='resources') and not (preset['version'] in ('1.4.0','1.5.0','1.6.0') and k=='texture_resources')},
        'blueprints_extras':{k:deepcopy(v) for k,v in payload['blueprints'].items() if k not in town.data['designs']},
        'preset_extras':{k:deepcopy(v) for k,v in preset.items() if k not in ('format','version','name','payload','sha256','extensions') and not (k==BLOCKOUT and known_blockout(v))}}
    if set(payload['blueprints'])-set(town.data['designs']) and payload.get('texture_resources') is not None:
        record=a['villages'][vid]['extensions'][SOURCE_RECORD];guard={'version':'1.0.0','resource':deepcopy(payload['texture_resources'])}
        if 'texture_guard' in record and record['texture_guard']!=guard:raise ValueError('기존 미지 설계 이미지 보존 기록이 충돌합니다.')
        record['texture_guard']=guard
    for category in CATEGORIES:d[category].update(a[category])
    for category in ('fences','utility_spans'):
        if a.get(category):d.setdefault(category,{}).update(a[category])
    if a.get('bridges'):d.setdefault('bridges',{}).update(a['bridges'])
    if a.get('coasts'):d.setdefault('coasts',{}).update(a['coasts'])
    if a.get('road_junctions'):d.setdefault('road_junctions',{}).update(a['road_junctions'])
    if a.get('region_junctions'):d.setdefault('region_junctions',{}).update(a['region_junctions'])
    if incoming.data['version'] in ('1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.39.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and tuple(map(int,incoming.data['version'].split('.')))>tuple(map(int,d['version'].split('.'))):d['version']=incoming.data['version']
    d['strokes'].extend(a['strokes']);d['villages'].update(a['villages']);d['frames'].update(a['frames'])
    village_coasts.mixed_version(d)
    d['frames'][fid].update(origin=list(origin),yaw=yaw)
    village_bridges.refresh(d,vid,rebased=True)
    from building_creator.core.fence_topology import KEY as FENCE_TOPOLOGY
    if FENCE_TOPOLOGY in a.get('extensions',{}):
        incoming_topology=a['extensions'][FENCE_TOPOLOGY];current=d.setdefault('extensions',{}).setdefault(FENCE_TOPOLOGY,{'version':'1.0.0','namespaces':{},'history':[]})
        from building_creator.application.commands.parcels import _metadata
        extra=_metadata({k:v for k,v in current.items() if k not in ('version','namespaces','history')},{k:v for k,v in incoming_topology.items() if k not in ('version','namespaces','history')},FENCE_TOPOLOGY)
        current['version']=max((current['version'],incoming_topology['version']),key=lambda v:tuple(map(int,v.split('.'))))
        current.update(extra);current['namespaces'].update(incoming_topology['namespaces']);current['history'].extend(deepcopy(incoming_topology['history']))
    from building_creator.core.yards import patches as yard_patches,token as yard_token
    from building_creator.core.industrial_service import refresh_sources
    attachments.finalize(incoming.data,d,mapping)
    # Finalize remaps stable fence-part sample keys. The service source stamp
    # must describe those final known identities, not their intermediate copy.
    refresh_sources(d,a.get('parcels',{}))
    from building_creator.core.fences import support_token
    for key in a.get('fences',{}):d['fences'][key]['support_token']=support_token(d,d['fences'][key])
    for key,item in a.get('parcels',{}).items():
        for yard in yard_patches(d['parcels'][key].get('yard')):yard['support_token']=yard_token(d,key)
    attachments.remap_archived(incoming.data,d,old_vid,vid,mapping,archived)
    town_data=c.to_dict();town_data['designs'].update(b['designs']);town_data['placements'].update(b['placements'])
    d['revision']+=1;town_data['revision']+=1
    result=EnvironmentDocument(d);new_city=CityDocument(town_data)
    if validate:validate_placement(result)
    return result,new_city,designs,vid


def attachment_targets(environment,vid):
    """Exact IDs used by the delete dialog and by the owner-scoped transaction."""
    d=environment.data
    facilities=sorted(k for k,v in d.get('facilities',{}).items() if v.get('owner_id')==vid)
    fences=[];gates=[];shared=[]
    for fid,fence in sorted(d.get('fences',{}).items()):
        members=fence.get('shared',{}).get('members',[])
        if members and (fence.get('owner_id')==vid or any(
                d.get('parcels',{}).get(m['parcel_id'],{}).get('owner_id')==vid for m in members)):
            shared.append(fid)
        if fence.get('owner_id')!=vid:continue
        fences.append(fid)
        if fence.get('gate'):gates.append(fence['gate']['gate_id'])
    wired={span[k] for span in d.get('utility_spans',{}).values() for k in ('source_facility_id','target_facility_id')}
    return dict(facilities=facilities,fences=fences,gates=gates,shared=shared,wired=sorted(wired.intersection(facilities)))


def _remove_owned_attachments(environment,city,vid):
    from building_creator.application.commands.facilities import propose as facility
    from building_creator.application.commands.fences import propose as fence
    targets=attachment_targets(environment,vid)
    if targets['shared']:
        raise ValueError('공유 담장은 모든 대상 필지와 함께 먼저 확인·제거하세요: '+', '.join(targets['shared']))
    # The wire retirement path checks and removes its own endpoint poles. This option
    # does not consent to removing a scene connection or a foreign endpoint.
    wired=set(targets['wired'])
    trial=environment
    for fid in targets['facilities']:
        if fid in wired:continue
        item=trial.data['facilities'][fid]
        q=facility(trial,city,item['region_id'],'REMOVE',facility_id=fid)
        if q['blocked']:raise ValueError(fid+' / '+' / '.join(q['report']['reasons']))
        trial=q['environment']
    for fid in targets['fences']:
        item=trial.data['fences'][fid]
        q=fence(trial,city,item['parcel_id'],'REMOVE')
        if q['blocked']:raise ValueError(fid+' / '+' / '.join(q['report']['reasons']))
        if q['report']['fence_id']!=fid:raise ValueError('필지 담장 대상이 변경됐습니다: '+fid)
        trial=q['environment']
    return trial


def remove(environment,city,vid,remove_terrain=False,*,remove_internal_utility=False,disconnect_cross_utility=False,disconnect_cross_roads=False,retain_utility=False,retain_retired=False,remove_owned_attachments=False):
    if type(remove_owned_attachments) is not bool:raise ValueError('소유 시설·담장 삭제는 명시적으로 선택하세요.')
    if remove_owned_attachments:
        if environment.read_only or city.read_only or vid not in environment.data.get('villages',{}):
            raise ValueError('편집 가능한 마을을 명시적으로 선택하세요.')
        environment=_remove_owned_attachments(environment,city,vid)
    from building_creator.application.commands import village_bridges
    if village_bridges.selected(environment.data,vid):
        without=village_bridges.remove(environment,city,vid)
        return remove(without,city,vid,remove_terrain,remove_internal_utility=remove_internal_utility,disconnect_cross_utility=disconnect_cross_utility,disconnect_cross_roads=disconnect_cross_roads,retain_utility=retain_utility,retain_retired=retain_retired)
    from building_creator.core.fence_archive import KEY as FENCE_ARCHIVE
    if FENCE_ARCHIVE in environment.data['villages'][vid].get('extensions',{}) and not retain_retired:raise ValueError('보존된 담장 기록이 있는 마을은 삭제할 수 없습니다: '+vid)
    if environment.read_only or city.read_only:raise ValueError('읽기 전용 환경·도시의 마을을 변경하지 않습니다.')
    from building_creator.core.facility_archive import KEY as FACILITY_ARCHIVE
    archive=environment.data['villages'][vid].get('extensions',{}).get(FACILITY_ARCHIVE)
    if archive and archive.get('facilities') and not retain_retired:
        raise ValueError('마을에 삭제된 복사 시설 자산 보존 기록이 있습니다. 원본을 보존하고 먼저 내보내기·복구를 처리하세요: '+vid+' / '+', '.join(sorted(archive['facilities'])))
    if any(type(v) is not bool for v in (remove_internal_utility,disconnect_cross_utility,disconnect_cross_roads,retain_utility,retain_retired)):raise ValueError('도로·전선 해제와 보존 기록 이동은 명시적으로 선택하세요.')
    from building_creator.core.road_crossings import lifecycle_guard
    lifecycle_guard(environment.data,vid,removing=True)
    related=[cid for cid,item in environment.data.get('connections',{}).items() if vid in item.get('village_ids',[])]
    if related and disconnect_cross_roads:
        if environment.data['villages'][vid].get('ground_mode')=='APPLY_TERRAIN':raise ValueError('지형 적용 마을의 도로 동시 해제는 대상 지형 복원을 먼저 명시적으로 처리해야 합니다: '+vid)
        from building_creator.application.commands.village_cross_road import prepare
        disconnected=prepare(environment,city,vid,related)
        return remove(disconnected['environment'],city,vid,remove_terrain,remove_internal_utility=remove_internal_utility,disconnect_cross_utility=disconnect_cross_utility,retain_utility=retain_utility,retain_retired=retain_retired)
    internal=[];poles=set()
    for sid,span in environment.data.get('utility_spans',{}).items():
        ends=[environment.data['facilities'][span[key]].get('owner_id') for key in ('source_facility_id','target_facility_id')]
        if vid not in ends:continue
        if not remove_internal_utility or (ends!=[vid,vid] and not disconnect_cross_utility):raise ValueError('마을 삭제 전에 장면 소유 전선 연결의 양 끝을 명시적으로 처리하세요: '+sid+' / '+', '.join(ends))
        internal.append(sid)
        poles.update(fid for fid,owner in zip((span['source_facility_id'],span['target_facility_id']),ends) if owner==vid)
    if internal:
        if environment.data['villages'][vid].get('ground_mode')=='APPLY_TERRAIN':raise ValueError('지형 적용 마을의 전선 동시 삭제는 대상 지형 복원을 먼저 명시적으로 처리해야 합니다: '+vid)
        # Reuse existing individual removal commands and their complete
        # protected/opaque/attachment checks. The returned documents remain
        # unpublished until the ordinary combined transaction commits.
        from building_creator.application.commands.utility_connections import propose as remove_wire
        from building_creator.application.commands.facilities import propose as remove_facility
        result=environment
        for sid in sorted(internal):
            q=remove_wire(result,city,'RETIRE' if retain_utility else 'REMOVE',span_id=sid)
            if q['blocked']:raise ValueError(' / '.join(q['report']['reasons']))
            result=q['environment']
        for fid in sorted(poles):
            facility=result.data['facilities'][fid]
            q=remove_facility(result,city,facility['region_id'],'REMOVE',facility_id=fid)
            if q['blocked']:raise ValueError(' / '.join(q['report']['reasons']))
            result=q['environment']
        return remove(result,city,vid,remove_terrain=remove_terrain,retain_retired=retain_retired)
    for j in environment.data.get('region_junctions',{}).values():
        owners={environment.data['regions'][r]['owner_id'] for r,_ in j['members']}
        if vid in owners and owners!={vid}:raise ValueError('다른 마을과 공유한 구역 경계를 먼저 Undo로 되돌리세요.')
    if any(a.get('owner_id')==vid for g in environment.data['grounds'].values() for a in g.get('applications',{}).values()):
        if not remove_terrain:raise ValueError('적용된 마을을 삭제하려면 전용 지형 제거를 명시적으로 선택하세요. 대상 지형 복원은 별도 미리보기와 보호 검사를 거칩니다: '+vid)
        from building_creator.application.commands.ground import unapply_to_link
        unlayered,city,_=unapply_to_link(environment,city,vid)
        return remove(unlayered,city,vid,remove_terrain=True,retain_retired=retain_retired)
    # Removing a linked village never removes its scene/other-village target.
    for cid in related:raise ValueError('마을 간 연결을 먼저 해제하거나 함께 편집하세요: '+cid)
    for g in environment.data['grounds'].values():
        if g.get('kind')=='LINK' and g.get('owner_id')!=vid and environment.data['grounds'][g['target_ground_id']].get('owner_id')==vid:
            raise ValueError('다른 마을이 이 지면에 연결되어 있습니다. 연결을 먼저 변경하세요.')
    _water_point_guard(environment,vid)
    from building_creator.application.commands.village_coasts import selected as selected_coasts
    coasts=selected_coasts(environment.data,vid,changing=True)
    if environment.data['villages'][vid].get('locked'):raise ValueError('잠긴 마을입니다.')
    if any(p.get('owner_id')==vid and (p.get('locked') or p.get('detached')) for p in city.data['placements'].values()):
        raise ValueError('보호된 마을 배치를 먼저 해제하세요.')
    d=environment.to_dict();town=city.to_dict();fid=d['villages'][vid]['frame_id']
    coast_regions={v['region_id'] for v in coasts.values()}
    if coasts:
        from building_creator.core.coast_retirement import retain
        retain(d,vid,remove_terrain=remove_terrain)
        for cid,v in coasts.items():
            if remove_terrain:d['coasts'].pop(cid)
            else:d['coasts'][cid]['owner_id']=environment.building_id
    if retain_retired:
        from building_creator.application.commands.village_retired_history import archive_fields,retain
        if archive_fields(d['villages'][vid]):retain(d,vid)
    if d.get('region_junctions'):d['region_junctions']={k:j for k,j in d['region_junctions'].items() if not all(d['regions'][r]['owner_id']==vid for r,_ in j['members'])}
    if d.get('road_junctions'):
        if any(j['owner_id']==vid and any(j.get(k) for k in ('locked','detached','user_modified','overrides')) for j in d['road_junctions'].values()):raise ValueError('보호된 교차로를 먼저 확인하세요.')
        d['road_junctions']={k:j for k,j in d['road_junctions'].items() if j['owner_id']!=vid}
    if any(f['owner_id']==vid for f in environment.data.get('fences',{}).values()):raise ValueError('마을 삭제 전에 담장·대문을 명시적으로 제거하세요.')
    if any(v['owner_id']==vid for v in environment.data.get('facilities',{}).values()):raise ValueError('마을 삭제 전에 생활시설·부착물을 명시적으로 제거하세요.')
    owned={key for category in CATEGORIES for key,item in d[category].items() if item['owner_id']==vid}
    for category in CATEGORIES:
        for key,item in list(d[category].items()):
            if item['owner_id']!=vid:continue
            if item.get('locked') or item.get('detached'):raise ValueError('보호된 마을 항목입니다: '+key)
            if not remove_terrain and (category in ('grounds','vegetation') or category=='regions' and key in coast_regions):
                # Leave the exact ground and layout in their existing frame.
                item['owner_id']=environment.building_id
            else:del d[category][key]
    d['strokes']=[s for s in d['strokes'] if s['owner_id']!=vid or not remove_terrain]
    for s in d['strokes']:
        if s['owner_id']==vid:s['owner_id']=environment.building_id
    if remove_terrain:d['frames'].pop(fid)
    else:d['frames'][fid]['owner_id']=environment.building_id
    d['villages'].pop(vid)
    town['placements']={k:v for k,v in town['placements'].items() if v['owner_id']!=vid}
    used={p['design_id'] for p in town['placements'].values()}
    exclusive=({p['design_id'] for p in city.data['placements'].values() if p['owner_id']==vid}|
               {bid for bid,design in city.data['designs'].items() if design.get('owner_id')==vid})-used
    removed={bid for bid in exclusive if city.data['designs'][bid].get('owner_id')==vid}
    for bid in removed:town['designs'].pop(bid)
    d['revision']+=1;town['revision']+=1
    return EnvironmentDocument(d),CityDocument(town),removed
