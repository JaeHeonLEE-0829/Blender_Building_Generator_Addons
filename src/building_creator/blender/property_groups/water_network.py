"""Explicit selectors over the existing Environment water maps."""
from bpy.props import EnumProperty,StringProperty,FloatProperty,FloatVectorProperty,IntProperty,BoolProperty

_strings={}


def items(settings,category):
    from building_creator.blender.adapters.environment import load_environment
    env=load_environment(settings.id_data);result=[('NONE','명시적으로 선택','기존 수계 ID를 선택하세요')]
    if env:
        for key,value in sorted(env.data.get(category,{}).items()):
            if value.get('region_id')!=settings.region:continue
            def node_label(n):
                p=n['position'];role={'SOURCE':'상류','JUNCTION':'연결·합류','OUTLET':'출구'}.get(n['role'],n['role'])
                return role+' ('+', '.join(format(v,'.2f') for v in p)+')'
            label=node_label(value) if category=='water_nodes' else node_label(env.data['water_nodes'][value['source_id']])+' → '+node_label(env.data['water_nodes'][value['target_id']])
            if isinstance(value.get('name'),str) and value['name']:label=value['name']+' · '+label
            result.append((key,('잠금 · ' if value.get('locked') else '')+label+' · '+key[-6:],key+' / '+label))
    return [_strings.setdefault(row,row) for row in result]


def selector(field,category,label):
    def get(s):return next((i for i,row in enumerate(items(s,category)) if row[0]==getattr(s,field)),0)
    def set(s,i):setattr(s,field,items(s,category)[i][0])
    return EnumProperty(name=label,items=lambda s,c:items(s,category),get=get,set=set)


PROPERTIES={
    'water_mode':EnumProperty(name='편집 대상',items=[('NODE','연결점·수위','상류·합류·출구의 실제 수위를 소유'),('EDGE','수계 구간','명시적으로 선택한 두 연결점 사이의 수면·하상·강변')]),
    'water_node_action':EnumProperty(name='연결점 작업',items=[('CREATE','연결점 추가','새 연결점과 소유 구역을 명시'),('EDIT','연결점 편집','기존 위치·수위·역할 편집'),('REMOVE','연결점 삭제','연결된 구간·미지 참조가 있으면 차단'),('LOCK','연결점 잠금','위치·수위·연결 형상 보호'),('UNLOCK','연결점 잠금 해제','다른 잠금·사용자 수정은 유지')]),
    'water_edge_action':EnumProperty(name='구간 작업',items=[('CREATE','구간 연결','선택한 두 연결점을 연결'),('EDIT','치수·흐름 편집','폭·깊이·강변·젖은 경계·흐름'),('ADD_POINT','제어점 추가','명시한 순서에 새 점 추가'),('MOVE_POINT','제어점 이동','기존 점 ID 유지'),('DELETE_POINT','제어점 삭제','선택한 기존 점 삭제'),('REVERSE','흐름 반전','기존 역할·역경사 검사 유지'),('REMOVE','구간 삭제','기존 참조·미지 데이터 보존'),('LOCK','구간 잠금','구간 형상·치수·흐름 보호'),('UNLOCK','구간 잠금 해제','다른 잠금·사용자 수정은 유지'),('LOCK_POINT','제어점 잠금','선택한 점 ID의 위치·수위 보호'),('UNLOCK_POINT','제어점 잠금 해제','선택한 점의 잠금만 해제')]),
    'water_node_id':StringProperty(default='',options={'HIDDEN'}),'water_edge_id':StringProperty(default='',options={'HIDDEN'}),'water_source_id':StringProperty(default='',options={'HIDDEN'}),'water_target_id':StringProperty(default='',options={'HIDDEN'}),
    'water_node':selector('water_node_id','water_nodes','기존 연결점'),'water_edge':selector('water_edge_id','water_edges','기존 구간'),
    'water_source':selector('water_source_id','water_nodes','상류 연결점'),'water_target':selector('water_target_id','water_nodes','하류 연결점'),
    'water_role':EnumProperty(name='연결점 역할',items=[('SOURCE','상류','입력 없는 상류'),('JUNCTION','연결·합류','최대 두 상류와 하나의 하류'),('OUTLET','지정 출구','출력 없는 명시적 하류 출구')]),
    'water_position':FloatVectorProperty(name='월드 위치·수위',size=3,subtype='TRANSLATION'),
    'water_kind':EnumProperty(name='구간 종류',items=[('CHANNEL','일반 수계','역경사를 차단하는 연속 구간'),('DROP','명시적 낙차','제어점 없는10cm 종단 유출 경사와 하류 거품')]),
    'water_width':FloatProperty(name='수면 폭 (m)',default=2.,min=.25,max=50.),'water_depth':FloatProperty(name='깊이 (m)',default=1.,min=.1,max=20.),
    'water_bank_width':FloatProperty(name='강변 연결 폭 (m)',default=1.,min=.1,max=30.),'water_wet_width':FloatProperty(name='젖은 경계 폭 (m)',default=.2,min=.02,max=5.),
    'water_flow_speed':FloatProperty(name='흐름 속도 (m/s)',default=1.,min=0,max=20.),'water_index':IntProperty(name='제어점 순서',default=1,min=1,max=127),
    'water_details':BoolProperty(name='영향 ID·지면 범위',default=False,options={'SKIP_SAVE'}),
}
