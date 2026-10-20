"""Design shortcuts stage UI values; explicit Apply owns the transaction."""
import bpy
from bpy.props import EnumProperty

PRESETS={
    'SURFACE_BRICK':{'surface_version':2,'wall_texture':'BRICK','texture_width':.6,'texture_height':.24,
                     'texture_grout':.012,'texture_contrast':.75,'texture_relief':.008,'texture_variation':.28},
    'SURFACE_PLASTER':{'surface_version':2,'wall_texture':'PLASTER','texture_width':1.,'texture_height':1.,
                       'texture_contrast':.55,'texture_relief':.003,'texture_variation':.25},
    'SURFACE_CONCRETE':{'surface_version':2,'wall_texture':'CONCRETE','texture_width':1.5,'texture_height':1.5,
                        'texture_contrast':.7,'texture_relief':.004,'texture_variation':.32},
    'SURFACE_WOOD':{'surface_version':2,'wall_texture':'WOOD','texture_width':.35,'texture_height':2.,
                    'texture_contrast':.8,'texture_relief':.006,'texture_variation':.3},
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
        from building_creator.operators.city import selected
        if selected(context):
            return bpy.ops.building_creator.city_edit('INVOKE_DEFAULT',scope=context.scene.bc_city.edit_scope)
        bid=selected_id(context)
        blueprint=load_blueprint(bid)
        if blueprint is None:
            return {'CANCELLED'}
        synchronize(authoring_scene(context,bid).bc_settings,blueprint)
        return {'FINISHED'}


class BC_OT_refresh_surface_images(bpy.types.Operator):
    bl_idname='building_creator.refresh_surface_images'
    bl_label='Read changed texture files / 변경된 이미지 파일 읽기'
    bl_description='Stage a new image revision, then Apply / 새 이미지 버전을 준비합니다. 변경 적용을 눌러 반영하세요'

    def execute(self,context):
        import hashlib
        from pathlib import Path
        from building_creator.operators.jobs import generation_running
        from building_creator.operators.building import authoring_scene,selected_id
        if generation_running():
            return {'CANCELLED'}
        settings=authoring_scene(context,selected_id(context)).bc_settings
        digest=hashlib.sha256()
        try:
            for channel in ('color','roughness','normal','height'):
                path=getattr(settings,'texture_'+channel+'_image')
                if not path:
                    continue
                source=Path(bpy.path.abspath(path))
                digest.update(str(source).encode('utf-8'))
                with source.open('rb') as stream:
                    for chunk in iter(lambda:stream.read(1024*1024),b''):
                        digest.update(chunk)
        except OSError as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        settings.texture_revision=digest.hexdigest()
        return {'FINISHED'}


from building_creator.blender.architecture_ui import BC_OT_kit_face,BC_OT_kit_window

CLASSES=(BC_OT_design_preset,BC_OT_design_load,BC_OT_refresh_surface_images,BC_OT_kit_face,BC_OT_kit_window)
