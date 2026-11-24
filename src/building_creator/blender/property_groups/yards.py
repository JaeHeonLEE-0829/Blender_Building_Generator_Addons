from bpy.props import StringProperty,EnumProperty,IntProperty,FloatVectorProperty,FloatProperty
from building_creator.blender.property_groups.parcel_movement import selector
_strings={}
def yard_items(s,context):
 from building_creator.blender.display_environment import load_environment
 from building_creator.core.yards import patches
 env=load_environment(s.id_data);p=env.data.get('parcels',{}).get(s.yard_parcel_id,{}) if env else {}
 values=[('NONE','편집할 마당 지정','여러 마당에서 대상을 명시적으로 선택하세요')]
 values += [(v['yard_id'],v['yard_id']+' · '+v['material'],v['yard_id']) for v in patches(p.get('yard'))]
 return [_strings.setdefault(v,v) for v in values]
def yard_get(s):return next((i for i,v in enumerate(yard_items(s,None)) if v[0]==s.yard_selection_id),0)
def yard_set(s,i):s.yard_selection_id=yard_items(s,None)[i][0] if i else ''

def service_items(s,kind):
 from building_creator.blender.display_environment import load_environment
 env=load_environment(s.id_data);items=[('NONE','명시적으로 선택','')]
 if env:
  if kind=='site':items += [(k,'점유 대지 · '+k[-8:],k) for k,v in sorted(env.data['sites'].items()) if v.get('parcel_id')==s.yard_parcel_id and v.get('placement_id')]
  else:items += [(v['gate']['gate_id'],'대문 · '+v['gate']['gate_id'][-8:],v['gate']['gate_id']) for v in env.data.get('fences',{}).values() if v.get('parcel_id')==s.yard_parcel_id and v.get('gate')]
 return [_strings.setdefault(v,v) for v in items]

def service_selector(kind):
 field='industrial_'+kind+'_id'
 return EnumProperty(name='서비스 대지' if kind=='site' else '서비스 대문',items=lambda s,c:service_items(s,kind),get=lambda s:next((i for i,v in enumerate(service_items(s,kind)) if v[0]==getattr(s,field)),0),set=lambda s,i:setattr(s,field,'' if not i else service_items(s,kind)[i][0]))
PROPERTIES={
 'yard_parcel_id':StringProperty(),
 'yard_parcel':selector('parcel','yard_parcel_id','소속 기존 필지'),
 'yard_selection_id':StringProperty(),
 'yard_selection':EnumProperty(name='편집할 마당',items=yard_items,get=yard_get,set=yard_set),
 'yard_action':EnumProperty(name='마당 작업',items=[('CREATE','포장 마당 생성','기존 지면 높이 유지'),('MOVE','경계 점 이동','선택 점만 변경'),('ADD','경계 점 추가','선택 점 다음에 추가'),('DELETE','경계 점 삭제','선택 점 삭제'),('STYLE','재질 변경','기존 경계·실측 지면 유지'),('REMOVE','마당 삭제','지면·건물·진입로 유지'),('SERVICE','공단 하역·회차 공간','기존 마당에 명시한 차량 전체 여유를 예약·도색'),('CLEAR_SERVICE','하역·회차 예약 해제','해당 기록·도색만 명시적으로 제거 · 마당/건물 유지')]),
 'yard_polygon':StringProperty(name='월드 XY 경계',default='[[0,0],[4,0],[4,4],[0,4]]'),
 'yard_index':IntProperty(name='경계 점 번호',default=1,min=1,max=128),
 'yard_position':FloatVectorProperty(name='새 월드 XY 점',size=2,default=(0,0)),
 'yard_material':EnumProperty(name='포장 재질',items=[('sidewalk','포장석',''),('retaining','콘크리트',''),('rock','석재','')]),
 'industrial_site_id':StringProperty(),'industrial_gate_id':StringProperty(),
 'industrial_site':service_selector('site'),'industrial_gate':service_selector('gate'),
 'industrial_turn_center':FloatVectorProperty(name='회차 중심 월드 XY(m)',size=2,default=(0,0)),
 'industrial_turn_radius':FloatProperty(name='후륜 축 회전 반경(m)',default=8.,precision=2),
 'industrial_loading_center':FloatVectorProperty(name='하역 중심 월드 XY(m)',size=2,default=(0,0)),
 'industrial_loading_length':FloatProperty(name='하역 길이(m)',default=10.,precision=2),
 'industrial_loading_width':FloatProperty(name='하역 폭(m)',default=4.,precision=2),
 'industrial_loading_yaw':FloatProperty(name='하역 월드 Z 방향(도)',default=0.,precision=2),
 'service_entry_side':EnumProperty(name='진입 회전',items=[('LEFT','왼쪽','기존 진입 진행 방향 기준'),('RIGHT','오른쪽','기존 진입 진행 방향 기준')]),
 'service_loading_side':EnumProperty(name='하역 궤적 회전',items=[('LEFT','왼쪽','후륜 궤적의 진행 방향 기준'),('RIGHT','오른쪽','후륜 궤적의 진행 방향 기준')]),
 'service_loading_motion':EnumProperty(name='하역 접근 기어',items=[('FORWARD','전진','회차부터 하역 자세까지 전진 유지'),('REVERSE','정지 후 후진','명시된 회차 접점에서 정지·변속 후 하역 자세까지 후진')]),
 'service_entry_radius':FloatProperty(name='진입 연결 반경(m,1mm)',default=8.,precision=3),
 'service_loading_radius':FloatProperty(name='하역 연결 반경(m,1mm)',default=8.,precision=3),
 'service_margin':FloatProperty(name='연결 포장 가장자리(m,1mm)',default=.1,precision=3)}
PROPERTIES['yard_action']=EnumProperty(name='마당 작업',items=[('CREATE','포장 마당 생성','기존 지면 높이 유지'),('MOVE','경계 점 이동','선택 점만 변경'),('ADD','경계 점 추가','선택 점 다음에 추가'),('DELETE','경계 점 삭제','선택 점 삭제'),('STYLE','재질 변경','기존 경계·실측 지면 유지'),('REMOVE','마당 삭제','지면·건물·진입로 유지'),('SERVICE','공단 하역·회차 공간','기존 마당에 명시한 차량 전체 여유를 예약·도색'),('CLEAR_SERVICE','하역·회차 예약 해제','해당 기록·도색만 명시적으로 제거'),('LINK_SERVICE','진입→회차→하역 연결','기존 대지·대문·운용 마당과 명시 회전·실측 지면 사용'),('CLEAR_LINK','서비스 연결 해제','연결 포장만 제거 · 기존 진입/마당/건물 유지')])
