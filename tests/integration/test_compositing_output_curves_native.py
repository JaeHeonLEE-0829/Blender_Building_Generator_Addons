"""Native output curve copies and exact copy-on-write transaction rollback."""
from copy import deepcopy
from pathlib import Path
import json,os,unittest
import bpy
from building_creator.blender import compositor_output as output,compositor_prepared
from building_creator.blender.compositor_color_curves import capture
from building_creator.blender.observation import semantic_values
from building_creator.core.values import new_id


def curved(scene):
    view=scene.view_settings;view.use_curve_mapping=True;mapping=view.curve_mapping
    mapping.use_clip=False;mapping.clip_min_x=-.25;mapping.clip_min_y=-.125;mapping.clip_max_x=1.25;mapping.clip_max_y=1.5
    mapping.black_level=(.01,.02,.03);mapping.white_level=(.9,.95,1.);mapping.tone='FILMLIKE'
    mapping.curves[0].points.new(.25,.45).handle_type='VECTOR';mapping.curves[3].points.new(.6,.8);mapping.update()
    return output.color_settings(scene)


class OutputCurvesNative(unittest.TestCase):
    def test_exact_independent_native_curves_hidden_state_and_legacy_record(self):
        scenes=[bpy.data.scenes.new('Output native curves '+str(i)) for i in range(3)]
        try:
            source,target,legacy=scenes;doc_before=dict(source.items());record=curved(source);original=deepcopy(record)
            self.assertEqual(2,record['version']);output.write_colors(target,record);self.assertEqual(record,output.color_settings(target));self.assertNotEqual(source.view_settings.curve_mapping.as_pointer(),target.view_settings.curve_mapping.as_pointer())
            point=target.view_settings.curve_mapping.curves[3].points[1];point.location.y+=.000001;target.view_settings.curve_mapping.update()
            with self.assertRaises(ValueError):output.verify_colors(target,record)
            self.assertEqual(original,output.color_settings(source));source.view_settings.use_curve_mapping=False;hidden=output.color_settings(source);self.assertEqual(2,hidden['version']);output.write_colors(target,hidden);self.assertEqual(hidden,output.color_settings(target));self.assertFalse(target.view_settings.use_curve_mapping)
            old=output.color_settings(legacy);self.assertEqual(1,old['version']);output.write_colors(legacy,old);self.assertIsNone(legacy.view_settings.curve_mapping);self.assertEqual(doc_before,dict(source.items()))
        finally:
            for scene in scenes:bpy.data.scenes.remove(scene)

    def test_unknown_or_invalid_curve_data_is_blocked_before_native_allocation(self):
        source=bpy.data.scenes.new('Curve invalid source');target=bpy.data.scenes.new('Curve invalid target')
        try:
            record=curved(source);before=output.color_settings(target)
            for mutation in (lambda r:r['curves'].update(future=1),lambda r:r['curves']['properties'].update(future=1),lambda r:r['curves']['curves'][0]['points'].append([[.7,float('nan')],'AUTO']),lambda r:r['curves']['curves'][0]['points'].__setitem__(0,[[0.,0.],'UNKNOWN_HANDLE'])):
                bad=deepcopy(record);mutation(bad)
                with self.assertRaises(ValueError):output.write_colors(target,bad)
                self.assertEqual(before,output.color_settings(target));self.assertIsNone(target.view_settings.curve_mapping)
        finally:bpy.data.scenes.remove(target);bpy.data.scenes.remove(source)

    def test_existing_result_curve_allocation_failure_cancel_and_save_are_copy_on_write(self):
        import building_creator
        building_creator.register()
        from test_asset_sources import _ids
        from building_creator.blender.adapters.scene_look import load_look,SceneLookAdapter
        from building_creator.blender.look_runtime import PreviewAdapter
        from building_creator.core.compositor_sequence import frame_config
        from building_creator.core.contracts.generation import PlanDiffService
        from building_creator.application.services.transaction import BuildingTransaction
        from building_creator.application.services.diagnostics import Diagnostics
        initial=_ids();folder=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);source=folder.parent/'ui-sequence-254/Compositing.blend'
        with bpy.data.libraries.load(str(source),link=False) as (available,target):target.scenes=[n for n in available.scenes if n=='Static separated VFX fixture']
        sc=target.scenes[0];bpy.context.window.scene=sc;old=load_look(sc);raw=old.dumps();prior=output.target(sc);self.assertIsNone(prior.view_settings.curve_mapping);colors=curved(sc);config=deepcopy(old.data['compositing']);sources={}
        try:
            for row in config['sequence']['frames']:
                fixed=frame_config(old.data['compositing'],row['frame']);root,ref=compositor_prepared.freeze(sc,None,fixed['inputs'],[],tree_id=new_id('ctail'),output_color=colors);sources[row['frame']]=root;row['prepared_tail']=ref
            doc=old.composite(config,lighting_active=False);before=set(_ids())
            def adapter(cls):
                a=cls(sc);a.compositor.selected_source=sc['bc_compositor_vfx_collection'];a.compositor.selected_frames=sources;return a
            def execute(a):
                diag=Diagnostics();return BuildingTransaction(a,diag).execute(doc,old.plan(),doc.plan(),PlanDiffService().diff(old.plan(),doc.plan()),diag.operation())
            class FailPersist(SceneLookAdapter):
                def persist(self,document,plan):super().persist(document,plan);raise RuntimeError('injected curve persist')
            with self.assertRaisesRegex(Exception,'injected curve'):execute(adapter(FailPersist))
            self.assertIs(prior,output.target(sc));self.assertIsNone(prior.view_settings.curve_mapping);self.assertEqual(raw,load_look(sc).dumps());self.assertEqual(before,set(_ids()))
            preview=adapter(PreviewAdapter);execute(preview);self.assertIsNot(prior,output.target(sc));self.assertIsNone(prior.view_settings.curve_mapping);output.verify_colors(output.target(sc),colors);preview.restore(preview.saved,None)
            self.assertIs(prior,output.target(sc));self.assertIsNone(prior.view_settings.curve_mapping);self.assertEqual(before,set(_ids()));self.assertEqual(raw,load_look(sc).dumps())
            execute(adapter(SceneLookAdapter));output.verify_colors(output.target(sc),colors);self.assertEqual(colors,output.color_settings(sc));self.assertEqual(doc.dumps(),load_look(sc).dumps())
            copied=output.target(sc).copy()
            try:
                self.assertNotEqual(copied.view_settings.curve_mapping.as_pointer(),output.target(sc).view_settings.curve_mapping.as_pointer());copied.view_settings.curve_mapping.curves[0].points[1].location.y+=.1;copied.view_settings.curve_mapping.update();output.verify_colors(output.target(sc),colors)
            finally:bpy.data.scenes.remove(copied)
            from building_creator.blender.look_runtime import desired
            with self.assertRaisesRegex(ValueError,'복원한 뒤'):desired(sc)
            point=output.target(sc).view_settings.curve_mapping.curves[3].points[1];point.location.y+=.000001;output.target(sc).view_settings.curve_mapping.update()
            with self.assertRaises(ValueError):SceneLookAdapter(sc).bindings(doc.building_id)
            output.write_colors(output.target(sc),colors)
            for layer in sc.view_layers:layer.update()
            bpy.ops.wm.save_as_mainfile(filepath=str(folder/'Curve-output.blend'))
            (folder/'curve-transaction.json').write_text(json.dumps({'passed':True,'native_copy_independent':True,'persist_failure_and_cancel_restore_same_original_scene_and_None_mapping':True,'raw_and_all_IDs_exact':True,'source_curve_exact':True,'saved_file':str(folder/'Curve-output.blend'),'color':colors,'raw':doc.dumps(),'plan':doc.plan().manifest()},ensure_ascii=False,indent=2),encoding='utf8')
        finally:
            bpy.context.window.scene=next(s for s in bpy.data.scenes if s.as_pointer() in initial);added=[v for k,v in _ids().items() if k not in initial]
            if added:bpy.data.batch_remove(added)
