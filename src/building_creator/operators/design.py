"""Design shortcuts stage UI values; explicit Apply owns the transaction."""
import bpy
from bpy.props import EnumProperty

PRESETS={
    'ENTRANCE':{'door_design':'PROFILE','entrance_canopy':True},
    'PAINTERLY':{'vegetation_style':'PAINTERLY','vegetation_layout':'STREET','vegetation':8,
                 'vegetation_scale':1.,'vegetation_variation':.24,'vegetation_palette':'CITY','vegetation_planters':True,
                 'vegetation_density':1.,'vegetation_wind':.06,'vegetation_spacing':3.5,
                 'vegetation_setback':1.5},
    'ROOF_RESIDENTIAL':{'slope':0,'roof_design':'RESIDENTIAL','roof_access':True,'roof_tank':True,
                        'roof_equipment':3,'roof_screens':False,'roof_walkway':True},
    'ROOF_SERVICE':{'slope':0,'roof_design':'SERVICE','roof_access':True,'roof_tank':True,
                   'roof_equipment':6,'roof_screens':True,'roof_walkway':True},
    'STREET':{'vegetation_style':'URBAN','vegetation_layout':'STREET','vegetation':8,
              'vegetation_scale':1.,'vegetation_variation':.18,'vegetation_palette':'CITY',
              'vegetation_spacing':3.5,'vegetation_setback':1.2},
    'GARDEN':{'vegetation_style':'URBAN','vegetation_layout':'SCATTER','vegetation':10,
              'vegetation_scale':.85,'vegetation_variation':.25,'vegetation_palette':'GARDEN',
              'vegetation_spacing':2.8,'vegetation_setback':1.5},
}


class BC_OT_design_preset(bpy.types.Operator):
    bl_idname='building_creator.design_preset'
    bl_label='Stage design preset / 디자인 설정 불러오기'
    bl_description='설정만 바꿉니다. 변경 적용 버튼으로 건물에 반영합니다 / Stages controls; Apply commits them'
    preset: EnumProperty(items=[(key,key,'') for key in PRESETS])

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        from building_creator.operators.building import authoring_scene,selected_id
        if generation_running():
            return {'CANCELLED'}
        settings=authoring_scene(context,selected_id(context)).bc_settings
        for key,value in PRESETS[self.preset].items():
            setattr(settings,key,value)
        return {'FINISHED'}


class BC_OT_design_load(bpy.types.Operator):
    bl_idname='building_creator.design_load'
    bl_label='Load selected building settings / 선택 건물 설정 불러오기'
    bl_description='선택한 건물의 저장된 값으로 편집 화면을 되돌립니다 / Replaces pending controls with the selected building values'

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        from building_creator.operators.building import authoring_scene,selected_id
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.property_groups.settings import synchronize
        if generation_running():
            return {'CANCELLED'}
        bid=selected_id(context)
        blueprint=load_blueprint(bid)
        if blueprint is None:
            return {'CANCELLED'}
        synchronize(authoring_scene(context,bid).bc_settings,blueprint)
        return {'FINISHED'}


CLASSES=(BC_OT_design_preset,BC_OT_design_load)
