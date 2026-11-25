import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty, StringProperty,CollectionProperty
from building_creator.blender.property_groups.parcel_layout import BCLayoutTarget,BCLayoutPreset
from building_creator.blender.property_groups.city import ground_poll
from building_creator.blender.environment_ui import start_items

_village_items=[]
_village_strings={}
_region_strings={}
_region_ground_strings={}
_region_junction_strings={}

def region_ground_items(s,context):
    from building_creator.blender.display_environment import load_environment
    e=load_environment(s.id_data);items=[('NONE','지면 지정','기존 지면을 명시적으로 지정하세요')]
    if e:items.extend((gid,g.get('name',gid[-8:])+' · '+e.data.get('villages',{}).get(g.get('owner_id'),{}).get('name','장면'),gid) for gid,g in e.data['grounds'].items())
    return [_region_ground_strings.setdefault(v,v) for v in items]

def region_ground_get(s):return next((i for i,v in enumerate(region_ground_items(s,None)) if v[0]==s.region_create_ground_id),0)
def region_ground_set(s,i):s.region_create_ground_id=region_ground_items(s,None)[i][0]

def region_junction_items(s,context):
    from building_creator.blender.display_environment import load_environment
    e=load_environment(s.id_data);items=[('NONE','공유 관계 지정','선택 점의 실제 공유 관계 ID를 지정하세요')]
    r=e.data['regions'].get(s.region,{}) if e else {};ids=r.get('point_ids',[])
    member=[s.region,ids[s.region_index-1]] if 0<s.region_index<=len(ids) else None
    if member:
        items.extend((jid,jid+' · '+str(len(j['members']))+'구역',str(j['members'])) for jid,j in e.data.get('region_junctions',{}).items() if member in j['members'])
    return [_region_junction_strings.setdefault(v,v) for v in items]

def region_junction_get(s):return next((i for i,v in enumerate(region_junction_items(s,None)) if v[0]==s.region_junction_id),0)
def region_junction_set(s,i):s.region_junction_id=region_junction_items(s,None)[i][0]

def region_items(settings,context):
    from building_creator.blender.display_environment import load_environment
    document=load_environment(settings.id_data)
    values=[('NONE','구역 지정','구역을 명시적으로 선택하세요')]
    if document:
        for rid,item in document.data['regions'].items():
            owner=item.get('owner_id',document.building_id);name=document.data.get('villages',{}).get(owner,{}).get('name','장면')
            values.append((rid,item.get('name',rid[-8:])+' · '+name,rid))
    return [_region_strings.setdefault(v,v) for v in values]

def region_get(s):return next((i for i,v in enumerate(region_items(s,None)) if v[0]==s.region_selection_id),0)
def region_set(s,i):s.region_selection_id=region_items(s,None)[i][0]
def neighbor_get(s):return next((i for i,v in enumerate(region_items(s,None)) if v[0]==s.neighbor_selection_id),0)
def neighbor_set(s,i):s.neighbor_selection_id=region_items(s,None)[i][0]
def region_point_changed(s,context):
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.core.regions import polygon
    from building_creator.core.frames import point
    env=load_environment(s.id_data)
    r=env.data['regions'].get(s.region) if env else None
    if r and 0<s.region_index<=len(polygon(r)):
        s.region_position=point(env.data.get('frames',{}).get(r.get('frame_id'),{'origin':[0,0,0],'yaw':0}),[*polygon(r)[s.region_index-1],0])[:2]


def village_items(settings,context):
    global _village_items
    from building_creator.blender.display_environment import load_environment
    scene=getattr(settings,'id_data',None) or (context.scene if context else None)
    document=load_environment(scene) if scene else None
    values=[('SCENE', '장면 전체', '모든 마을을 함께 표시')]
    if document:
        values.extend((vid,v['name'],'이 마을만 선택·수정합니다') for vid,v in document.data.get('villages',{}).items())
    _village_items=[_village_strings.setdefault(item,item) for item in values]
    return _village_items


