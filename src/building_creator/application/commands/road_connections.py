"""Explicit inter-village endpoint connection using existing roads and scene refs."""
from copy import deepcopy
from building_creator.core.values import new_id
from building_creator.core.environment import EnvironmentDocument,conflicts,latest_version
from building_creator.core.frames import point
from building_creator.core.road_connections import VERSION,ENVIRONMENT_VERSION,endpoint,typed,known
from building_creator.core.parcels import root

HISTORY='org.buildingcreator.road_connection_history'


def protected(d,items):
    for key,item in items:
        if any(item.get(k) for k in ('locked','detached','user_modified','overrides','attachments')):raise ValueError('잠금·분리·직접 수정·부착물을 먼저 보존하세요: '+key)


def mentions(value,ids):
    if isinstance(value,str):return value in ids
    if isinstance(value,dict):return any(mentions(k,ids) or mentions(v,ids) for k,v in value.items())
    if isinstance(value,(list,tuple)):return any(mentions(v,ids) for v in value)
    return False


def propose(env,city,region_id,road_a,point_a,road_b='',point_b='',*,remove=False,restore_id=''):
    if env.read_only or city is None or city.read_only or not env.data.get('frames'):raise ValueError('편집 가능한 기존 환경·도시와 명시적 좌표계가 필요합니다.')
    d=env.to_dict();before=None;report={'action':'UNJOIN' if remove else 'JOIN','road_id':'','before':None,'after':None,'references':[],
        'point_ids_added':[],'point_ids_removed':[],'segment_ids_added':[],'segment_ids_removed':[],'reasons':[]}
    if remove:
        matches=[(cid,c) for cid,c in typed(d).items() if c['road_id']==road_a]
        if len(matches)!=1:raise ValueError('해제할 장면 소유 연결 도로를 명시적으로 선택하세요: '+road_a)
        cid,connection=matches[0];before=deepcopy(d['roads'][road_a]);road=before;region_id=connection['region_id']
        ids={road_a,cid,*road['point_ids'],*road['segment_ids']}
        for category in ('grounds','regions','parcels','sites','facilities','fences','road_junctions','utility_spans','water_nodes','water_edges','roads','connections'):
            for key,value in d.get(category,{}).items():
                if (category,key) in (('roads',road_a),('connections',cid)):continue
                if mentions(value,ids):raise ValueError('연결 도로의 기존 참조·사용자 데이터를 먼저 명시적으로 처리하세요: '+cid+' / '+category+' / '+key)
        if any(mentions(v,ids) for key,v in d['extensions'].items() if key!=HISTORY) or mentions(city.data,ids):raise ValueError('환경·도시의 사용자 데이터가 연결 도로를 참조합니다: '+cid)
        history=d.get('extensions',{}).get(HISTORY)
        if history is not None and (not isinstance(history,dict) or history.get('version')!='1.0.0'):raise ValueError('미지원 연결 복구 기록을 덮어쓰지 않습니다: '+cid)
        retired=d['extensions'].setdefault(HISTORY,{'version':'1.0.0','retired':{}})['retired'];record={'connection':deepcopy(connection),'road':deepcopy(road)}
        if cid in retired and retired[cid]!=record:raise ValueError('기존 연결 보관 기록을 덮어쓰지 않습니다: '+cid)
        retired[cid]=record
        d['roads'].pop(road_a);d['connections'].pop(cid)
    elif restore_id:
        history=d.get('extensions',{}).get(HISTORY);retired=history.get('retired') if isinstance(history,dict) and history.get('version')=='1.0.0' else None
        record=retired.get(restore_id) if isinstance(retired,dict) else None
        if not isinstance(record,dict) or set(record)!={'connection','road'}:raise ValueError('명시한 연결 보관 기록이 없거나 지원하지 않는 데이터가 있습니다: '+str(restore_id))
        connection=deepcopy(record['connection']);road=deepcopy(record['road']);cid=restore_id
        if not known(connection) or connection.get('connection_id')!=cid or not isinstance(road,dict):raise ValueError('보관된 연결 ID와 형식이 다릅니다: '+cid)
        rid=connection.get('road_id');region_id=connection.get('region_id')
        if cid in d.get('connections',{}) or rid in d['roads']:raise ValueError('복구할 연결 또는 도로 ID가 이미 사용 중입니다: '+cid+' / '+str(rid))
        d['roads'][rid]=road;d.setdefault('connections',{})[cid]=connection
    else:
        region=d['regions'].get(region_id)
        if not region or region['owner_id']!=d['environment_id'] or root(d,region['ground_id'])!=region['ground_id']:raise ValueError('같은 실제 지면의 장면 소유 구역을 명시적으로 선택하세요. 새 구역·지면을 추측하지 않습니다.')
        a,b=endpoint(d,road_a,point_a),endpoint(d,road_b,point_b);frame=d['frames'][region['frame_id']]
        rid=new_id('road');cid=new_id('rcon')
        road={k:region[k] for k in ('ground_id','owner_id','frame_id')}
        road.update(points=[point(frame,e['world'],inverse=True) for e in (a,b)],width=a['width'],sidewalk=a['sidewalk'],traffic=a['traffic'],blend=3.,locked=False,extensions={})
        from building_creator.core.roads import promote
        promote(road,rid,region_id)
        if a['lanes'] is not None:
            from building_creator.core.road_lanes import KEY
            # New road profile, not a clone of the source's lock/user metadata.
            # Original and captured unknown source fields remain untouched.
            road['extensions'][KEY]={k:deepcopy(a['lanes'][k]) for k in ('version','count','forward','forward_side')}
            if a['sign']<0:road['extensions'][KEY]['forward']=a['lanes']['count']-a['lanes']['forward']
        connection={'kind':'ROAD','road_connection_version':VERSION,'connection_id':cid,'road_id':rid,
            'village_ids':sorted([a['owner_id'],b['owner_id']]),'endpoints':[{'road_id':e['road_id'],'point_id':e['point_id']} for e in (a,b)],
            'endpoint_binding':[a,b],**{k:road[k] for k in ('owner_id','frame_id','ground_id')},'region_id':region_id,'locked':False,'extensions':{}}
        d['roads'][rid]=road;d.setdefault('connections',{})[cid]=connection;d['version']=latest_version(d['version'],ENVIRONMENT_VERSION)
    region=d['regions'][region_id];ends=[endpoint(env.data,e['road_id'],e['point_id']) for e in connection['endpoints']]
    protected(d,[(cid,connection),(road_a if remove else connection['road_id'],road),(region_id,region),(road['ground_id'],d['grounds'][road['ground_id']]),
        *[(e['road_id'],d['roads'][e['road_id']]) for e in ends],*[(e['region_id'],d['regions'][e['region_id']]) for e in ends],
        *[(e['ground_id'],d['grounds'][e['ground_id']]) for e in ends],*[(e['owner_id'],d['villages'][e['owner_id']]) for e in ends]])
    for e in [road,*[d['roads'][e['road_id']] for e in ends]]:
        g=d['grounds'][e['ground_id']]
        if g.get('applications') or g.get('application_target') or d['grounds'][root(d,e['ground_id'])].get('applications'):raise ValueError('적용 지형의 연결은 먼저 적용을 Undo하세요.0.8.11 제한을 유지합니다: '+cid)
    rid=connection['road_id'];affected=[rid,*[e['road_id'] for e in ends]]
    if restore_id:report['action']='RESTORE'
    report.update(road_id=rid,before=before,after=road,connection_before=deepcopy(connection) if remove else None,connection_after=None if remove else deepcopy(connection),
        connection_id=cid,affected_road_ids=affected,road_ids=affected[1:] if remove else affected,
        region_ids=sorted({region_id,*[e['region_id'] for e in ends]}),removed_road_ids=[rid] if remove else [],new_road_ids=[] if remove else [rid],
        before_roads={key:deepcopy(env.data['roads'][key]) for key in affected if key in env.data['roads']},village_ids=connection['village_ids'])
    report['point_ids_removed' if remove else 'point_ids_added']=list(road['point_ids'])
    report['segment_ids_removed' if remove else 'segment_ids_added']=list(road['segment_ids'])
    for pid,p in env.data.get('parcels',{}).items():
        from building_creator.core.road_frontage import KEY
        if p.get('extensions',{}).get(KEY,{}).get('road_id') in affected:report['references'].append({'parcel_id':pid,'site_ids':[sid for sid,s in env.data['sites'].items() if s.get('parcel_id')==pid]})
    reasons=report['reasons']
    try:
        desired=EnvironmentDocument(d)
        if desired.read_only:raise ValueError('연결 형식의 명시적 버전을 확인하세요.')
        from building_creator.core.road_junctions import road_contact_reasons
        reasons.extend(road_contact_reasons(d,set(affected)))
        if not remove:
            from building_creator.core.regions import overlap,polygon
            from building_creator.core.roads import strip_polygons
            from building_creator.core.environment import polygon_distance
            from building_creator.core.vegetation import rows,plant_radius
            strips=[[point(d['frames'][road['frame_id']],p)[:2] for p in poly] for poly in strip_polygons(road)]
            for issue in conflicts(desired):reasons.append(issue['reason']+' / '+', '.join(issue['ids']))
            for pid,p in d.get('parcels',{}).items():
                poly=[point(d['frames'][p['frame_id']],v)[:2] for v in p['polygon']]
                if any(overlap(strip,poly)>1e-7 for strip in strips):reasons.append('기존 필지 영역과 연결 도로가 겹칩니다: '+pid)
            from building_creator.core.fences import layout
            for fid,f in d.get('fences',{}).items():
                for part in layout(d,f):
                    poly=[point(d['frames'][f['frame_id']],v)[:2] for v in part.get('clearance_polygon',part['footprint'])]
                    if any(overlap(strip,poly)>1e-7 for strip in strips):reasons.append('담장·대문 통과 여유와 연결 도로가 겹칩니다: '+fid+' / '+part['part_id'])
            from building_creator.core.facilities import world_areas
            for fid,f in d.get('facilities',{}).items():
                if any(overlap(strip,poly)>1e-7 for strip in strips for poly in world_areas(d,f)):reasons.append('생활시설·사용 여유와 연결 도로가 겹칩니다: '+fid)
            for settings in d['vegetation'].values():
                for kind,row in rows(settings):
                    q=point(d['frames'][settings['frame_id']],row[:3]);radius=plant_radius(kind,row[3])
                    if any(polygon_distance(*q[:2],strip)<radius-1e-7 for strip in strips):reasons.append('기존 식생을 자동 이동하지 않습니다: '+str(row[6] if len(row)>6 else row[:2]))
        d['revision']=env.data['revision']+1;desired=EnvironmentDocument(d)
        from building_creator.core.ground_surface import refresh_links
        desired=refresh_links(desired)
        report['link_evidence_changes']=[{'ground_id':gid,'target_ground_id':g['target_ground_id'],'owner_id':g['owner_id'],
            'before':env.data['grounds'][gid]['surface_evidence'],'after':g['surface_evidence']} for gid,g in desired.data['grounds'].items()
            if g['kind']=='LINK' and env.data['grounds'][gid]['surface_evidence']!=g['surface_evidence']]
    except (ValueError,KeyError,TypeError) as exc:reasons.append(str(exc));desired=env
    report['reasons']=list(dict.fromkeys(reasons))
    return {'environment':env if reasons else desired,'city':city,'report':report,'blocked':bool(reasons)}
