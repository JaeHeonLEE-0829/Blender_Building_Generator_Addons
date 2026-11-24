from bpy.props import StringProperty,EnumProperty,FloatProperty,FloatVectorProperty,BoolProperty,IntProperty
from building_creator.assets.living import PROFILES
_strings={}
def options(s,kind):
    from building_creator.blender.display_environment import load_environment
    from building_creator.core.facilities import known
    e=load_environment(s.id_data);values=[('NONE','명시적으로 선택','')]
    if e:
        if kind=='archive':
            from building_creator.operators.facilities import _archive_candidates
            candidate=_archive_candidates.get(s.id_data.as_pointer(),{})
            if candidate.get('facility_id')==s.facility_selection_id:
                for record in candidate.get('records',[]):
                    asset=record['asset'];identity=asset['asset_id']+'@'+asset['version'];values.append((identity,identity,identity))
            return [_strings.setdefault(v,v) for v in values]
        if kind=='history':
            from building_creator.application.commands.facility_asset_candidates import HISTORY_KEY
            facility=e.data.get('facilities',{}).get(s.facility_selection_id,{})
            history=facility.get('extensions',{}).get(HISTORY_KEY,{})
            if isinstance(history,dict) and history.get('version')=='1.0.0' and isinstance(history.get('records'),list):
                for record in history['records']:
                    asset=record.get('asset',{}) if isinstance(record,dict) else {}
                    identity=asset.get('asset_id','')+'@'+asset.get('version','')
                    if identity!='@':values.append((identity,identity,identity))
            return [_strings.setdefault(v,v) for v in values]
        if kind=='retired':
            from building_creator.core.facility_archive import KEY,known as known_archive
            region=e.data['regions'].get(s.facility_region_id,{})
            village=e.data.get('villages',{}).get(region.get('owner_id'),{})
            archive=village.get('extensions',{}).get(KEY)
            if known_archive(archive):
                for key,v in sorted(archive['facilities'].items()):
                    values.append((key,PROFILES.get(v.get('asset_kind'),{}).get('name','보존 시설')+' · '+key[-8:],key))
            return [_strings.setdefault(v,v) for v in values]
        if kind in ('junction','crossing'):
            if kind=='junction':values.extend((k,v['kind']+' · '+k[-8:],k) for k,v in e.data.get('road_junctions',{}).items())
            else:values.extend((k,'횡단보도 · '+k[-8:],k) for k in e.data.get('road_junctions',{}).get(s.facility_sign_junction_id,{}).get('crossings',{}))
            return [_strings.setdefault(v,v) for v in values]
        if kind=='segment':
            road=e.data['roads'].get(s.facility_road_id,{})
            for i,key in enumerate(road.get('segment_ids',[])):values.append((key,'구간 '+str(i+1)+' · '+key[-8:],key))
            return [_strings.setdefault(v,v) for v in values]
        items=e.data['regions'] if kind=='region' else e.data['roads'] if kind=='road' else {k:v for k,v in e.data.get('facilities',{}).items() if known(v)}
        for key,v in sorted(items.items()):
            name=v.get('name','구역' if kind=='region' else '도로') if kind in ('region','road') else PROFILES[v['asset_kind']]['name'];values.append((key,name+' · '+key[-8:],key))
    return [_strings.setdefault(v,v) for v in values]
def selector(kind,field,name):
    return EnumProperty(name=name,items=lambda s,c:options(s,kind),get=lambda s:next((i for i,v in enumerate(options(s,kind)) if v[0]==getattr(s,field)),0),set=lambda s,i:setattr(s,field,'' if i==0 else options(s,kind)[i][0]))
