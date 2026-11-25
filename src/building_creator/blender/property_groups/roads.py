"""Explicit road/point/segment selection; stable IDs live in the document."""
from bpy.props import EnumProperty,StringProperty,FloatProperty,FloatVectorProperty,IntProperty
_strings={}
def options(s,kind):
    from building_creator.blender.display_environment import load_environment
    from building_creator.core.roads import identities
    e=load_environment(s.id_data);items=[('NONE','명시적으로 선택','')]
    if e:
        if kind=='retired':
            from building_creator.application.commands.road_connections import HISTORY
            h=e.data.get('extensions',{}).get(HISTORY,{})
            if isinstance(h,dict) and h.get('version')=='1.0.0' and isinstance(h.get('retired'),dict):
                items.extend((k,'보관 연결 · '+k[-8:],k) for k in sorted(h['retired']) if k not in e.data.get('connections',{}))
        elif kind=='road':
            items.extend((k,e.data.get('villages',{}).get(v.get('owner_id'),{}).get('name','장면')+' · '+k[-8:],k) for k,v in e.data['roads'].items())
        elif kind=='region':items.extend((k,v.get('name','구역')+' · '+k[-8:],k) for k,v in e.data['regions'].items())
        elif kind in ('connect_segment','connect_point'):
            r=e.data['roads'].get(s.road_connect_target_id)
            if r:
                ids=identities(r,s.road_connect_target_id)[0 if kind=='connect_point' else 1]
                items.extend((k,str(i+1)+' · '+k[-8:],k) for i,k in enumerate(ids))
        elif s.road_selection_id in e.data['roads']:
            r=e.data['roads'][s.road_selection_id];p,g=identities(r,s.road_selection_id)
            ids=p if kind=='point' else g
            items.extend((k,str(i+1)+' · '+k[-8:],k) for i,k in enumerate(ids))
    return [_strings.setdefault(x,x) for x in items]
def selector(kind,field,name):
    def items(s,c):return options(s,kind)
    def get(s):return next((i for i,x in enumerate(options(s,kind)) if x[0]==getattr(s,field)),0)
    def set(s,i):setattr(s,field,options(s,kind)[i][0])
    return EnumProperty(name=name,items=items,get=get,set=set)
PROPERTIES={
 'road_selection_id':StringProperty(), 'road_region_id':StringProperty(),
 'road_retired_connection_id':StringProperty(),
 'road_retired_connection':selector('retired','road_retired_connection_id','복구할 보관 연결'),
 'road_point_id':StringProperty(), 'road_segment_id':StringProperty(),
 'road_selection':selector('road','road_selection_id','기존 도로'),
 'road_region':selector('region','road_region_id','소유 구역'),
 'road_point':selector('point','road_point_id','기존 제어점'),
 'road_segment':selector('segment','road_segment_id','기존 구간'),
 'road_action':EnumProperty(name='도로 작업',items=[('MOVE','제어점 이동',''),('ADD','제어점 추가',''),('DELETE','제어점 삭제',''),('DIMENSIONS','도로·보도 폭',''),('GRADE','종단 높이',''),('CREATE','기존 구역에 새 도로 작성','명시한 월드 시작·끝과 폭으로 새 도로를 작성합니다. 기존 도로와의 겹침은 교차로 연결을 함께 명시해야 합니다.'),('LANES','차로 수·방향·폭','차로 구분 도색을 편집합니다. 도로를 자동 확장하지 않습니다.'),('CURVE','구간 곡선 핸들','기존 구간의 두 월드 XYZ 핸들을 명시합니다.'),('LINEARIZE','선택 곡선 직선화','원래 점·구간 ID를 유지하며 두 핸들을 보관 기록으로 옮깁니다.')]),
 'road_insertion':EnumProperty(name='추가 위치',items=[('SEGMENT','선택 구간 안',''),('START','도로 시작 연장',''),('END','도로 끝 연장','')]),
 'road_position':FloatVectorProperty(name='제어점 월드 XYZ(m)',size=3),
 'road_handle_start':FloatVectorProperty(name='시작 쪽 핸들 월드 XYZ(m)',size=3),
 'road_handle_end':FloatVectorProperty(name='끝 쪽 핸들 월드 XYZ(m)',size=3),
 'road_end_position':FloatVectorProperty(name='새 도로 끝 월드 XYZ(m)',size=3,default=(10,0,0)),
 'road_connection':EnumProperty(name='새 도로 연결',items=[('NONE','독립 도로','다른 도로와 접촉하지 않는 새 도로'),('CROSS','기존 구간과 십자 연결','명시한 기존 구간과 새 도로의 내부를 한 번에 연결'),('T_START','새 도로 시작을 T자 연결','선택한 새 시작점을 기존 구간에 연결'),('T_END','새 도로 끝을 T자 연결','선택한 새 끝점을 기존 구간에 연결')],default='NONE'),
 'road_connect_target_id':StringProperty(),'road_connect_segment_id':StringProperty(),
 'road_connect_point_id':StringProperty(),
 'road_connect_point':selector('connect_point','road_connect_point_id','둘째 도로의 명시적 끝점'),
 'road_connect_target':selector('road','road_connect_target_id','연결할 기존 도로'),
 'road_connect_segment':selector('connect_segment','road_connect_segment_id','연결할 기존 구간'),
 'road_connect_height':FloatProperty(name='연결 접합 월드 높이(m)',default=.06),
 'road_via_points':StringProperty(default='',options={'HIDDEN','SKIP_SAVE'}),
 'road_connect_segment_b_index':IntProperty(default=0,min=0,max=64,options={'HIDDEN','SKIP_SAVE'}),
 'road_edit_width':FloatProperty(name='도로 폭(m)',default=4,min=.1,max=100),
 'road_edit_sidewalk':FloatProperty(name='한쪽 보도 폭(m)',default=1,min=0,max=30),
 'road_lane_count':IntProperty(name='전체 차로 수',default=2,min=1,max=8),
 'road_lane_forward':IntProperty(name='도로 진행 정방향 차로 수',default=1,min=0,max=8),
 'road_lane_side':EnumProperty(name='정방향 차로 쪽',items=[('RIGHT','진행 기준 우측 (한국)','건축 양식과 독립적인 우측 통행'),('LEFT','진행 기준 좌측 (일본)','건축 양식과 독립적인 좌측 통행')],default='RIGHT'),
}
_actions=PROPERTIES['road_action'].keywords['items']
PROPERTIES['road_action']=EnumProperty(name='도로 작업',items=[*_actions,('JOIN','마을 간 끝점 연결','명시한 두 마을 도로 끝점을 기존 장면 구역의 연결 도로로 잇습니다.'),('UNJOIN','장면 연결 도로 해제','선택한 연결 도로만 제거하고 원래 양쪽 끝마감을 복원합니다. 사용 중인 참조는 차단합니다.'),('RESTORE','보관된 마을 간 연결 복구','명시한 보관 기록의 원래 ID와 양 끝 참조가 그대로 안전한 경우 복구합니다.')])
