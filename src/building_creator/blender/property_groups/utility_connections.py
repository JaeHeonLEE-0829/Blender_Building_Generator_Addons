from bpy.props import StringProperty,EnumProperty,FloatProperty,BoolProperty
from building_creator.blender.adapters.environment import load_environment
_strings={}
def options(s,kind):
    e=load_environment(s.id_data);values=[('NONE','명시적으로 선택','')]
    if e:
        if kind=='span':values.extend((k,'전선 묶음 · '+k[-8:],k) for k in sorted(e.data.get('utility_spans',{})))
        elif kind=='retired':
            from building_creator.application.commands.utility_connections import HISTORY
            h=e.data.get('extensions',{}).get(HISTORY,{})
            if isinstance(h,dict) and h.get('version')=='1.0.0' and isinstance(h.get('retired'),dict):values.extend((k,'보관 전선 · '+k[-8:],k) for k in sorted(h['retired']) if k not in e.data.get('utility_spans',{}))
        else:values.extend((k,('한국' if v['asset_kind']=='POLE_KR' else '일본')+' 전신주 · '+k[-8:],k) for k,v in sorted(e.data.get('facilities',{}).items()) if v.get('asset_kind') in ('POLE_KR','POLE_JP'))
    return [_strings.setdefault(v,v) for v in values]
def selector(kind,field,name):return EnumProperty(name=name,items=lambda s,c:options(s,kind),get=lambda s:next((i for i,v in enumerate(options(s,kind)) if v[0]==getattr(s,field)),0),set=lambda s,i:setattr(s,field,'' if i==0 else options(s,kind)[i][0]))
PROPERTIES={
 'utility_action':EnumProperty(name='전력·통신 전선 작업',items=[('CREATE','기존 전신주 연결','명시한 양 끝 실제 포트'),('EDIT','처짐·통과 여유 편집','끝 포트·ID·사용자 기록 유지'),('RECONNECT','끝 전신주 명시적 재연결','새 양 끝을 명시 · 근처 자원 추측 금지'),('REMOVE','전선 묶음 삭제','중첩 미지 기록·부착물이 있으면 차단'),('RETIRE','전선 보관 후 해제','원래 전선과 ID를 장면에 보관하고 실제 전선만 해제합니다.'),('RESTORE','보관 전선 복구','원래 양 끝과 실제 안전 조건을 확인해 보관 전선 ID를 복구합니다.')]),
 'utility_selection_id':StringProperty(),'utility_selection':selector('span','utility_selection_id','기존 전선 묶음'),
 'utility_retired_id':StringProperty(),'utility_retired':selector('retired','utility_retired_id','복구할 보관 전선'),
 'utility_source_id':StringProperty(),'utility_source':selector('pole','utility_source_id','시작 기존 전신주'),
 'utility_target_id':StringProperty(),'utility_target':selector('pole','utility_target_id','끝 기존 전신주'),
 'utility_cross_village':BoolProperty(name='마을 간 장면 소유 연결',description='두 마을 전신주와 같은 실제 지면을 명시적으로 선택',default=False),
 'utility_sag':FloatProperty(name='처짐(m)',default=.6,min=.1,max=2),
 'utility_ground_clearance':FloatProperty(name='실제 지면 위 최소 여유(m)',default=4.5,min=4.5,max=12),
 'utility_road_clearance':FloatProperty(name='실제 도로 위 최소 여유(m)',default=5.5,min=5.5,max=12),
}
