import bpy
from bpy.props import StringProperty,FloatProperty,BoolProperty,EnumProperty,PointerProperty
from building_creator.blender.city_catalog import enum_items


def ground_poll(self,obj):
    return obj.type=='MESH' and not obj.get('bc_building_id') and not obj.get('bc_city_placement_id')


class BCCitySettings(bpy.types.PropertyGroup):
    catalog: EnumProperty(name='건물 목록 / Building catalog',items=enum_items)
    grid: FloatProperty(name='격자 간격 (m)',default=1,min=0,max=100)
    align: BoolProperty(name='인접 건물 정렬',default=True)
    align_distance: FloatProperty(name='정렬 거리 (m)',default=.75,min=0,max=10)
    clearance: FloatProperty(name='배치 여유 공간 (m)',default=.5,min=0,max=30)
    rotation_step: FloatProperty(name='회전 간격 (°)',default=15,min=1,max=90)
    plane_z: FloatProperty(name='배치 평면 높이 (m)',default=0)
    ground: PointerProperty(name='배치 지면',type=bpy.types.Object,poll=ground_poll)
    follow_terrain: BoolProperty(name='이동할 때 지형을 따라 높이 변경',default=False,
        description='끄면 확정된 건물 대지 높이를 유지합니다. 켜면 선택한 건물만 다시 접지합니다')
    block_overlap: BoolProperty(name='겹치는 위치 배치 막기',default=True)
    message: StringProperty(name='상태')
    active: BoolProperty(default=False,options={'SKIP_SAVE'})
    edit_scope: EnumProperty(name='수정 범위',items=[
        ('ONE','이 건물만 변경','설계를 분리하여 편집합니다'),
        ('ALL','같은 설계 전체 변경','공유 원본을 편집합니다')],default='ONE')
    editing_placement: StringProperty(options={'SKIP_SAVE'})