PROPERTIES={
 'facility_action':EnumProperty(name='생활시설 작업',items=[('CREATE','새 시설 추가','명시적 기존 구역의 지면 위에만 추가'),('MOVE','기존 시설 이동·회전','기존 자산·ID·사용자 기록 유지'),('REPLACE','사용자 자산으로 교체','기존 시설 ID·소유권을 보존하며 명시한 자산을 복사'),('REMOVE','기존 시설 삭제','잠금·미지 데이터·부착물이 있으면 차단'),('RESTORE','보존 시설 복구','명시적 구역의 원래 참조와 충돌을 검증')]),
 'facility_selection_id':StringProperty(),'facility_selection':selector('facility','facility_selection_id','기존 생활시설'),
 'facility_retired_id':StringProperty(),'facility_retired':selector('retired','facility_retired_id','보존된 시설'),
 'facility_asset_source':EnumProperty(name='자산 출처',items=[('REGISTRY','등록된 자산',''),('HISTORY','이 시설의 이전 자산',''),('ARCHIVE','명시한 보관 파일','')]),
 'facility_history_id':StringProperty(),'facility_history':selector('history','facility_history_id','이 시설의 이전 자산'),
 'facility_archive_path':StringProperty(name='시설 자산 보관 파일',subtype='FILE_PATH',options={'SKIP_SAVE'}),
 'facility_archive_id':StringProperty(options={'SKIP_SAVE'}),'facility_archive':selector('archive','facility_archive_id','복원할 보관 자산'),
 'facility_archive_other':BoolProperty(name='다른 시설의 자산을 이 시설에 적용',default=False,options={'SKIP_SAVE'},description='아래 원본과 대상 ID를 확인하고 자산만 명시적으로 적용합니다'),
 'facility_upgrade_asset':BoolProperty(name='구조·연결 부품의 현재 자산 버전으로 교체',default=False,description='기존 시설 ID와 사용자 기록을 유지하며 새 버전을 명시적으로 선택. 선택하지 않으면 기존 정확한 버전 유지'),
 'facility_region_id':StringProperty(),'facility_region':selector('region','facility_region_id','기존 소속 구역'),
 'facility_kind':EnumProperty(name='실제 자산',items=[(k,v['name'],'고정 치수 · 지면 원점 / -Y 정면 / +Z 위') for k,v in PROFILES.items()]),
 'facility_position':FloatVectorProperty(name='월드 XY 위치(m)',size=2,default=(0,0),subtype='XYZ'),
 'facility_light_enabled':BoolProperty(name='가로등 켜짐',default=True),
 'facility_light_energy':FloatProperty(name='실제 광원 출력(W)',default=150,min=0,max=10000),
 'facility_light_color':FloatVectorProperty(name='실제 광원 색',subtype='COLOR',size=3,min=0,max=1,default=(1,.72,.42)),
 'facility_yaw':FloatProperty(name='월드 Z 회전',subtype='ANGLE',default=0),
 'facility_sign_rule':EnumProperty(name='독립 기반 시설 규칙',items=[('KR','한국','건축 양식과 독립'),('JP','일본','건축 양식과 독립')]),
 'facility_sign_travel':EnumProperty(name='적용 차량 진행 방향',items=[('FORWARD','구간 시작 → 끝','표지 정면은 접근 차량 쪽'),('REVERSE','구간 끝 → 시작','표지 정면은 접근 차량 쪽')]),
 'facility_sign_speed':IntProperty(name='표지 속도 숫자',default=30,min=10,max=80,step=10),
 'facility_sign_arrow':EnumProperty(name='명시한 출구 방향',items=[('STRAIGHT','직진',''),('LEFT','좌회전',''),('RIGHT','우회전','')]),
 'facility_sign_junction_id':StringProperty(),'facility_sign_junction':selector('junction','facility_sign_junction_id','대상 기존 교차로'),
 'facility_sign_crossing_id':StringProperty(),'facility_sign_crossing':selector('crossing','facility_sign_crossing_id','대상 기존 횡단보도'),
 'facility_sign_exit_road_id':StringProperty(),'facility_sign_exit_road':selector('road','facility_sign_exit_road_id','명시한 기존 출구 도로'),
 'facility_mount_mode':EnumProperty(name='명시적 받침 표면',items=[('GROUND','기존 지면','기존 지면 위의 독립 배치'),('SIDEWALK','지정 도로 보도','명시한 도로·구간의 실제 보도 상면'),('ROADSIDE','지정 도로변 지면','보도 없는 단일 직선 도로의 명시 좌우·구간 거리 · 차도 밖 기존 지면만 읽기')]),
 'facility_road_id':StringProperty(),'facility_road':selector('road','facility_road_id','연결할 기존 도로'),
 'facility_segment_id':StringProperty(),'facility_segment':selector('segment','facility_segment_id','기존 도로 구간'),
 'facility_surface_side':EnumProperty(name='도로 구간 기준 좌우',items=[('LEFT','왼쪽','선택 구간 시작→끝의 왼쪽'),('RIGHT','오른쪽','선택 구간 시작→끝의 오른쪽')]),
 'facility_surface_station':FloatProperty(name='구간 시작부터 거리(m)',min=0,default=5),
 'facility_surface_inset':FloatProperty(name='차도 경계부터 중심(m)',min=.01,default=1),
 'facility_surface_facing':EnumProperty(name='시설 정면',items=[('ALONG','도로 진행 방향','자산 -Y 정면을 구간 시작→끝으로'),('OPPOSITE','도로 반대 방향','자산 -Y 정면을 구간 끝→시작으로'),('TOWARD_ROAD','차도 쪽','자산 -Y 정면을 차도로'),('AWAY_ROAD','차도 반대쪽','자산 -Y 정면을 차도 바깥으로')]),
}
