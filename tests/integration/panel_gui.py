"""Isolated GUI regression for sidebar panels (never run in a user's document)."""
from pathlib import Path
import sys,json,traceback
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.property_groups.settings import synchronize
from building_creator.profiles.authoring import create_blueprint
from building_creator.ui.panels.building import BC_PT_building,BC_PT_workflow
from building_creator.operators import jobs
from building_creator.blender.adapters.scene_clear import targets
out=Path(sys.argv[sys.argv.index('--')+1]);out.mkdir(parents=True,exist_ok=True)
building_creator.register()
with runtime.MutationGuard():
    bp,_,_=runtime.service().generate(create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1}))
synchronize(bpy.context.scene.bc_settings,bp)
state={'phase':0,'passed':False}
def tick():
    try:
        window=bpy.context.window;area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
        region=next(r for r in area.regions if r.type=='WINDOW')
        if jobs.generation_running():return .2
        if state['phase']==0:
            area.spaces.active.show_region_ui=True
            ui=next(r for r in area.regions if r.type=='UI')
            with bpy.context.temp_override(window=window,area=area,region=ui):
                assert BC_PT_building.poll(bpy.context)
                assert BC_PT_workflow.poll(bpy.context)
            area.tag_redraw();state['phase']=1
        elif state['phase']==1:
            # Exact unsafe entry point from the reported crash, in an isolated process.
            region=next(r for r in area.regions if r.type=='WINDOW')
            with bpy.context.temp_override(window=window,area=area,region=region):
                assert not BC_PT_building.poll(bpy.context)
                assert not BC_PT_workflow.poll(bpy.context)
                try:state['popover_result']=list(bpy.ops.wm.call_panel(name='BC_PT_building',keep_open=True))
                except RuntimeError as exc:state['popover_result']=str(exc)
            state['phase']=2
        elif state['phase']==2:
            state['managed_before']=len(targets(bpy.context.scene))
            state['ordinary_before']=[o.name for o in bpy.context.scene.objects if o not in targets(bpy.context.scene)]
            bpy.ops.ed.undo_push(message='Before monitored reset')
            with bpy.context.temp_override(window=window,area=area,region=region):
                assert bpy.ops.building_creator.clear_scene()=={'RUNNING_MODAL'}
            state['phase']=3
        elif state['phase']==3:
            assert runtime.monitor.recent()[0]['state']=='SUCCESS'
            assert not targets(bpy.context.scene)
            state['reset_seconds']=runtime.monitor.recent()[0]['elapsed']
            assert sorted(o.name for o in bpy.context.scene.objects)==sorted(state['ordinary_before'])
            with bpy.context.temp_override(window=window,area=area,region=region):
                assert bpy.ops.ed.undo()=={'FINISHED'}
            state['phase']=4
        elif state['phase']==4:
            assert len(targets(bpy.context.scene))==state['managed_before']
            with bpy.context.temp_override(window=window,area=area,region=region):
                assert bpy.ops.ed.redo()=={'FINISHED'}
            state['phase']=5
        else:
            assert not targets(bpy.context.scene)
            state['modal_reset_native_undo_redo']=True
            state['passed']=True
            (out/'panel-gui.json').write_text(json.dumps(state,indent=2),encoding='utf8')
            bpy.ops.wm.quit_blender();return None
    except Exception:
        state['error']=traceback.format_exc()
        (out/'panel-gui.json').write_text(json.dumps(state,indent=2),encoding='utf8')
        bpy.ops.wm.quit_blender();return None
    return 2.
bpy.app.timers.register(tick,first_interval=2.)