def village_get(settings):
    identifiers=[item[0] for item in village_items(settings,None)]
    key=settings.village_selection_id
    if key:return identifiers.index(key) if key in identifiers else 0
    # Early 0.8.4 builds stored the dynamic enum index. Preserve the current
    # selection until the first explicit choice records its stable ID.
    legacy=settings.get('village',0)
    return legacy if type(legacy) is int and 0<=legacy<len(identifiers) else 0


def village_set(settings,value):
    items=village_items(settings,None)
    settings.village_selection_id=items[value][0] if 0<=value<len(items) else 'SCENE'


def target_ground(scene,document):
    owner=scene.bc_environment.village
    if owner=='SCENE':owner=''
    selected=scene.bc_environment.ground
    if selected and selected.get('bc_environment_id')==document.building_id:
        from building_creator.blender.adapters.environment import load_environment_plan
        plan=load_environment_plan(scene);entry=plan.by_id.get(selected.get('bc_environment_component')) if plan else None
        gid=entry.geometry_value('ground_id') if entry else None
        if not gid and entry and entry.component['semantic'].startswith('terrain:'):gid=entry.component['semantic'].split(':')[1]
        if gid in document.data['grounds']:
            if owner and document.data['grounds'][gid].get('owner_id')!=owner:raise ValueError('선택한 지면이 현재 편집 마을의 소유가 아닙니다.')
            if document.data['grounds'][gid]['kind'] in ('TERRAIN','MESH'):return gid
    choices=[gid for gid,g in document.data['grounds'].items() if g['kind'] in ('TERRAIN','MESH') and (not owner or g.get('owner_id')==owner)]
    if len(choices)!=1:raise ValueError('수정할 마을을 선택하세요. 여러 지면을 한꺼번에 수정하지 않습니다.')
    return choices[0]


def ground_changed(settings,context):
    settings.ground_requested=settings.ground is not None


_parcel_strings={}
def parcel_items(settings,context):
    from building_creator.blender.display_environment import load_environment
    e=load_environment(settings.id_data);items=[('NONE','필지 지정','기존 필지를 명시적으로 선택하세요')]
    if e:
        from collections import Counter
        parcels=e.data.get('parcels',{})
        suffixes=Counter(k[-8:] for k in parcels)
        for k,p in parcels.items():
            name=e.data.get('villages',{}).get(p['owner_id'],{}).get('name','장면')
            key=k[-8:] if suffixes[k[-8:]]==1 else k
            items.append((k,key+' · '+p['name']+' · '+name,k))
    return [_parcel_strings.setdefault(v,v) for v in items]
def parcel_get(s):return next((i for i,v in enumerate(parcel_items(s,None)) if v[0]==s.parcel_selection_id),0)
def parcel_set(s,i):s.parcel_selection_id=parcel_items(s,None)[i][0]
def merge_get(s):return next((i for i,v in enumerate(parcel_items(s,None)) if v[0]==s.parcel_merge_selection_id),0)
def merge_set(s,i):s.parcel_merge_selection_id=parcel_items(s,None)[i][0]
def parcel_point_changed(s,context):
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.core.frames import point
    e=load_environment(s.id_data);p=e.data.get('parcels',{}).get(s.parcel_selection_id) if e else None
    if p and 0<s.parcel_index<=len(p['polygon']):s.parcel_position=point(e.data['frames'][p['frame_id']],p['polygon'][s.parcel_index-1])

_road_strings={}
def frontage_road_items(s,context):
    from building_creator.blender.display_environment import load_environment
    e=load_environment(s.id_data);values=[('NONE','도로 지정','기존 도로를 명시적으로 선택하세요')]
    if e:
        for key,r in e.data['roads'].items():
            values.append((key,r.get('name',key[-8:])+' · '+str(len(r['points'])-1)+'개 선분',key))
    return [_road_strings.setdefault(v,v) for v in values]
def frontage_road_get(s):return next((i for i,v in enumerate(frontage_road_items(s,None)) if v[0]==s.frontage_road_id),0)
def frontage_road_set(s,i):s.frontage_road_id=frontage_road_items(s,None)[i][0]

