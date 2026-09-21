import json
import bpy
from bpy.props import StringProperty,EnumProperty
from building_creator.blender.adapters.assets import capture_asset


class BC_OT_register_asset(bpy.types.Operator):
    bl_idname='building_creator.register_asset'
    bl_label='Register asset / 에셋 등록'
    bl_options={'REGISTER','UNDO'}
    semantic: StringProperty(default='FIXTURE.CUSTOM')
    asset_type: EnumProperty(items=[(s,s,'') for s in ('STATIC_ASSET','PARAMETRIC_ASSET','COMPOUND_ASSET')])
    anchors: StringProperty(default='[]')
    ports: StringProperty(default='[]')
    clearances: StringProperty(default='[]')
    compatibility: StringProperty(default='{"building_types":[],"architectural_styles":[],"regions":[],"eras":[],"hosts":[],"render_styles":[],"required_capabilities":[]}')
    lod: StringProperty(default='{}')
    asset_id: StringProperty(name='Existing asset ID / 기존 에셋 ID',default='')
    version: StringProperty(name='Version / 버전',default='1.0.0')
    thumbnail_profile: EnumProperty(items=[(s,s,'') for s in ('PROP_3Q','WINDOW_FRONT','PROFILE_SIDE','MATERIAL_SPHERE')])

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(self,width=600)

    def draw(self,context):
        for key in ('asset_type','semantic','anchors','ports','clearances','compatibility','lod','asset_id','version','thumbnail_profile'):
            self.layout.prop(self,key)
        self.layout.label(text='Source geometry is copied / 원본 형상은 복사됩니다')

    def execute(self,context):
        try:
            asset=capture_asset(context.active_object,self.semantic,self.asset_type,
                                json.loads(self.anchors),json.loads(self.ports),json.loads(self.clearances),thumbnail=True,
                                compatibility=json.loads(self.compatibility),lod=json.loads(self.lod) or None,
                                asset_id=self.asset_id or None,version=self.version,thumbnail_profile=self.thumbnail_profile)
            context.window_manager.clipboard=asset.to_dict()['asset_id']
            self.report({'INFO'},'Asset ID copied / 에셋 ID 복사됨')
        except (ValueError,TypeError,RuntimeError) as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}
        return {'FINISHED'}
