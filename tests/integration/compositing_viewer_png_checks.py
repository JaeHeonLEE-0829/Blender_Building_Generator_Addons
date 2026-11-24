"""Actual rendered PNG display and failure/edited-resource preservation."""
from array import array
from pathlib import Path
from unittest.mock import patch
import bpy,hashlib,json
from building_creator.blender import compositor_runtime as flow,compositor_viewer as viewer,compositor_viewer_png as png
from building_creator.blender.adapters.scene_look import load_look
from test_asset_sources import _ids


def prepare_checks(source,result,window,folder):
    before=set(_ids());raw=load_look(source).dumps();plan=load_look(source).plan().manifest()
    with patch.object(png,'exact',return_value=False):
        try:png.prepare(result)
        except ValueError as exc:assert '실제 설정' in str(exc)
        else:raise AssertionError('Injected post-allocation validation failure accepted')
    assert before==set(_ids()) and raw==load_look(source).dumps()
    with bpy.context.temp_override(window=window):status=bpy.ops.building_creator.compositor_controls(action='PNG_VIEW')
    from building_creator.blender.property_groups.compositing import settings
    assert status=={'FINISHED'},settings(source).message
    entry=next(e for e in viewer._windows.values() if e['source']==source and e.get('display'));record=entry['display'];image=record['image'];flow.verify_render(source)
    assert png.exact(record) and record['additional_3D_renders']==0 and bpy.context.window_manager in viewer.authorized_users(result)
    assert image.use_view_as_render is False and image.alpha_mode=='STRAIGHT' and image.colorspace_settings.name=='sRGB'
    data=bytes(image.packed_file.data);assert hashlib.sha256(data).hexdigest()==record['sha256']
    (folder/'actual-native-encoded.png').write_bytes(data)
    allocated=set(_ids());assert viewer.show_png(source) is record and allocated==set(_ids())
    image['future_user_marker']={'preserve':7}
    try:
        try:flow.verify_render(source)
        except ValueError:pass
        else:raise AssertionError('Unknown native image edit accepted')
        assert image['future_user_marker']['preserve']==7 and raw==load_look(source).dumps()
    finally:del image['future_user_marker']
    old=image.alpha_mode;image.alpha_mode='CHANNEL_PACKED'
    try:
        try:flow.verify_render(source)
        except ValueError:pass
        else:raise AssertionError('Image interpretation edit accepted')
    finally:image.alpha_mode=old
    flow.verify_render(source)
    # A separate unbound display is a controlled user-edit recovery specimen.
    # Keep it while the actual displayed PNG performs normal window rollback.
    edited=png.prepare(result);edited['image']['future_user_marker']={'preserve':17}
    edited['image'].pixels[0]+=.123;assert edited['image'].is_dirty
    pixels=array('f',[0])*len(edited['image'].pixels);edited['image'].pixels.foreach_get(pixels)
    w=entry['window'];a=w.screen.areas[0];r=next(r for r in a.regions if r.type=='WINDOW')
    with bpy.context.temp_override(window=w,area=a,region=r):bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP',iterations=2);bpy.ops.screen.screenshot(filepath=str(folder/'encoded-viewer.png'))
    assert raw==load_look(source).dumps() and plan==load_look(source).plan().manifest()
    return {'edited':edited,'pixels':pixels,'raw':raw,'plan':plan,'record':record,'checks':{'post_allocation_failure_exact_IDs':True,'packed_bytes_exact_native_PNG16':True,'no_additional_3D_render':True,'repeated_preview_no_new_IDs':True,'unknown_image_edit_blocked_and_preserved':True,'image_alpha_edit_blocked':True}}


def recovery_checks(source,state):
    record=state['edited'];image=record['image'];png.release({'source':source,'display':record})
    assert image['future_user_marker']['preserve']==17
    pairs=[(key,value) for key,value in source.items() if key.startswith('bc_compositor_recovered_display_pixels_')]
    assert len(pairs)==1
    backup=pairs[0][1];actual=array('f',[0])*len(backup.pixels);backup.pixels.foreach_get(actual)
    assert actual.tobytes()==state['pixels'].tobytes() and backup.packed_file and source['bc_compositor_recovered_display_1']==image
    assert load_look(source).dumps()==state['raw'] and load_look(source).plan().manifest()==state['plan']
    return {'original_image':image.name_full,'backup_image':backup.name_full,'actual_pixel_sha256':hashlib.sha256(actual.tobytes()).hexdigest(),'unknown_data_preserved':True,'raw_plan_exact':True,'float32_packed_recovery_exact':True}