class BCEnvironmentSettings(bpy.types.PropertyGroup):
    look_mode:EnumProperty(name='조명 원본',items=[('DAY','낮',''),('NIGHT','밤',''),('HDRI','HDRI 파일',''),('COLOR','단색 World',''),('RESTORE','이전 World 복원','')],default='DAY')
    look_preset_path:StringProperty(name='불러온 조명 프리셋',subtype='FILE_PATH')
    look_preset_hash:StringProperty(options={'HIDDEN'})
    look_preset_name:StringProperty(name='저장 이름',default='내 조명')
    look_preset_copy:BoolProperty(name='HDRI 원본을 별도 복사해 함께 저장',default=True)
    look_hdri:StringProperty(name='HDRI 원본',subtype='FILE_PATH')
    look_accept_source:BoolProperty(name='같은 경로의 변경된 HDRI 원본 수락',default=False)
    look_strength:FloatProperty(name='World 밝기',default=.5,min=0,max=100)
    look_rotation:FloatProperty(name='HDRI 회전',subtype='ANGLE',default=0)
    look_color:FloatVectorProperty(name='World 색',size=4,subtype='COLOR',default=(.63,.75,.9,1),min=0,max=1)
    look_sun_enabled:BoolProperty(name='독립 태양 사용',default=True)
    look_sun_energy:FloatProperty(name='태양 밝기',default=2,min=0,max=100)
    look_sun_angle:FloatProperty(name='태양 각지름',subtype='ANGLE',default=.12,min=0,max=3.141592653589793)
    look_sun_rotation:FloatVectorProperty(name='태양 회전 XYZ',size=3,subtype='EULER',default=(.45,-.5,-.6))
    layout_targets:CollectionProperty(type=BCLayoutTarget)
    layout_presets:CollectionProperty(type=BCLayoutPreset)
    layout_seed:IntProperty(name='자동배치 시드',default=42)
    layout_height:FloatProperty(name='새 대지 기준 월드 높이 (m)',default=0)
    layout_margin:FloatProperty(name='보호 대지 여유 (m)',default=3,min=0)
    frontage_road_id:StringProperty(default='',options={'HIDDEN'})
    frontage_road:EnumProperty(name='전면을 사용할 도로',items=frontage_road_items,get=frontage_road_get,set=frontage_road_set)
    frontage_first:IntProperty(name='시작 도로 선분 (1부터)',default=1,min=1)
    frontage_last:IntProperty(name='끝 도로 선분 (포함)',default=1,min=1)
    frontage_side:EnumProperty(name='도로 진행 방향의 전면',items=[('LEFT','왼쪽','제어점 순서의 왼쪽'),('RIGHT','오른쪽','제어점 순서의 오른쪽')])
    frontage_offset:FloatProperty(name='각 선분 시작 이격 (m)',default=1,min=0)
    frontage_count:IntProperty(name='선분당 신규 후보 수',default=1,min=1,max=32)
    frontage_width:FloatProperty(name='전면 폭 (m)',default=12,min=.01)
    frontage_depth:FloatProperty(name='필지 깊이 (m)',default=12,min=.01)
    frontage_setback:FloatProperty(name='도로·보도 밖 이격 (m)',default=1,min=0)
    frontage_gap:FloatProperty(name='후보 사이 간격 (m)',default=0,min=0)
    frontage_boundary:FloatProperty(name='구역 경계 이격 (m)',default=0,min=0)
    frontage_entry:FloatProperty(name='도로 쪽 진입 각도 (도)',default=0,min=-80,max=80)
    parcel_selection_id:StringProperty(default='',options={'HIDDEN'})
    parcel_attachment_details:BoolProperty(name='영향 부품 ID 펼치기',default=False,options={'SKIP_SAVE'})
    parcel_joint_ids:StringProperty(default='[]',options={'SKIP_SAVE','HIDDEN'})
    parcel_merge_selection_id:StringProperty(default='',options={'HIDDEN'})
    parcel_merge:EnumProperty(name='병합할 두 번째 필지',items=parcel_items,get=merge_get,set=merge_set)
    parcel_cut_edge_a:IntProperty(name='시작 선분 (1부터)',default=1,min=1,max=128)
    parcel_cut_edge_b:IntProperty(name='끝 선분 (1부터)',default=3,min=1,max=128)
    parcel_cut_t_a:FloatProperty(name='시작 선분 비율',default=.5,min=0,max=1)
    parcel_cut_t_b:FloatProperty(name='끝 선분 비율',default=.5,min=0,max=1)
    parcel:EnumProperty(name='선택 필지',items=parcel_items,get=parcel_get,set=parcel_set,update=parcel_point_changed)
    use_parcel:BoolProperty(name='선택 필지에 수동 배치',default=False)
    parcel_name:StringProperty(name='필지 이름',default='필지')
    parcel_operation:EnumProperty(name='필지 작업',items=[('CREATE','생성','명시적으로 지정한 기존 구역 안에 생성'),('MOVE','점 이동','선택 점 월드 XY 이동'),('ADD','점 추가','선택 점 뒤에 삽입'),('DELETE','점 삭제','선택 점 삭제'),('REMOVE','필지 삭제','참조 없는 필지만 삭제'),('SPLIT','안전한 분할','지정 경계의 두 점을 잇는 내부 선분'),('MERGE','안전한 병합','실제 공유 경계를 가진 두 필지 · 첫 필지 ID 유지'),('FRONTAGE','도로 전면에서 생성','선택한 도로 구간·방향의 신규 후보만 생성 · 기존 필지는 유지'),('WATER_FRONTAGE','수로 전면에서 생성','명시한 기존 시골 수로·구간·강변 이격 · 기존 필지와 수계 유지')])
    parcel_shape:EnumProperty(name='필지 형상',items=[('RECTANGLE','사각형','회전 가능한 사각형'),('TRAPEZOID','사다리꼴','아래 폭과 위 폭을 명시'),('POLYGON','단순 다각형','월드 XY 배열')])
    parcel_center:FloatVectorProperty(name='중심 월드 XY (m)',size=2)
    parcel_width:FloatProperty(name='아래 폭 (m)',default=12,min=.01)
    parcel_depth:FloatProperty(name='깊이 (m)',default=12,min=.01)
    parcel_top_width:FloatProperty(name='위 폭 (m)',default=8,min=.01)
    parcel_yaw:FloatProperty(name='월드 Z 회전 (도)',default=0)
    parcel_polygon:StringProperty(name='월드 XY 배열',default='[[-6,-6],[6,-6],[4,6],[-6,6]]')
    parcel_index:IntProperty(name='필지 점 번호 (1부터)',default=1,min=1,max=128,update=parcel_point_changed)
    parcel_position:FloatVectorProperty(name='필지 점 월드 XY (m)',size=2)
    region_selection_id:StringProperty(default='',options={'HIDDEN'})
    neighbor_selection_id:StringProperty(default='',options={'HIDDEN'})
    region:EnumProperty(name='편집 구역',items=region_items,get=region_get,set=region_set,update=region_point_changed)
    region_neighbor:EnumProperty(name='스냅 대상 구역',items=region_items,get=neighbor_get,set=neighbor_set)
    region_index:IntProperty(name='경계 점 번호 (1부터)',default=1,min=1,max=128,update=region_point_changed)
    region_position:FloatVectorProperty(name='점의 월드 XY (m)',size=2)
    region_operation:EnumProperty(name='구역 작업',items=[('MOVE','점 이동','공유 점도 함께 이동'),('ADD','점 추가','선택 점 다음에 삽입'),('DELETE','점 삭제','공유 점도 함께 삭제'),('SNAP','공유 스냅','지정한 이웃의 가장 가까운 점·선분에 연결'),('CREATE','새 구역 작성','명시한 기존 지면의 빈 영역에 생성'),('UNLINK','공유 관계에서 점 분리','명시한 관계 하나에서 선택 점만 분리 · 좌표와 나머지 관계 유지')])
    region_create_ground_id:StringProperty(default='NONE',options={'HIDDEN'})
    region_create_ground:EnumProperty(name='새 구역의 기존 지면',items=region_ground_items,get=region_ground_get,set=region_ground_set)
    region_create_name:StringProperty(name='새 구역 이름',default='새 구역')
    region_create_shape:EnumProperty(name='새 경계',items=[('RECTANGLE','사각형','월드 XY 사각형'),('POLYGON','단순 다각형','월드 XY 점 3–128개')])
    region_create_center:FloatVectorProperty(name='중심 월드 XY (m)',size=2)
    region_create_width:FloatProperty(name='구역 폭 (m)',default=10,min=.01,max=500)
    region_create_depth:FloatProperty(name='구역 깊이 (m)',default=10,min=.01,max=500)
    region_create_yaw:FloatProperty(name='구역 회전 (도)',default=0,min=-180,max=180)
    region_create_polygon:StringProperty(name='월드 XY 점 목록',default='[[0,0],[10,0],[10,10],[0,10]]',maxlen=20000)
    region_junction_id:StringProperty(default='NONE',options={'HIDDEN'})
    region_junction:EnumProperty(name='분리할 공유 관계',items=region_junction_items,get=region_junction_get,set=region_junction_set)
    region_tolerance:FloatProperty(name='스냅 거리 (m)',default=.5,min=.001,max=10)
    region_neighbors:BoolProperty(name='이웃 구역도 함께 편집 허용',default=False)
    village_selection_id: StringProperty(default='',options={'HIDDEN'})
    village: EnumProperty(name='편집 범위',items=village_items,get=village_get,set=village_set)
    start: EnumProperty(name='시작 방식',items=start_items)
    size: FloatProperty(name='구역 크기 (m)', default=100, min=32, max=500)
    seed: IntProperty(name='환경 시드', default=42, min=0)
    expression: EnumProperty(name='표현',items=[('ANIME','애니메이션풍','잎 묶음 카드와 큰 바위 면'),('REALISTIC','사실적 표현','분기·개별 잎 메시와 세부 암석')])
    vegetation: BoolProperty(name='식생 포함', default=True)
    roads: BoolProperty(name='도로·보도 포함', default=True)
    buildings: BoolProperty(name='건물 3채 포함', default=True)
    starter_0: StringProperty(default='builtin:showa_house')
    starter_1: StringProperty(default='builtin:seoul_house')
    starter_2: StringProperty(default='builtin:concrete_apartment')
    starter_slot: IntProperty(default=0,min=0,max=2,options={'SKIP_SAVE'})
    ground: PointerProperty(name='사용자가 지정한 지면', type=bpy.types.Object, poll=ground_poll,update=ground_changed)
    ground_requested: BoolProperty(default=False,options={'HIDDEN'})
    village_ground_mode: EnumProperty(name='마을 지면 방식',items=[
        ('SELF','자체 지형 추가','기존 동작 · 다른 지면과 겹치지 않는 자체 지형'),
        ('LINK','지정한 기존 지면에 연결','원본 지면·보호 높이·로컬 식생을 변경하지 않음'),
        ('APPLY_TERRAIN','편집 가능한 기존 지형에 적용','지정한 환경 소유 지면을 실제 변형하고 주변 경계를 연결 · 보호 높이·저장 식생 유지')],default='SELF')
    terrain_blend: FloatProperty(name='주변 지형 연결 폭 (m)',default=4.,min=.5,max=100.)
    radius: FloatProperty(name='브러시 반경 (m)', default=10, min=.5, max=100)
    amount: FloatProperty(name='높이 변화 (m)', default=1, min=-20, max=20)
    road_width: FloatProperty(name='도로 폭 (m)', default=6, min=2, max=30)
    density: FloatProperty(name='식생 밀도 (개/m²)', default=.035, min=0, max=.25)
    message: StringProperty(name='환경 상태')
    busy: BoolProperty(default=False, options={'SKIP_SAVE'})
    layout_details: BoolProperty(name='후보 위치·ID 상세',default=False,options={'SKIP_SAVE'})

