import bpy

class BC_OT_asset_inspection(bpy.types.Operator):
    bl_idname='building_creator.asset_inspection';bl_label='에셋 공간 검사';bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(v,v,'') for v in ('DEFAULTS','PREVIEW','CANCEL','REGISTER')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        from building_creator.blender import asset_inspection as inspection
        sc=context.scene;s=sc.bc_asset_inspection
        try:
            if self.action=='DEFAULTS':inspection.defaults(sc)
            elif self.action=='PREVIEW':inspection.preview(sc)
            elif self.action=='REGISTER':inspection.register_asset(sc)
            else:inspection.clear(sc);s.acknowledged=False;s.message='공간 검사 취소 · 원본·문서·등록 목록 유지'
            for window in context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type=='VIEW_3D':area.tag_redraw()
        except (ValueError,TypeError,RuntimeError,KeyError) as exc:
            inspection.clear(sc);s.acknowledged=False;s.message=str(exc);self.report({'WARNING'},str(exc));return {'CANCELLED'}
        return {'FINISHED'}
