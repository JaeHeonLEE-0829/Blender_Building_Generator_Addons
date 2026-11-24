"""Prepare an unpublished, same-ID recovery from one explicit village bundle.

This is only the document half of recovery: it does not authorize removal,
restore Blender resources, or publish a transaction.
"""
from copy import deepcopy
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import digest
from building_creator.application.commands.village import CATEGORIES,FORMAT,SOURCE_RECORD,validate_placement

ENV_MAPS=(*CATEGORIES,'frames','villages','fences','region_junctions','road_junctions','utility_spans')
CITY_MAPS=('designs','placements')


def prepare(environment, city, preset,*,restore_link=False,restore_cross=False):
    """Return proposed authorities without mutating input or inventing IDs."""
    if environment.read_only or city.read_only:raise ValueError('읽기 전용 환경·도시는 복구할 수 없습니다.')
    if any(type(v) is not bool for v in (restore_link,restore_cross)):raise ValueError('원래 지면과 연결 복구는 명시적으로 선택하세요.')
    if not isinstance(preset,dict) or preset.get('format')!=FORMAT or not isinstance(preset.get('payload'),dict):raise ValueError('마을 저장 묶음을 명시적으로 선택하세요.')
    if preset.get('version') not in ('1.0.0','1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0'):raise ValueError('지원하지 않는 마을 저장 묶음 버전입니다.')
    payload=preset['payload']
    if digest(payload)!=preset.get('sha256'):raise ValueError('마을 저장 묶음의 내용 해시가 다릅니다.')
    resources=payload.get('resources')
    if resources is not None:
        if preset['version'] not in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0'):raise ValueError('독립 조명 자원에 지원되는 마을 묶음 버전이 필요합니다.')
        from building_creator.application.commands.village_resources import validate
        validate(resources)
    incoming=EnvironmentDocument(payload['environment']);town=CityDocument(payload['city'])
    if incoming.read_only or town.read_only or len(incoming.data.get('villages',{}))!=1:raise ValueError('지원하는 단일 마을 문서가 필요합니다.')
    if incoming.building_id!=environment.building_id or town.building_id!=city.building_id:raise ValueError('원래 환경·도시 ID가 다릅니다. 자동으로 다시 연결하지 않습니다.')
    from building_creator.core.environment import latest_version
    if town.data['version']!=city.data['version'] or (incoming.data['version']!=environment.data['version'] and (not restore_link or latest_version(environment.data['version'],incoming.data['version'])!=incoming.data['version'])):raise ValueError('원래 환경·도시 버전이 달라 명시적인 이전이 필요합니다.')
    if incoming.data.get('connections'):raise ValueError('마을 간 도로 연결은 별도 복구가 필요합니다.')
    village_id=next(iter(incoming.data['villages']))
    from building_creator.application.commands.village_cross_utility_bundle import KEY as CROSS_KEY,validate as validate_cross
    cross=payload.get(CROSS_KEY)
    if preset['version']=='1.7.0' or (preset['version']=='1.8.0' and cross is not None):validate_cross(cross,incoming.building_id,village_id)
    elif cross is not None:raise ValueError('마을 간 전선 보관에는 명시적인 1.7 묶음이 필요합니다.')
    if restore_cross and (cross is None or not restore_link):raise ValueError('마을 간 전선 복구는 보관 기록과 원래 지면 연결을 명시적으로 선택해야 합니다.')
    from building_creator.application.commands.village_cross_road_bundle import KEY as ROAD_KEY,validate as validate_roads
    roads=payload.get(ROAD_KEY)
    if preset['version']=='1.8.0':validate_roads(roads,incoming.building_id,village_id)
    elif roads is not None:raise ValueError('마을 간 도로 보관에는 명시적인 1.8 묶음이 필요합니다.')
    for sid,span in incoming.data.get('utility_spans',{}).items():
        ends=[incoming.data.get('facilities',{}).get(span.get(k),{}).get('owner_id') for k in ('source_facility_id','target_facility_id')]
        if ends!=[village_id,village_id]:raise ValueError('다른 마을에 연결된 전선은 함께 명시적으로 복구해야 합니다: '+sid)
    from building_creator.application.commands import ground_resources
    for ground in incoming.data.get('grounds',{}).values():
        if ground.get('kind') in ('EXTERNAL','LINK'):raise ValueError('외부·연결 지면의 실제 Blender 자원 복구가 필요합니다.')
        if ground.get('kind')=='MESH':
            resource=ground.get('extensions',{}).get(ground_resources.KEY)
            if preset['version'] not in ('1.5.0','1.6.0','1.7.0','1.8.0') or resource is None:raise ValueError('복사 지면의 실제 재질 자원이 필요합니다.')
            ground_resources.validate(resource,ground.get('material_refs',[]))
    sources=payload['blueprints'];designs=town.data['designs']
    if not isinstance(sources,dict) or not set(designs)<=set(sources):raise ValueError('복구할 건물 설계가 누락됐습니다.')
    active_sources={bid:sources[bid] for bid in designs}
    textures=payload.get('texture_resources')
    if textures is not None:
        if preset['version'] not in ('1.4.0','1.5.0','1.6.0','1.7.0','1.8.0'):raise ValueError('독립 이미지 자원에 지원되는 마을 묶음 버전이 필요합니다.')
        from building_creator.application.commands.village_textures import validate
        validate(textures,active_sources,allow_unused=bool(set(sources)-set(designs)))
    blueprints={}
    for bid,raw in active_sources.items():
        bp=BuildingBlueprint(raw)
        if bp.read_only or bp.building_id!=bid:raise ValueError('건물 설계의 ID 또는 버전이 다릅니다: '+bid)
        from building_creator.application.commands.village_textures import references
        if textures is None and any(references(raw)):raise ValueError('건물 이미지의 독립 자원 복구가 필요합니다: '+bid)
        blueprints[bid]=bp
    d=environment.to_dict();c=city.to_dict();source=incoming.to_dict();oldtown=town.to_dict();restored_ground=None
    if restore_link:d['version']=incoming.data['version']
    if restore_link:
        from building_creator.application.commands.ground import PORTABLE_LINK_SOURCE
        marked=[(gid,g) for gid,g in source['grounds'].items() if PORTABLE_LINK_SOURCE in g.get('extensions',{})]
        if len(marked)!=1 or len(source['grounds'])!=1:raise ValueError('원래 지면 연결 복구는 명시적 복사 지면 한 개가 필요합니다.')
        gid,copy=marked[0];meta=copy['extensions'][PORTABLE_LINK_SOURCE]
        if not isinstance(meta,dict) or meta.get('version')!='1.0.0':raise ValueError('지원하지 않는 원래 지면 기록은 연결 복구하지 않습니다: '+gid)
        alias=deepcopy(meta.get('alias_before_copy'));target=alias.get('target_ground_id') if isinstance(alias,dict) else None
        if not isinstance(alias,dict) or alias.get('kind')!='LINK' or alias.get('owner_id')!=village_id or alias.get('frame_id')!=source['villages'][village_id]['frame_id'] or target not in d['grounds']:
            raise ValueError('저장된 원래 지면 ID·소유권 또는 대상이 다릅니다: '+gid)
        if meta.get('target_ground_id')!=target or meta.get('target_object_id')!=alias.get('target_object_id') or meta.get('surface_evidence')!=alias.get('surface_evidence'):
            raise ValueError('저장된 원래 지면 연결 기록이 서로 다릅니다: '+gid)
        application=meta.get('application')
        if (application is None)!=(not alias.get('application_target')) or meta.get('application_target')!=alias.get('application_target'):
            raise ValueError('저장된 지형 적용과 연결 기록이 다릅니다: '+gid)
        if application is not None:
            if not isinstance(application,dict) or alias['application_target']!=target:raise ValueError('저장된 적용 지형 대상이 다릅니다: '+gid)
            alias.pop('application_target')
        source['grounds'][gid]=alias;source['villages'][village_id]['ground_mode']='LINK';restored_ground=(gid,copy,meta)
    def same_other(left,right,excluded):
        return {k:v for k,v in left.items() if k not in excluded}=={k:v for k,v in right.items() if k not in excluded}
    comparable=deepcopy(d);source_comparable=deepcopy(source)
    if roads and roads.get('version')=='1.1.0':
        from building_creator.application.commands.road_connections import HISTORY as ROAD_HISTORY
        original=deepcopy(roads['scene_extensions']);current=comparable.get('extensions',{}).get(ROAD_HISTORY);previous=original.get(ROAD_HISTORY)
        if current is not None:
            if not isinstance(current,dict) or current.get('version')!='1.0.0' or not isinstance(current.get('retired'),dict):raise ValueError('기존 도로 보관 기록이 지원되지 않습니다.')
            old_records=previous.get('retired',{}) if isinstance(previous,dict) else {}
            for cid,record in roads['connections'].items():
                if current['retired'].get(cid)!=record:raise ValueError('저장된 도로와 현재 보관 기록이 다릅니다: '+cid)
                if cid not in old_records:current['retired'].pop(cid,None)
            if not current['retired'] and previous is None:comparable['extensions'].pop(ROAD_HISTORY)
        source_comparable['extensions']=original
    from building_creator.application.commands.village_retired_history import KEY as RETIRED_KEY,known as known_retired,archive_fields
    current_history=comparable.get('extensions',{}).get(RETIRED_KEY);previous_history=source_comparable.get('extensions',{}).get(RETIRED_KEY)
    expected_archives=archive_fields(source['villages'][village_id])
    if current_history is not None:
        if not known_retired(current_history):raise ValueError('장면의 마을 보존 기록을 변경하지 않습니다.')
        if previous_history is not None and not known_retired(previous_history):raise ValueError('묶음의 마을 보존 기록을 변경하지 않습니다.')
        current_versions=current_history['villages'].get(village_id,{})
        previous_versions=(previous_history or {}).get('villages',{}).get(village_id,{})
        added=set(current_versions)-set(previous_versions)
        if added:
            if len(added)!=1 or not expected_archives or archive_fields(current_versions[next(iter(added))])!=expected_archives:
                raise ValueError('마을의 보존 시설·담장 기록이 묶음과 다릅니다: '+village_id)
            current_versions.pop(next(iter(added)))
            if not current_versions:current_history['villages'].pop(village_id)
            if not current_history['villages'] and previous_history is None:comparable['extensions'].pop(RETIRED_KEY)
    if cross:
        from building_creator.application.commands.utility_connections import HISTORY
        current=comparable.get('extensions',{}).get(HISTORY);old=source_comparable.get('extensions',{}).get(HISTORY)
        if current is not None:
            if not isinstance(current,dict) or current.get('version')!='1.0.0' or not isinstance(current.get('retired'),dict):raise ValueError('기존 전선 보관 기록이 지원되지 않습니다.')
            original=old.get('retired',{}) if isinstance(old,dict) else {}
            for sid,span in cross['spans'].items():
                if sid in current['retired'] and current['retired'][sid]!=span:raise ValueError('저장된 전선과 현재 보관 기록이 다릅니다: '+sid)
                if sid not in original:current['retired'].pop(sid,None)
            if not current['retired'] and old is None:comparable['extensions'].pop(HISTORY)
    if not same_other(comparable,source_comparable,set(ENV_MAPS)|{'revision','strokes','connections'}) or not same_other(c,oldtown,set(CITY_MAPS)|{'revision'}):
        raise ValueError('장면의 다른 권위 데이터가 달라 자동으로 덮어쓰지 않습니다.')
    for key in ENV_MAPS:
        existing=d.setdefault(key,{});added=source.get(key,{})
        if set(existing)&set(added):raise ValueError('복구할 환경 ID가 이미 사용 중입니다: '+', '.join(sorted(set(existing)&set(added))))
        existing.update(deepcopy(added))
    for key in CITY_MAPS:
        existing=c.setdefault(key,{});added=oldtown.get(key,{})
        if set(existing)&set(added):raise ValueError('복구할 도시 ID가 이미 사용 중입니다: '+', '.join(sorted(set(existing)&set(added))))
        existing.update(deepcopy(added))
    # Transport-only fields have no scene-wide authority. Retain them in the
    # village's existing source record, never interpreting opaque references.
    extras={'preset_extras':{k:deepcopy(v) for k,v in preset.items() if k not in {'format','version','name','payload','sha256','extensions'}},
            'preset_extensions':deepcopy(preset.get('extensions',{})),
            'payload_extras':{k:deepcopy(v) for k,v in payload.items() if k not in {'environment','city','blueprints','texture_resources','resources'}},
            'blueprints_extras':{k:deepcopy(v) for k,v in sources.items() if k not in designs}}
    if not isinstance(extras['preset_extensions'],dict):raise ValueError('마을 저장 파일의 확장 데이터 형식은 변경하지 않습니다.')
    if any(extras.values()):
        extensions=d['villages'][village_id].setdefault('extensions',{})
        record=extensions.setdefault(SOURCE_RECORD,{})
        if not isinstance(record,dict):raise ValueError('기존 마을 원본 보존 기록을 변경하지 않습니다: '+village_id)
        for key,values in extras.items():
            if not values:continue
            old=record.setdefault(key,{})
            if not isinstance(old,dict):raise ValueError('기존 마을 원본 보존 데이터 형식이 다릅니다: '+key)
            for name,value in values.items():
                if name in old and old[name]!=value:raise ValueError('기존 마을 원본 보존 데이터가 충돌합니다: '+key+' / '+name)
                old[name]=deepcopy(value)
        if extras['blueprints_extras'] and textures is not None:
            guard={'version':'1.0.0','resource':deepcopy(textures)}
            if 'texture_guard' in record and record['texture_guard']!=guard:raise ValueError('기존 미지 설계 이미지 보존 기록이 충돌합니다.')
            record['texture_guard']=guard
    for stroke in source.get('strokes',[]):
        if stroke in d['strokes']:raise ValueError('복구할 지형 편집 기록이 이미 있습니다.')
        d['strokes'].append(deepcopy(stroke))
    d['revision']+=1;c['revision']+=1
    proposed=EnvironmentDocument(d);proposed_city=CityDocument(c)
    if restored_ground and restored_ground[2].get('application') is not None:
        from building_creator.application.commands.ground import apply_village,_same_record_values
        from building_creator.core.ground_surface import refresh_links
        gid,copy,meta=restored_ground;target=meta['target_ground_id'];application=meta['application']
        proposed,proposed_city=apply_village(proposed,proposed_city,village_id,target,application.get('blend'))
        actual=deepcopy(proposed.data['grounds'][target].get('applications',{}).get(gid,{}));saved=meta['alias_before_copy']
        for key in ('sites','roads'):
            a=actual.get('source',{}).get(key);b=application.get('source',{}).get(key)
            if isinstance(a,list) and isinstance(b,list) and _same_record_values(a,b):actual['source'][key]=deepcopy(b)
        if actual==application:
            proposed=proposed.edited(lambda doc:doc['grounds'][target]['applications'].__setitem__(gid,deepcopy(application)))
            proposed=refresh_links(proposed)
        alias=proposed.data['grounds'][gid]
        if actual!=application or alias!=saved:
            fields=['application.'+k for k in sorted(set(actual)|set(application)) if actual.get(k)!=application.get(k)]
            fields+=['ground.'+k for k in sorted(set(alias)|set(saved)) if alias.get(k)!=saved.get(k)]
            if 'application.source' in fields:
                a=actual.get('source',{});b=application.get('source',{})
                fields.extend('application.source.'+k for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k))
            raise ValueError('원래 지형 적용 기록과 현재 지면이 달라 정확하게 복구할 수 없습니다: '+gid+' / '+target+' ('+', '.join(fields)+')')
    validate_placement(proposed)
    if restored_ground:
        from building_creator.application.commands.ground import copy_link_for_village_export
        gid,copy,meta=restored_ground
        replay=copy_link_for_village_export(proposed,village_id,gid,copy['mesh'],copy['material_refs'],copy['extensions'][ground_resources.KEY],source_parts=meta.get('source_parts'))
        if replay.data['grounds'][gid]!=copy:raise ValueError('복사 지면의 미지 데이터나 원래 연결을 정확히 복원할 수 없습니다: '+gid)
    if roads:
        from building_creator.application.commands.road_connections import HISTORY
        history=proposed.data.get('extensions',{}).get(HISTORY)
        for cid,record in roads['connections'].items():
            if not isinstance(history,dict) or history.get('version')!='1.0.0' or history.get('retired',{}).get(cid)!=record:raise ValueError('원래 장면의 보관 도로 기록이 없거나 다릅니다: '+cid)
    recovered_cross=[]
    if restore_cross:
        from building_creator.application.commands.utility_connections import HISTORY,propose as propose_wire
        def add_history(doc):
            history=doc.setdefault('extensions',{}).setdefault(HISTORY,{'version':'1.0.0','retired':{}})
            if not isinstance(history,dict) or history.get('version')!='1.0.0' or not isinstance(history.get('retired'),dict):raise ValueError('기존 전선 보관 기록을 변경하지 않습니다.')
            for sid,span in cross['spans'].items():
                if sid in history['retired'] and history['retired'][sid]!=span:raise ValueError('기존 전선 보관 기록과 충돌합니다: '+sid)
                history['retired'][sid]=deepcopy(span)
        proposed=proposed.edited(add_history)
        for sid in sorted(cross['spans']):
            result=propose_wire(proposed,proposed_city,'RESTORE',span_id=sid)
            if result['blocked']:raise ValueError(' / '.join(result['report']['reasons']))
            proposed=result['environment'];recovered_cross.append(sid)
    return {'environment':proposed,'city':proposed_city,'blueprints':blueprints,'village_id':next(iter(source['villages'])),
            'texture_resources':deepcopy(textures),'resources':deepcopy(resources),'restored_ground_id':restored_ground[0] if restored_ground else None,'restored_cross_ids':recovered_cross,'archived_road_ids':sorted(roads['connections']) if roads else []}