from building_creator.blender.property_groups.vegetation import PROPERTIES as vegetation_properties
BCEnvironmentSettings.__annotations__.update(vegetation_properties)
from building_creator.blender.property_groups.road_junctions import PROPERTIES as junction_properties
BCEnvironmentSettings.__annotations__.update(junction_properties)
from building_creator.blender.property_groups.roads import PROPERTIES as road_properties
BCEnvironmentSettings.__annotations__.update(road_properties)

from building_creator.blender.property_groups.fences import PROPERTIES as fence_properties
BCEnvironmentSettings.__annotations__.update(fence_properties)

from building_creator.blender.property_groups.parcel_movement import PROPERTIES as movement_properties
BCEnvironmentSettings.__annotations__.update(movement_properties)
from building_creator.blender.property_groups.yards import PROPERTIES as yard_properties
BCEnvironmentSettings.__annotations__.update(yard_properties)
from building_creator.blender.property_groups.facilities import PROPERTIES as facility_properties
BCEnvironmentSettings.__annotations__.update(facility_properties)

from building_creator.blender.property_groups.road_crossings import PROPERTIES as crossing_properties
BCEnvironmentSettings.__annotations__.update(crossing_properties)
from building_creator.blender.property_groups.utility_connections import PROPERTIES as utility_properties
BCEnvironmentSettings.__annotations__.update(utility_properties)
from building_creator.blender.property_groups.water_network import PROPERTIES as water_properties
BCEnvironmentSettings.__annotations__.update(water_properties)
from building_creator.blender.property_groups.bridges import PROPERTIES as bridge_properties
BCEnvironmentSettings.__annotations__.update(bridge_properties)
from building_creator.blender.property_groups.connection_hubs import PROPERTIES as hub_properties
BCEnvironmentSettings.__annotations__.update(hub_properties)
from building_creator.blender.property_groups.coasts import PROPERTIES as coast_properties
BCEnvironmentSettings.__annotations__.update(coast_properties)

