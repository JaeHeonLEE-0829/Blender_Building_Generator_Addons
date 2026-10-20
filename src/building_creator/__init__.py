"""Universal non-destructive building authoring for Blender 5.2 LTS."""
bl_info={'name':'Building Creator','author':'Building Creator contributors','version':(0,7,5),
         'blender':(5,2,0),'location':'View3D > Sidebar > Building Creator',
         'description':'Universal Blueprint-based building authoring','category':'Add Mesh'}

_registered=[]


def register():
    import bpy
    from building_creator.blender.property_groups.settings import BCSettings
    from building_creator.blender.property_groups.city import BCCitySettings
    from building_creator.operators.building import BC_OT_action,BC_OT_json,BC_OT_bundle,BC_OT_inspect,BC_OT_export
    from building_creator.operators.assets import BC_OT_register_asset
    from building_creator.operators.jobs import BC_OT_generate,BC_OT_job_status,BC_OT_cancel_job
    from building_creator.ui.panels.building import BC_PT_building,BC_PT_workflow,BC_PT_diagnostics
    from building_creator.operators.design import CLASSES as design_classes
    from building_creator.operators.presets import CLASSES as preset_classes
    from building_creator.ui.panels.tasks import CLASSES as task_classes
    from building_creator.operators.city import CLASSES as city_classes,register_keymaps
    from building_creator.operators.city_jobs import CLASSES as city_job_classes
    from building_creator.ui.panels.city import BC_PT_city
    from building_creator.blender import runtime
    from building_creator.ui.gizmos import overlays
    if _registered:
        return
    classes=(BCSettings,BCCitySettings,BC_OT_action,BC_OT_json,BC_OT_bundle,BC_OT_inspect,BC_OT_export,
             BC_OT_register_asset,BC_OT_generate,BC_OT_job_status,BC_OT_cancel_job,
             *task_classes,*design_classes,*preset_classes,*city_classes,*city_job_classes,
             BC_PT_city,BC_PT_building,BC_PT_workflow,BC_PT_diagnostics)
    try:
        for cls in classes:
            bpy.utils.register_class(cls); _registered.append(cls)
        bpy.types.Scene.bc_settings=bpy.props.PointerProperty(type=BCSettings)
        bpy.types.Scene.bc_city=bpy.props.PointerProperty(type=BCCitySettings)
        runtime.register()
        overlays.register()
        register_keymaps()
    except Exception:
        unregister()
        raise


def unregister():
    import bpy
    from building_creator.blender.architecture_ui import clear_icons
    clear_icons()
    from building_creator.operators.jobs import cancel_all
    from building_creator.ui.panels.tasks import cancel_history_reads
    cancel_all()
    from building_creator.operators.city import cancel_all as cancel_placement,unregister_keymaps
    from building_creator.operators.city_jobs import cancel_all as cancel_city_jobs
    cancel_placement(); cancel_city_jobs(); unregister_keymaps()
    from building_creator.operators.presets import clear_requests
    clear_requests()
    cancel_history_reads()
    from building_creator.blender import runtime
    from building_creator.ui.gizmos import overlays
    overlays.unregister()
    runtime.unregister()
    if hasattr(bpy.types.Scene,'bc_settings'):
        del bpy.types.Scene.bc_settings
    if hasattr(bpy.types.Scene,'bc_city'):
        del bpy.types.Scene.bc_city
    for cls in reversed(_registered):
        bpy.utils.unregister_class(cls)
    _registered.clear()
