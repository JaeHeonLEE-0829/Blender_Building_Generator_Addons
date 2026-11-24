"""Explicit existing-region props; retain the Environment authority and City."""
from copy import deepcopy
from building_creator.assets.living import resolve,BINDING_FIELDS
from building_creator.core.facilities import VERSION,known,areas,mount,fields,default_light,LIGHT_FIELDS
from building_creator.core.values import new_id
from building_creator.core.frames import point
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.application.commands.parcel_movement import protected

def propose(environment,city,region_id,action,*,facility_id='',kind='BENCH',position=(0,0),yaw=0,surface_triangles=(),lighting=None,surface_binding=None,road_sign=None,upgrade_asset=False,asset_record=None):
    import math
    if len(position)!=2 or any(type(n) not in (int,float) or not math.isfinite(n) for n in [*position,yaw]):raise ValueError('생활시설 위치·회전은 유한한 XY 미터·라디안 값입니다.')
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 기존 환경·도시가 필요합니다.')
    if type(upgrade_asset) is not bool:raise ValueError('자산 버전 교체는 명시적 선택이어야 합니다.')
    d=environment.to_dict();region=d['regions'].get(region_id)
    if region is None:raise ValueError('생활시설의 기존 구역을 명시적으로 선택하세요.')
    protected([(region_id,region),(region['ground_id'],d['grounds'][region['ground_id']]),(region['owner_id'],d['villages'].get(region['owner_id'],{}))])
    before=None
    if action=='RESTORE':
        from building_creator.core.facility_archive import KEY,MAPPING_KEY,known as known_archive,mapping_known,project
        archived_id=facility_id;fid=archived_id;village=d['villages'].get(region['owner_id'],{});extensions=village.get('extensions',{});archive=extensions.get(KEY)
        if not known_archive(archive) or fid not in archive['facilities']:raise ValueError('이 구역의 마을에서 보존 시설을 명시적으로 선택하세요: '+fid)
        v=deepcopy(archive['facilities'][archived_id]);mappings=extensions.get(MAPPING_KEY)
        if mappings is not None:
            if not mapping_known(mappings) or archived_id not in mappings['facilities']:raise ValueError('보존 시설의 명시적인 가져오기 참조 매핑이 없습니다: '+archived_id)
            v=project(v,mappings['facilities'][archived_id]);fid=v['facility_id']
        if fid in d.get('facilities',{}):raise ValueError('같은 시설 ID가 이미 사용 중입니다: '+fid)
        if not known(v) or any(v.get(k)!=region.get(k) for k in ('owner_id','frame_id','ground_id')) or v.get('region_id')!=region_id:
            raise ValueError('원래 구역·지면·소유자·프레임 참조가 달라 복구할 수 없습니다. 자동으로 재연결하지 않습니다: '+fid)
        protected([(fid,v)])
        if v.get('attachments'):raise ValueError('시설 부착물의 안전한 복구 매핑이 필요합니다: '+fid)
        d.setdefault('facilities',{})[fid]=v
        del archive['facilities'][archived_id]
        if mappings is not None:
            del mappings['facilities'][archived_id]
            if not mappings['facilities']:del extensions[MAPPING_KEY]
        if not archive['facilities']:del village['extensions'][KEY]
    elif action=='CREATE':
        fid=new_id('fac');v={'facility_schema_version':VERSION,'facility_id':fid,'asset_kind':kind,'asset_binding':resolve(kind)['binding'],'region_id':region_id,**{k:region[k] for k in ('owner_id','frame_id','ground_id')},'extensions':{}}
        d.setdefault('facilities',{})[fid]=v
    else:
        fid=facility_id;v=d.get('facilities',{}).get(fid)
        if not known(v):raise ValueError('지원하는 기존 생활시설을 명시적으로 선택하세요. 미지원 데이터를 채택하지 않습니다: '+fid)
        if v['region_id']!=region_id:raise ValueError('시설의 기존 소속 구역을 그대로 선택하세요: '+fid)
        before=deepcopy(v);protected([(fid,v)])
        if v.get('attachments'):raise ValueError('생활시설 부착물의 안전한 매핑이 필요합니다: '+fid)
        if action in ('REMOVE','REPLACE'):
            spans=[key for key,item in d.get('utility_spans',{}).items() if fid in (item.get('source_facility_id'),item.get('target_facility_id'))]
            if spans:raise ValueError('연결된 전선의 기존 포트·ID를 변경하지 않습니다. 명시적으로 연결을 먼저 처리하세요: '+fid+' / '+', '.join(sorted(spans)))
        if action=='REMOVE':
            if v.get('asset_copy'):
                from building_creator.core.facility_archive import retain,ENVIRONMENT_VERSION
                village=d['villages'].get(v['owner_id'])
                if village is None:raise ValueError('자산 보존 대상 마을을 찾을 수 없습니다: '+fid)
                retain(village,v)
                d['version']=latest_version(d['version'],ENVIRONMENT_VERSION)
            else:
                from building_creator.core.facility_surface import FIELDS as SURFACE_FIELDS
                from building_creator.assets.road_signs import FIELDS as SIGN_FIELDS
                if set(v.get('road_sign',{}))-SIGN_FIELDS or v.get('road_sign',{}).get('extensions'):raise ValueError('삭제할 도로 표지의 중첩 미지 데이터·사용자 기록을 먼저 보존하세요: '+fid)
                if set(v)-fields(v) or v.get('extensions') or set(v.get('asset_binding',{}))-BINDING_FIELDS or (v['asset_kind']=='STREETLIGHT' and set(v['lighting'])-LIGHT_FIELDS) or set(v.get('surface_binding',{}))-SURFACE_FIELDS:raise ValueError('삭제할 생활시설의 중첩 미지 데이터·사용자 기록을 먼저 보존하세요: '+fid)
            del d['facilities'][fid]
        elif action=='REPLACE':
            from building_creator.application.commands.facility_asset_candidates import candidate,retain_previous
            from building_creator.assets.road_signs import PROFILES as REPLACE_SIGNS
            if v['asset_kind'] not in ('BENCH','BIN','VENDING_DRINK','VENDING_CUP','STREETLIGHT','POLE_KR','POLE_JP',*REPLACE_SIGNS):raise ValueError('지원하지 않는 시설 자산입니다: '+fid)
            if set(v['asset_binding'])-BINDING_FIELDS:raise ValueError('기존 자산 바인딩의 알 수 없는 데이터를 먼저 보존하세요: '+fid)
            selected=candidate(asset_record,v['asset_kind'])
            if set(asset_record['realization'].get('material_resources',{}))!=set(asset_record['realization'].get('materials',[])):
                raise ValueError('사용자 시설 메시의 모든 실제 재질을 명시적으로 복사하세요: '+fid)
            retain_previous(v,selected['record'])
            v['asset_copy']=deepcopy(selected['record']);v['asset_binding']=deepcopy(selected['binding'])
        elif action!='MOVE':raise ValueError('지원하지 않는 생활시설 편집입니다: '+action)
        if action=='MOVE' and upgrade_asset:
            if v['asset_kind']!='BENCH' and not v['asset_kind'].startswith(('SIGN_','POLE_')):raise ValueError('명시적 구조 부품 버전 교체는 벤치·도로 표지·전신주에서 지원합니다: '+fid)
            if v.get('asset_copy'):raise ValueError('복사 자산은 명시적 자산 교체와 기존 자원 이력 보존을 사용하세요: '+fid)
            v['asset_binding'].update(resolve(v['asset_kind'])['binding'])
    if action not in ('REMOVE','RESTORE') and v['asset_kind']=='STREETLIGHT':
        light=deepcopy(v.get('lighting',default_light()))
        if lighting is not None:light.update({key:deepcopy(lighting[key]) for key in ('enabled','energy','color')})
        v['lighting']=light
    reasons=[]
    from building_creator.assets.road_signs import PROFILES as SIGN_PROFILES,defaults as sign_defaults,FIELDS as SIGN_FIELDS
    if action not in ('REMOVE','RESTORE') and v['asset_kind'] in SIGN_PROFILES:
        sign=deepcopy(v.get('road_sign',sign_defaults()))
        if road_sign is not None:sign.update({k:deepcopy(road_sign[k]) for k in SIGN_FIELDS-{'extensions','version'} if k in road_sign})
        v['road_sign']=sign
    if action not in ('REMOVE','RESTORE'):
        frame=d['frames'][v['frame_id']];v['position']=point(frame,[position[0],position[1],frame['origin'][2]],inverse=True);v['yaw']=yaw-frame['yaw']
        try:
            from building_creator.core.facility_surface import resolve as resolve_surface,FIELDS as SURFACE_FIELDS
            if surface_binding is not None:
                if before and set(before.get('surface_binding',{}))-SURFACE_FIELDS and before.get('surface_binding')!=surface_binding:raise ValueError('보도 연결의 중첩 미지 데이터를 먼저 보존하세요: '+fid)
                if surface_binding:
                    v['surface_binding']=deepcopy(surface_binding);v['position'],v['yaw'],_=resolve_surface(d,surface_binding)
                    protected([(surface_binding['road_id'],d['roads'][surface_binding['road_id']])]);resolve_surface(d,surface_binding,v)
                else:v.pop('surface_binding',None)  # Explicit ground selection, never an implicit fallback.
            elif 'surface_binding' in v:resolve_surface(d,v['surface_binding'],v)
            from building_creator.core.regions import polygon
            from building_creator.core.parcels import contains_polygon
            if any(not contains_polygon(polygon(region),poly) for poly in areas(v)):raise ValueError('생활시설 또는 전면 사용·정비 여유가 구역 범위 밖입니다: '+fid)
            mount(v,surface_triangles)
            if v==before:raise ValueError('생활시설 변경이 없습니다. 중복 확정하지 않습니다: '+fid)
        except ValueError as exc:reasons.append(str(exc))
    d['version']=latest_version(d['version'],'1.33.0' if any(value.get('asset_copy') for value in d.get('facilities',{}).values()) else '1.19.0' if any(value.get('asset_kind') in SIGN_PROFILES for value in d.get('facilities',{}).values()) else '1.17.0' if any('surface_binding' in value for value in d.get('facilities',{}).values()) else '1.16.0');d['revision']+=1
    if any(value.get('surface_binding',{}).get('mode')=='ROADSIDE' for value in d.get('facilities',{}).values()):d['version']=latest_version(d['version'],'1.48.0')
    result={'environment':environment,'city':city,'blocked':bool(reasons),'report':{'action':action,'facility_id':fid,'region_id':region_id,'before':before,'after':deepcopy(d.get('facilities',{}).get(fid)),'reasons':reasons,'fixed':['기존 건물·대지·필지·도로·담장·마당·식생·지면 높이'],'references':[{'region_id':region_id,'ground_id':region['ground_id'],'facility_id':fid}], 'retained_asset_facility_id':fid if action=='REMOVE' and before and before.get('asset_copy') else None,'archived_facility_id':archived_id if action=='RESTORE' else None}}
    if not reasons:
        try:result['environment']=EnvironmentDocument(d)
        except ValueError as exc:result['blocked']=True;result['report']['reasons'].append(str(exc))
    return result