from building_creator.blender.property_groups.cultivation import PROPERTIES as cultivation_properties
BCEnvironmentSettings.__annotations__.update(cultivation_properties)
from building_creator.blender.property_groups.green import PROPERTIES as green_properties
BCEnvironmentSettings.__annotations__.update(green_properties)
from building_creator.generators.countryside import TREE_SPACING_DEFAULT
BCEnvironmentSettings.__annotations__['countryside_tree_spacing']=bpy.props.FloatProperty(name='새 시골 수목 띠 간격 (m)',default=TREE_SPACING_DEFAULT,precision=2)
BCEnvironmentSettings.__annotations__['industrial_factory_offset']=bpy.props.FloatProperty(name='새 공장 전면 추가 이격 (m)',default=0.,precision=2)

BCEnvironmentSettings.__annotations__['industrial_custom_plot_gap']=bpy.props.BoolProperty(name='새 공단 필지 간격 지정', default=False)
BCEnvironmentSettings.__annotations__['industrial_plot_gap']=bpy.props.FloatProperty(name='두 필지 경계 사이 거리 (m)', default=24., precision=2)

BCEnvironmentSettings.__annotations__['commercial_street_width']=bpy.props.FloatProperty(name='주도로 차도 폭 (m)', default=6., precision=2)
BCEnvironmentSettings.__annotations__['commercial_custom_shop_spacing']=bpy.props.BoolProperty(name='상가 중심 간격 지정', default=False)
BCEnvironmentSettings.__annotations__['commercial_shop_spacing']=bpy.props.FloatProperty(name='같은 쪽 상가 중심 간격 (m)', default=64., precision=2)
BCEnvironmentSettings.__annotations__['commercial_fixture_spacing']=bpy.props.FloatProperty(name='자판기와 인접 벤치·통 간격 (m)', default=22., precision=2)
