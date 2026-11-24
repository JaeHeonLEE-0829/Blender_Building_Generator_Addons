"""Focused native ownership checks run with an actual leased render window."""
import bpy
from building_creator.blender import compositor_runtime as flow,compositor_viewer as viewer


def verify_window_links(source,result,original_window):
    manager=bpy.context.window_manager;root=result.compositing_node_group
    assert manager in viewer.authorized_users(result)
    own_count=manager.user_of_id(result);assert own_count>=1
    checks={}
    def blocked():
        try:flow.verify_render(source)
        except ValueError:return
        raise AssertionError('Authored or foreign result reference was accepted')
    manager['bc_native_viewer_validation']={'held':result}
    try:
        assert manager.user_of_id(result)==own_count+1
        blocked();assert manager['bc_native_viewer_validation']['held']==result
        checks['extra_nested_custom_ID_blocked']=True
    finally:del manager['bc_native_viewer_validation']
    bpy.types.WindowManager.bc_native_viewer_validation=bpy.props.PointerProperty(type=bpy.types.Scene)
    try:
        manager.bc_native_viewer_validation=result
        assert manager.user_of_id(result)==own_count+1
        blocked();assert manager.bc_native_viewer_validation==result
        checks['extra_registered_RNA_ID_blocked']=True
    finally:
        manager.bc_native_viewer_validation=None;del bpy.types.WindowManager.bc_native_viewer_validation
    manager['bc_native_viewer_root_validation']=root
    try:blocked();assert manager['bc_native_viewer_root_validation']==root;checks['extra_root_user_blocked']=True
    finally:del manager['bc_native_viewer_root_validation']
    old_scene=original_window.scene;old_layer=original_window.view_layer;windows={w.as_pointer() for w in manager.windows}
    try:
        original_window.scene=result;assert manager.user_of_id(result)==own_count+1
        blocked();viewer.close_owned(source)
        assert {w.as_pointer() for w in manager.windows}==windows and original_window.scene==result
        checks['unregistered_regular_window_preserved_and_blocked']=True
    finally:original_window.scene=old_scene;original_window.view_layer=old_layer
    exposure=result.view_settings.exposure
    try:
        result.view_settings.exposure+=.000001;blocked();checks['silent_float32_output_edit_blocked']=True
    finally:result.view_settings.exposure=exposure
    original=viewer._native_render
    def fail(result):raise RuntimeError('Injected native render invocation failure')
    try:
        viewer._native_render=fail
        with bpy.context.temp_override(window=original_window):
            try:viewer.invoke(bpy.context,source,result)
            except RuntimeError as exc:assert 'Injected native' in str(exc)
            else:raise AssertionError('Injected renderer failure accepted')
        assert original_window.scene==old_scene and original_window.view_layer==old_layer
        assert {w.as_pointer() for w in manager.windows}==windows
        checks['invoke_failure_window_scene_layer_exact']=True
    finally:viewer._native_render=original
    flow.verify_render(source);assert manager.user_of_id(result)==own_count and manager in viewer.authorized_users(result)
    return {'passed':True,'actual_WindowManager_user_count':own_count,'checks':checks}
