from bpy.props import StringProperty,EnumProperty,FloatVectorProperty,BoolProperty,FloatProperty,IntProperty
_strings={}
def options(s,kind):
    from building_creator.blender.adapters.city import load_city
    from building_creator.blender.display_environment import load_environment
    e,c=load_environment(s.id_data),load_city(s.id_data);values=[('NONE','명시적으로 선택','')]
    items=c.data['placements'] if c and kind=='placement' else e.data.get('parcels',{}) if e else {}
    for k,v in sorted(items.items()):
        name=c.data['designs'][v['design_id']].get('name','건물') if kind=='placement' else v.get('name','필지')
        values.append((k,name+' · '+k[-8:],k))
    return [_strings.setdefault(v,v) for v in values]
def selector(kind,field,name):
    return EnumProperty(name=name,items=lambda s,c:options(s,kind),get=lambda s:next((i for i,x in enumerate(options(s,kind)) if x[0]==getattr(s,field)),0),set=lambda s,i:setattr(s,field,'' if i==0 else options(s,kind)[i][0]))
PROPERTIES={
 'move_mode':EnumProperty(name='작업 모드',items=[('HOUSE','집만 이동','건물·접지 대지만 이동, 필지·담장·대문 고정'),('PARCEL','필지 전체 이동','명시적 필지 소속 건물·접지·독립 담장 이동, 도로 유지'),('RECONNECT','도로·진입 재연결','도로/구간/site/대문을 명시적으로 선택, 내부 진입과 건물·필지 고정'),('GROUP','명시적 필지 공동 이동','공유 담장 양쪽과 소속 대상을 함께 선택, 선택하지 않은 이웃은 차단'),('ACCESS','기존 진입로 내부 편집','도로→대문과 건물 출입 앵커 유지 · 내부 제어점 추가·이동·삭제'),('ACCESS_SURFACE','기존 공단 진입 차량 포장','명시적 기존 대문·대지·도로 연결 · 폭/초기 종단 전환 · 건물·보호 높이 유지')]),
 'move_group_ids':StringProperty(default='[]',options={'SKIP_SAVE'}),
 'move_placement_id':StringProperty(),'move_placement':selector('placement','move_placement_id','기존 건물'),
 'move_parcel_id':StringProperty(),'move_parcel':selector('parcel','move_parcel_id','기존 필지'),
 'move_delta':FloatVectorProperty(name='월드 XY 이동량(m)',size=2,default=(0,0),subtype='XYZ'),
 'move_follow':BoolProperty(name='집만 이동 시 지형 추종',default=False),
 'reconnect_road_id':StringProperty(),'reconnect_segment_id':StringProperty(),'reconnect_site_id':StringProperty(),'reconnect_gate_id':StringProperty(),
 'reconnect_along':FloatProperty(name='구간 시작→접속 위치(m)',default=10,min=0),
 'access_action':EnumProperty(name='진입 제어점 작업',items=[('ADD','점 추가','선택 점 다음 · 출입 앵커 사이'),('MOVE','점 이동','선택한 내부 점만'),('DELETE','점 삭제','삭제 점·미지 데이터 기록 보존')]),
 'access_index':IntProperty(name='기존 경로 점 번호',default=2,min=1,max=128),
 'access_position':FloatVectorProperty(name='새 월드 XYZ 점(m)',size=3,default=(0,0,0),subtype='XYZ'),
 'access_vehicle_width':FloatProperty(name='차량 포장 실제 폭(m, 1mm)',default=3.2,min=3.1,max=3.7,precision=3),
 'access_vehicle_transition':FloatProperty(name='도로 높이 전환 길이(m, 1mm)',default=3.,min=.1,precision=3),
 'access_vehicle_end':IntProperty(name='차량 포장 마지막 기존 점',default=2,min=2,max=126),
 'access_surface_action':EnumProperty(name='차량 포장 작업',items=[('KEEP','직선 포장·폭 편집','기존 회전 연결은 유지'),('SET','도로 회전·앞치마 작성/편집','기존 도로 구간·대문·site 포장 유지 · 명시적8m 설계 차량'),('CLEAR','회전·앞치마만 제거','기존 직선 차량 포장·점·건물·대문 유지')]),
 'access_entry_radius':FloatProperty(name='후륜 축 회전 반경(m, 1mm)',default=8.,min=8.,max=24.,precision=3),
 'access_entry_arrival':EnumProperty(name='기존 도로 구간 진입 방향',items=[('FORWARD','구간 정방향 → 필지','선택 구간 첫 점에서 마지막 점으로 주행'),('REVERSE','구간 역방향 → 필지','선택 구간 마지막 점에서 첫 점으로 주행')]),
}

def connection_options(s,kind):
    from building_creator.blender.display_environment import load_environment
    from building_creator.core.roads import identities
    e=load_environment(s.id_data);items=[('NONE','명시적으로 선택','')]
    if e:
        if kind=='road':items += [(k,r.get('name','도로')+' · '+k[-8:],k) for k,r in sorted(e.data['roads'].items())]
        elif kind=='segment':
            road=e.data['roads'].get(s.reconnect_road_id)
            if road:items += [(k,'구간 '+str(i+1)+' · '+k[-8:],k) for i,k in enumerate(identities(road,s.reconnect_road_id)[1])]
        elif kind=='site':items += [(k,'대지 · '+k[-8:],k) for k,v in sorted(e.data['sites'].items()) if v.get('parcel_id')==s.move_parcel_id]
        elif kind=='gate':items += [(f['gate']['gate_id'],'대문 · '+f['gate']['gate_id'][-8:],f['gate']['gate_id']) for f in e.data.get('fences',{}).values() if f.get('parcel_id')==s.move_parcel_id and f.get('gate')]
    return [_strings.setdefault(v,v) for v in items]
def connection_selector(kind):
    field='reconnect_'+kind+'_id'
    return EnumProperty(name={'road':'연결할 기존 도로','segment':'연결할 도로 구간','site':'기존 진입 대지','gate':'기존 진입 대문'}[kind],
      items=lambda s,c:connection_options(s,kind),get=lambda s:next((i for i,v in enumerate(connection_options(s,kind)) if v[0]==getattr(s,field)),0),
      set=lambda s,i:setattr(s,field,'' if i==0 else connection_options(s,kind)[i][0]))
for kind in ('road','segment','site','gate'):PROPERTIES['reconnect_'+kind]=connection_selector(kind)
