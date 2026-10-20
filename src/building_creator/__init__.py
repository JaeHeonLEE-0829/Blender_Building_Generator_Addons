"""Universal non-destructive building authoring for Blender 5.2 LTS."""
bl_info={'name':'Building Creator','author':'Building Creator contributors','version':(0,7,4),
         'blender':(5,2,0),'location':'View3D > Sidebar > Building Creator',
         'description':'Universal Blueprint-based building authoring','category':'Add Mesh'}

_registered=[]


def register():
    import bpy
    from building_creator.blender.property_groups.settings import BCSettings
    from building_creator.operators.building import BC_OT_action,BC_OT_json,BC_OT_bundle,BC_OT_inspect,BC_OT_export
    from building_creator.operators.assets import BC_OT_register_asset
    from building_creator.operators.jobs import BC_OT_generate,BC_OT_job_status,BC_OT_cancel_job
    from building_creator.ui.panels.building import BC_PT_building,BC_PT_workflow,BC_PT_diagnostics
    from building_creator.operators.design import CLASSES as design_classes
    from building_creator.operators.presets import CLASSES as preset_classes
    from building_creator.ui.panels.tasks import CLASSES as task_classes
    from building_creator.blender import runtime
    from building_creator.ui.gizmos import overlays
    if _registered:
        return
    classes=(BCSettings,BC_OT_action,BC_OT_json,BC_OT_bundle,BC_OT_inspect,BC_OT_export,
             BC_OT_register_asset,BC_OT_generate,BC_OT_job_status,BC_OT_cancel_job,
             *task_classes,*design_classes,*preset_classes,BC_PT_building,BC_PT_workflow,BC_PT_diagnostics)
    try:
        for cls in classes:
            bpy.utils.register_class(cls); _registered.append(cls)
        bpy.types.Scene.bc_settings=bpy.props.PointerProperty(type=BCSettings)
        runtime.register()
        overlays.register()
    except Exception:
        unregister()
        raise


def unregister():
    import bpy
    from building_creator.operators.jobs import cancel_all
    from building_creator.ui.panels.tasks import cancel_history_reads
    cancel_all()
    from building_creator.operators.presets import clear_requests
    clear_requests()
    cancel_history_reads()
    from building_creator.blender import runtime
    from building_creator.ui.gizmos import overlays
    overlays.unregister()
    runtime.unregister()
    if hasattr(bpy.types.Scene,'bc_settings'):
        del bpy.types.Scene.bc_settings
    for cls in reversed(_registered):
        bpy.utils.unregister_class(cls)
    _registered.clear()
