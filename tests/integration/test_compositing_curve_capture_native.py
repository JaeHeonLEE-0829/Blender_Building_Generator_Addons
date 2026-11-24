"""Actual separated capture and PNG comparison with native output curves."""
from pathlib import Path
import json,os,time,unittest
import bpy
from test_asset_sources import _ids
from test_compositing_capture import fixture
from test_compositing_output_curves_native import curved
from building_creator.blender import compositor_runtime as flow,compositor_output as output
from building_creator.blender.property_groups.compositing import settings
from building_creator.blender.adapters.scene_look import load_look


def png(scene,path):
    fmt=scene.render.image_settings;names=('media_type','file_format','color_depth','color_mode');before={n:getattr(fmt,n) for n in names};old=scene.render.filepath
    try:
        fmt.media_type='IMAGE';fmt.file_format='PNG';fmt.color_mode='RGBA';fmt.color_depth='16';scene.render.filepath=str(path)
        with bpy.context.temp_override(scene=scene,view_layer=scene.view_layers[0]):bpy.ops.render.render(scene=scene.name,write_still=True)
    finally:
        for name,value in before.items():setattr(fmt,name,value)
        scene.render.filepath=old


def pixels(path):
    im=bpy.data.images.load(str(path),check_existing=False)
    try:im.colorspace_settings.name='Non-Color';im.reload();return list(im.pixels)
    finally:bpy.data.images.remove(im)


class CurveCaptureNative(unittest.TestCase):
    def test_original_native_curve_png_matches_separated_result_and_cancel_is_exact(self):
        import building_creator
        building_creator.register();initial=_ids();folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);sc,vfx=fixture();bpy.context.window.scene=sc;sc.view_settings.view_transform='Standard';colors=curved(sc);png(sc,folder/'native-original-curves.png')
        s=settings(sc);s.vfx_collection=vfx;s.layer=sc.view_layers[0].name;s.isolated_output=True
        try:
            d=flow.start(sc);stop=time.monotonic()+240
            while d['job'].poll() is None:
                if time.monotonic()>stop:self.fail('Curve capture timeout')
                time.sleep(.1)
            point=sc.view_settings.curve_mapping.curves[0].points[1];saved=point.location.y;point.location.y+=.000001;sc.view_settings.curve_mapping.update()
            with self.assertRaisesRegex(ValueError,'변경'):d['job'].unchanged()
            point.location.y=saved;sc.view_settings.curve_mapping.update();d['job'].unchanged()
            flow.finish(sc);doc=flow.confirm(sc);result=output.target(sc);flow.verify_render(sc);output.verify_colors(result,colors);self.assertEqual(colors,output.color_settings(sc));self.assertEqual(4,result.compositing_node_group['bc_compositor_output_observation_version'])
            png(result,folder/'native-separated-curves.png');flow.verify_render(sc)
            original=pixels(folder/'native-original-curves.png');separated=pixels(folder/'native-separated-curves.png');self.assertEqual(len(original),len(separated));error=max(abs(a-b) for a,b in zip(original,separated));self.assertLessEqual(error,1.01/65535)
            before=set(_ids());raw=doc.dumps();pointer=result.as_pointer();s.background.ev=.25;flow.controls_preview(sc);self.assertNotEqual(pointer,output.target(sc).as_pointer());flow.cancel(sc);self.assertEqual(pointer,output.target(sc).as_pointer());self.assertEqual(before,set(_ids()));self.assertEqual(raw,load_look(sc).dumps());output.verify_colors(result,colors)
            for layer in sc.view_layers:layer.update()
            bpy.ops.wm.save_as_mainfile(filepath=str(folder/'Captured-curves.blend'))
            (folder/'capture-proof.json').write_text(json.dumps({'passed':True,'original_vs_separated_png_max_error':error,'comparison':'native16bit encoded PNG, <=one quantization step','source_curves_exact':True,'silent_float32_source_curve_edit_detected':True,'effect_preview_cancel_same_scene_and_all_IDs':True,'colors':colors,'raw':doc.dumps(),'plan':doc.plan().manifest()},ensure_ascii=False,indent=2),encoding='utf8')
        finally:
            flow.cancel(sc);bpy.context.window.scene=next(scene for scene in bpy.data.scenes if scene.as_pointer() in initial);added=[v for k,v in _ids().items() if k not in initial]
            if added:bpy.data.batch_remove(added)
