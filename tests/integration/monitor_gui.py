"""Isolated interactive QA. Run Blender --factory-startup --python this script."""
from pathlib import Path
import json
import sys
import time
import traceback

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.operators import jobs
from building_creator.blender.adapters.execution import BlenderExecutionAdapter

OUTPUT=Path(sys.argv[sys.argv.index('--')+1])
OUTPUT.mkdir(parents=True,exist_ok=True)
# Blender's active category is read-only. Exercise the actual panel drawing in
# the factory startup's selected tab, without synthetic clicks or popup caching.
from building_creator.ui.panels.building import BC_PT_building,BC_PT_workflow
BC_PT_building.bl_category='Item'
BC_PT_workflow.bl_category='Item'
BC_PT_building.bl_order=-1
building_creator.register()
bpy.context.preferences.view.show_splash=False
state={'phase':'START','started':time.monotonic(),'stages':[],'gaps':[],'last_tick':time.monotonic()}
report={'passed':False}


def screenshot(name):
    bpy.ops.screen.screenshot(filepath=str(OUTPUT/name))


def tick():
    now=time.monotonic()
    state['gaps'].append(now-state['last_tick']); state['last_tick']=now
    try:
        if now-state['started']>90:
            raise AssertionError('GUI job timeout')
        if state['phase']=='START':
            bpy.context.scene.bc_settings.profile='APARTMENT'
            area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
            area.spaces.active.show_region_ui=True
            area.spaces.active.region_3d.view_location=(0,0,7)
            area.spaces.active.region_3d.view_distance=40
            state['scene']=bpy.context.scene
            before=time.monotonic()
            assert bpy.ops.building_creator.generate(new_building=True)=={'RUNNING_MODAL'}
            report['dispatch_seconds']=time.monotonic()-before
            state['phase']='GENERATE'
        elif state['phase']=='GENERATE':
            task=runtime.monitor.recent()[0]
            state['stages'].append(task['stage'])
            if task['stage']=='APPLY' and (task.get('completed') or 0)>=16 and not state.get('captured'):
                screenshot('monitor_running.png'); state['captured']=True
            if not jobs.generation_running():
                assert task['state']=='SUCCESS',task
                assert {'APPLY','RECONCILE','PERSIST'}<=set(state['stages']),state['stages']
                assert bpy.ops.building_creator.task_copy()=={'FINISHED'}
                assert task['operation_id'] in bpy.context.window_manager.clipboard
                report['first_generation']=task
                report['max_timer_gap_seconds']=max(state['gaps'])
                state['phase']='COMPLETE_CAPTURE'
                state['ready_after']=now+.25
        elif state['phase']=='COMPLETE_CAPTURE':
            if now>=state['ready_after']:
                screenshot('monitor_complete.png')
                state['tabs']=iter(('OPENINGS','ROOF','LANDSCAPE','SURFACE','FINISH'))
                state['phase']='TAB'
                state['ready_after']=now+.35
        elif state['phase']=='TAB':
            if now>=state['ready_after']:
                if state.get('capturing_tab'):
                    screenshot('ui-'+state['capturing_tab'].lower()+'.png')
                tab=next(state['tabs'],None)
                if tab:
                    state['scene'].bc_settings.design_tab=tab
                    state['capturing_tab']=tab
                    for area in bpy.context.screen.areas: area.tag_redraw()
                    state['ready_after']=now+.35
                    return .02
                task=runtime.monitor.recent()[0]
                state['before']=BlenderExecutionAdapter(state['scene']).snapshot_signature(task['building_id'])
                state['scene'].bc_settings.floors+=1
                assert bpy.ops.building_creator.generate(new_building=False)=={'RUNNING_MODAL'}
                state['phase']='CANCEL'
        elif state['phase']=='CANCEL':
            task=runtime.monitor.recent()[0]
            if task['stage']=='EVALUATE' and not state.get('cancel_requested'):
                assert bpy.ops.building_creator.task_cancel()=={'FINISHED'}
                state['cancel_requested']=True
            if not jobs.generation_running():
                assert task['state']=='CANCELLED',task
                assert BlenderExecutionAdapter(state['scene']).snapshot_signature(task['building_id'])==state['before']
                report['cancelled_job']=task
                report['passed']=True
                state['phase']='DONE'
                state['ready_after']=now+.25
        elif state['phase']=='DONE':
            if now<state['ready_after']:
                return .02
            screenshot('monitor_cancelled.png')
            (OUTPUT/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            bpy.ops.wm.quit_blender()
            return None
    except Exception:
        report['error']=traceback.format_exc()
        (OUTPUT/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(report['error'],flush=True)
        bpy.ops.wm.quit_blender()
        return None
    return .02


bpy.app.timers.register(tick,first_interval=1)
