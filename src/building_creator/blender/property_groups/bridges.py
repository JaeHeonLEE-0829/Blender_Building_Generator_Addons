"""Explicit UI choices over existing bridge, road and water identities."""
import bpy
from bpy.props import StringProperty,EnumProperty,FloatProperty,FloatVectorProperty,BoolProperty,CollectionProperty

_strings={}


class BCBridgeWaterChoice(bpy.types.PropertyGroup):
    identity:StringProperty(options={'HIDDEN'})
    title:StringProperty(options={'HIDDEN'})
    selected:BoolProperty(name='교량이 통과할 수계 선택',default=False)


def items(s,category):
    from building_creator.blender.adapters.environment import load_environment
    env=load_environment(s.id_data);result=[('NONE','명시적으로 선택','기존 ID를 명시적으로 선택하세요')]
    if env:
        for identity,record in sorted(env.data.get(category,{}).items()):
            if record.get('region_id')!=s.region:continue
            p=record['points'][0];q=record['points'][-1];label=KIND_LABELS.get(record.get('kind'),'보행교') if category=='bridges' else '도로'
            label+=' ('+', '.join(format(v,'.1f') for v in p[:2])+') → ('+', '.join(format(v,'.1f') for v in q[:2])+') · '+identity[-6:]
            result.append((identity,label,identity))
    return [_strings.setdefault(row,row) for row in result]


def selector(field,category,label):
    def get(s):return next((i for i,row in enumerate(items(s,category)) if row[0]==getattr(s,field)),0)
    def set(s,i):setattr(s,field,items(s,category)[i][0])
    return EnumProperty(name=label,items=lambda s,c:items(s,category),get=get,set=set)


KIND_LABELS={'PEDESTRIAN':'보행교','VEHICLE':'차량교','ROAD':'도로교'}


PROPERTIES={
    # The next bridge to place. Kept apart from the bridge_* fields, which edit the selected bridge.
    'bridge_draw_kind':EnumProperty(name='새로 놓을 다리 종류',items=[('PEDESTRIAN','보행교','사람이 걷는 다리. 계단 없이 어디든 놓습니다'),('VEHICLE','차량교','차가 다니는 다리(연도교·연륙교). 아스팔트 상판·차선·방호벽, 완만한 경사')],default='PEDESTRIAN'),
    'bridge_draw_width':FloatProperty(name='보행교 폭 (m)',default=2.4,min=1.2,max=16.),
    'bridge_draw_vehicle_width':FloatProperty(name='차량교 차도 폭 (m)',default=6.,min=3.,max=16.),
    'bridge_draw_vehicle_sidewalk':FloatProperty(name='차량교 양쪽 보도 폭 (m)',default=1.,min=0.,max=3.),
    # What the last kind change did (or why it could not), shown under the button until the next one.
    'bridge_convert_note':StringProperty(options={'HIDDEN','SKIP_SAVE'}),
    'bridge_action':EnumProperty(name='교량 작업',items=[('CREATE','교량 추가','지형을 평탄화하지 않고 새 교량 생성'),('EDIT','기존 교량 편집','경로·상판·폭·교각·난간·진입 편집'),('REMOVE','교량 삭제','잠금·미지 참조·부착물 보존'),('RESET_FOUNDATIONS','기초 재설정','현재 실제 하상·지면과 명시적 매입 깊이로 재설정'),('LOCK','교량 잠금','기존 형상·참조 보호'),('UNLOCK','교량 잠금 해제','선택한 자기 잠금만 해제')]),
    'bridge_id':StringProperty(options={'HIDDEN'}),'bridge':selector('bridge_id','bridges','기존 교량'),
    'bridge_kind':EnumProperty(name='교량 종류',items=[('PEDESTRIAN','보행교','두 명시적 지면 진입점'),('VEHICLE','차량교','두 명시적 진입점 사이의 차도 상판(연도교·연륙교)'),('ROAD','도로교','같은 구역의 정렬된 두 기존 도로 끝점')]),
    'bridge_start':FloatVectorProperty(name='시작 진입 월드 XYZ',size=3,subtype='TRANSLATION'),'bridge_end':FloatVectorProperty(name='끝 진입 월드 XYZ',size=3,subtype='TRANSLATION'),
    'bridge_road_a_id':StringProperty(options={'HIDDEN'}),'bridge_road_b_id':StringProperty(options={'HIDDEN'}),
    'bridge_road_a':selector('bridge_road_a_id','roads','시작 도로'),'bridge_road_b':selector('bridge_road_b_id','roads','끝 도로'),
    'bridge_road_a_end':EnumProperty(name='시작 도로 끝점',items=[('START','도로 시작점','기존 첫 점 ID'),('END','도로 끝점','기존 마지막 점 ID')]),
    'bridge_road_b_end':EnumProperty(name='끝 도로 끝점',items=[('START','도로 시작점','기존 첫 점 ID'),('END','도로 끝점','기존 마지막 점 ID')]),
    'bridge_waters':CollectionProperty(type=BCBridgeWaterChoice),
    'bridge_width':FloatProperty(name='차도/통과 폭 (m)',default=2.,min=1.,max=16.),'bridge_sidewalk':FloatProperty(name='양쪽 보도 폭 (m)',default=0.,min=0.,max=3.),
    'bridge_deck_height':FloatProperty(name='상판 월드 높이 (m)',default=7.6,min=-10000,max=10000),'bridge_deck_thickness':FloatProperty(name='상판 두께 (m)',default=.4,min=.2,max=2.),
    'bridge_approach_length':FloatProperty(name='양 끝 진입 길이 (m)',default=8.,min=1.,max=30.),'bridge_pier_spacing':FloatProperty(name='교각 간격 (m)',default=6.,min=2.,max=20.),'bridge_pier_size':FloatProperty(name='교각 굵기 (m)',default=.5,min=.2,max=2.),
    'bridge_rail_height':FloatProperty(name='난간 높이 (m)',default=1.1,min=.9,max=1.5),'bridge_foundation_embed':FloatProperty(name='기초 재설정 매입 (m)',default=.75,min=.3,max=10.),
    'bridge_water_clearance':FloatProperty(name='수면 위 하부 여유 (m)',default=.5,min=.2,max=20.),'bridge_wave_allowance':FloatProperty(name='수면 변위 예비 (m)',default=.2,min=0.,max=5.),'bridge_channel_clearance':FloatProperty(name='유지할 수로 폭 (m)',default=1.,min=.25,max=20.),
    'bridge_reset':BoolProperty(name='기초 위치·매입도 명시적으로 재설정',default=False),'bridge_coedit_roads':BoolProperty(name='선택한 양 끝 도로 폭·보도도 공동 편집',default=False),'bridge_details':BoolProperty(name='영향 ID·변경 범위',default=False,options={'SKIP_SAVE'}),
    'bridge_show_waters':BoolProperty(name='수계 선택 목록 펼치기',default=True,options={'SKIP_SAVE'}),'bridge_dimensions':BoolProperty(name='상판 두께·교각·난간 세부 치수',default=False,options={'SKIP_SAVE'}),'bridge_clearances':BoolProperty(name='수면·수로 여유와 매입 깊이',default=False,options={'SKIP_SAVE'}),
}
CLASSES=(BCBridgeWaterChoice,)
