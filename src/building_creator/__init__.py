"""Universal non-destructive building authoring for Blender 5.2 LTS."""
bl_info={'name':'Building Creator','author':'Building Creator contributors','version':(0,9,1),
         'blender':(5,2,0),'location':'View3D > Sidebar > Building Creator',
         'description':'Universal Blueprint-based building authoring','category':'Add Mesh'}

if '_registered' in locals():
    import sys as _sys
    if _registered:
        try:
            unregister()
        except Exception:
            _registered.clear()
    for _mod_key in [k for k in list(_sys.modules) if k.startswith('building_creator.')]:
        _sys.modules.pop(_mod_key, None)

_registered=[]


def register():
    import bpy
    from building_creator.blender.property_groups.settings import BCSettings
    from building_creator.blender.cache_runtime import CLASSES as cache_classes
    from building_creator.blender.property_groups.city import BCCitySettings
    from building_creator.blender.property_groups.environment import BCEnvironmentSettings
    from building_creator.blender.property_groups.parcel_layout import CLASSES as layout_property_classes
    from building_creator.operators.parcel_layout import CLASSES as layout_classes
    from building_creator.ui.panels.parcel_layout import BC_PT_parcel_layout
    from building_creator.operators.environment import CLASSES as environment_classes
    from building_creator.operators.environment_brush import CLASSES as brush_classes
    from building_creator.operators.vegetation import CLASSES as vegetation_classes
    from building_creator.operators.vegetation_brush import CLASSES as vegetation_brush_classes
    from building_creator.ui.panels.vegetation import BC_PT_vegetation
    from building_creator.operators.parcel_movement import CLASSES as movement_classes
    from building_creator.ui.panels.parcel_movement import BC_PT_parcel_movement
    from building_creator.operators.fences import CLASSES as fence_classes
    from building_creator.ui.panels.fences import BC_PT_fences
    from building_creator.operators.road_junctions import CLASSES as junction_classes
    from building_creator.ui.panels.road_junctions import BC_PT_road_junctions
    from building_creator.operators.roads import CLASSES as road_classes
    from building_creator.ui.panels.roads import BC_PT_roads
    from building_creator.operators.village import CLASSES as village_classes
    from building_creator.operators.ground import CLASSES as ground_classes
    from building_creator.operators.regions import CLASSES as region_classes
    from building_creator.ui.panels.regions import BC_PT_regions
    from building_creator.operators.yards import CLASSES as yard_classes
    from building_creator.ui.panels.yards import BC_PT_yards
    from building_creator.operators.road_crossings import CLASSES as crossing_classes
    from building_creator.ui.panels.road_crossings import BC_PT_road_crossings
    from building_creator.operators.water_network import CLASSES as water_classes
    from building_creator.ui.panels.water_network import BC_PT_water_network
    from building_creator.operators.coasts import CLASSES as coast_classes
    from building_creator.ui.panels.coasts import BC_PT_coasts
    from building_creator.operators.cultivation import CLASSES as cultivation_classes
    from building_creator.ui.panels.cultivation import BC_PT_cultivation
    from building_creator.blender.property_groups.bridges import CLASSES as bridge_property_classes
    from building_creator.operators.bridges import CLASSES as bridge_classes
    from building_creator.ui.panels.bridges import BC_PT_bridges
    from building_creator.operators.facilities import CLASSES as facility_classes
    from building_creator.ui.panels.facilities import BC_PT_facilities
    from building_creator.operators.utility_connections import CLASSES as utility_classes
    from building_creator.ui.panels.utility_connections import BC_PT_utility_connections
    from building_creator.ui.panels.parcels import BC_PT_parcels
    from building_creator.operators.parcels import CLASSES as parcel_classes
    from building_creator.operators.scene_look import CLASSES as look_classes
    from building_creator.ui.panels.environment import BC_PT_environment
    from building_creator.ui.panels.scene_look import BC_PT_scene_look
    from building_creator.blender.property_groups.compositing import CLASSES as compositor_property_classes,BCCompositorSettings
    from building_creator.operators.compositing import CLASSES as compositor_classes
    from building_creator.ui.panels.compositing import BC_PT_compositing
    from building_creator.operators.building import BC_OT_action,BC_OT_json,BC_OT_bundle,BC_OT_inspect,BC_OT_export
    from building_creator.operators.assets import BC_OT_register_asset
    from building_creator.blender.property_groups.asset_inspection import BCAssetInspectionSettings
    from building_creator.operators.asset_inspection import BC_OT_asset_inspection
    from building_creator.ui.panels.asset_inspection import BC_PT_asset_inspection
    from building_creator.operators.jobs import BC_OT_generate,BC_OT_job_status,BC_OT_cancel_job
    from building_creator.operators.scene_clear import BC_OT_clear_scene
    from building_creator.ui.panels.building import BC_PT_building,BC_PT_workflow,BC_PT_diagnostics
    from building_creator.operators.design import CLASSES as design_classes
    from building_creator.operators.presets import CLASSES as preset_classes
    from building_creator.ui.panels.tasks import CLASSES as task_classes
    from building_creator.operators.city import CLASSES as city_classes,register_keymaps
    from building_creator.operators.city_jobs import CLASSES as city_job_classes
    from building_creator.ui.panels.city import BC_PT_city
    from building_creator.ui.preset_browser import CLASSES as browser_classes
    from building_creator.blender import runtime
    from building_creator.ui.gizmos import overlays
    if _registered:
        return
    classes=(*cache_classes,BCSettings,BCCitySettings,BCAssetInspectionSettings,BC_OT_asset_inspection,BC_PT_asset_inspection,*layout_property_classes,*bridge_property_classes,BCEnvironmentSettings,*layout_classes,*environment_classes,*brush_classes,*vegetation_classes,*vegetation_brush_classes,*road_classes,*junction_classes,BC_PT_road_junctions,*fence_classes,BC_PT_fences,*movement_classes,BC_PT_parcel_movement,*village_classes,*ground_classes,*region_classes,*yard_classes,BC_PT_yards,*facility_classes,BC_PT_facilities,*crossing_classes,BC_PT_road_crossings,*parcel_classes,*look_classes,BC_PT_environment,BC_PT_roads,BC_PT_vegetation,BC_PT_regions,BC_PT_parcels,BC_PT_parcel_layout,
             BC_OT_action,BC_OT_json,BC_OT_bundle,BC_OT_inspect,BC_OT_export,
             BC_OT_register_asset,BC_OT_generate,BC_OT_job_status,BC_OT_cancel_job,BC_OT_clear_scene,
             *task_classes,*design_classes,*preset_classes,*city_classes,*city_job_classes,
             *browser_classes,*utility_classes,BC_PT_utility_connections,*water_classes,BC_PT_water_network,*coast_classes,BC_PT_coasts,*cultivation_classes,BC_PT_cultivation,*bridge_classes,BC_PT_bridges,BC_PT_city,BC_PT_building,BC_PT_workflow,BC_PT_diagnostics)
    from building_creator.blender import selection_intent
    from building_creator.blender import live_apply
    from building_creator.operators.smart_fix import CLASSES as smart_fix_classes
    from building_creator.operators.quick_start import CLASSES as quick_start_classes
    from building_creator.operators.viewport_pick import CLASSES as viewport_pick_classes
    from building_creator.operators.connection_hubs import CLASSES as connection_hub_classes
    from building_creator.ui.hub.look_cards import CLASSES as hub_look_classes
    from building_creator.ui.hub.panel import CLASSES as hub_panel_classes
    from building_creator.ui.hub.legacy_gate import gate_legacy_panel
    from building_creator.ui.gizmos import hud_overlay
    hub_ui_classes=(*hub_look_classes,*hub_panel_classes)
    all_classes=(*classes,BC_PT_scene_look,*compositor_property_classes,*compositor_classes,BC_PT_compositing,
                 *selection_intent.CLASSES,*live_apply.CLASSES,*smart_fix_classes,*quick_start_classes,*viewport_pick_classes,*connection_hub_classes,*hub_ui_classes)
    try:
        for cls in all_classes:
            if (isinstance(cls,type) and issubclass(cls,bpy.types.Panel)
                    and getattr(cls,'bl_space_type','')=='VIEW_3D'
                    and getattr(cls,'bl_region_type','')=='UI'
                    and cls not in hub_ui_classes):
                gate_legacy_panel(cls)
            bpy.utils.register_class(cls); _registered.append(cls)
        bpy.types.Scene.bc_settings=bpy.props.PointerProperty(type=BCSettings)
        bpy.types.Scene.bc_asset_inspection=bpy.props.PointerProperty(type=BCAssetInspectionSettings)
        bpy.types.Scene.bc_city=bpy.props.PointerProperty(type=BCCitySettings)
        bpy.types.Scene.bc_environment=bpy.props.PointerProperty(type=BCEnvironmentSettings)
        bpy.types.WindowManager.bc_compositor_inputs=bpy.props.CollectionProperty(type=BCCompositorSettings,options={'SKIP_SAVE'})
        runtime.register()
        from building_creator.blender import display_environment
        display_environment.register()
        from building_creator.blender import asset_inspection
        asset_inspection.register()
        overlays.register()
        hud_overlay.register()
        selection_intent.register()
        live_apply.register()
        register_keymaps()
        from building_creator.ui import preset_browser
        preset_browser.register_runtime()
    except Exception:
        unregister()
        raise


def unregister():
    import bpy
    from building_creator.operators.viewport_pick import cancel_all as cancel_viewport_picks
    cancel_viewport_picks()
    from building_creator.blender import live_apply
    live_apply.unregister()
    from building_creator.blender import selection_intent
    selection_intent.unregister()
    from building_creator.ui.gizmos import hud_overlay
    hud_overlay.unregister()
    from building_creator.blender import asset_inspection
    asset_inspection.unregister()
    from building_creator.blender import display_environment
    display_environment.unregister()
    from building_creator.operators.parcel_movement import cancel_all as cancel_movements
    cancel_movements()
    from building_creator.operators.yards import cancel_all as cancel_yards
    cancel_yards()
    from building_creator.operators.village import cancel_all as cancel_villages
    cancel_villages()
    from building_creator.operators.environment import cancel_all as cancel_environment
    cancel_environment()
    from building_creator.ui import preset_browser
    preset_browser.unregister_runtime()
    from building_creator.blender.architecture_ui import clear_icons
    clear_icons()
    from building_creator.blender.environment_ui import clear as clear_environment_icons
    clear_environment_icons()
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
    from building_creator.blender import cache_runtime
    cache_runtime.shutdown()
    if hasattr(bpy.types.Scene,'bc_settings'):
        del bpy.types.Scene.bc_settings
    if hasattr(bpy.types.Scene,'bc_asset_inspection'):
        del bpy.types.Scene.bc_asset_inspection
    if hasattr(bpy.types.Scene,'bc_city'):
        del bpy.types.Scene.bc_city
    if hasattr(bpy.types.Scene,'bc_environment'):
        del bpy.types.Scene.bc_environment
    from building_creator.blender.property_groups.compositing import clear_ui
    clear_ui()
    if hasattr(bpy.types.WindowManager,'bc_compositor_inputs'):
        del bpy.types.WindowManager.bc_compositor_inputs
    for cls in reversed(_registered):
        if getattr(cls,'is_registered',True):
            bpy.utils.unregister_class(cls)
    _registered.clear()
    from building_creator.ui.hub.legacy_gate import ungate_all_legacy_panels
    ungate_all_legacy_panels()
