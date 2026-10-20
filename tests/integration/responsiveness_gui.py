"""Repeatable real-event-loop measurements; run with --factory-startup --python.

Pass an output directory after --. Run the same script before and after changes.
Validation and screenshots are outside each measured operation.
"""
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
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
from building_creator.blender.preview.sandbox import clear_preview

OUTPUT=Path(sys.argv[sys.argv.index('--')+1])
OUTPUT.mkdir(parents=True,exist_ok=True)
from building_creator.ui.panels.building import BC_PT_building
BC_PT_building.bl_category='Item'
BC_PT_building.bl_order=-1
building_creator.register()
bpy.context.preferences.view.show_splash=False
scene=bpy.context.scene
scene.bc_settings.profile='APARTMENT'
operations=iter(('create','appearance','window','preview','preview_repeat','cancel_update','cancel_preview'))
state={'name':None,'started':time.monotonic(),'phase':'START'}
report={'passed':False,'blender':bpy.app.version_string,'operations':[]}


def start(name):
    bpy.context.window.scene=scene
    if name=='appearance':
        scene.bc_settings.color=(.4,.48,.56,1)
    elif name=='window':
        scene.bc_settings.window_width=1.5
    elif name in ('cancel_update','cancel_preview'):
        scene.bc_settings.floors+=1
    if name!='create':
        state['before']=BlenderExecutionAdapter(scene).snapshot_signature(scene.bc_settings.building_id)
    state.update(name=name,stages=[],gaps=[],cancelled=False,phase='RUN')
    state['previous_task']=runtime.monitor.recent()[0]['operation_id'] if runtime.monitor.recent() else None
    state['start']=state['last_tick']=time.monotonic()
    if name in ('preview','preview_repeat','cancel_preview'):
        if 'preview_mode' in jobs.BC_OT_generate.__annotations__:
            result=bpy.ops.building_creator.generate(preview_mode='SANDBOX')
        else:
            result=bpy.ops.building_creator.action(action='SANDBOX')
    else:
        result=bpy.ops.building_creator.generate(new_building=name=='create')
    state['dispatch_seconds']=time.monotonic()-state['start']
    state['modal']=jobs.generation_running()
    assert result in ({'RUNNING_MODAL'},{'FINISHED'}),result


def complete(now):
    name=state['name']
    task=runtime.monitor.recent()[0] if runtime.monitor.recent() else None
    if task and task['operation_id']==state['previous_task']:
        task=None
    entry={'name':name,'wall_seconds':now-state['start'],
           'dispatch_seconds':state['dispatch_seconds'],'modal':state['modal'],
           'max_event_gap_seconds':max(state['gaps'],default=state['dispatch_seconds']),
           'stages':list(dict.fromkeys(state['stages'])),'task':task,
           'cancel_requested':state['cancelled']}
    report['operations'].append(entry)
    bid=scene.bc_settings.building_id
    if name.startswith('preview') or name.startswith('cancel'):
        assert BlenderExecutionAdapter(scene).snapshot_signature(bid)==state['before'],'Source changed'
    if name.startswith('cancel') and state['modal']:
        assert state['cancelled'] and task['state']=='CANCELLED',task
    elif task:
        assert task['state']=='SUCCESS',task
    if name in ('preview','preview_repeat'):
        preview=bpy.context.scene
        assert preview.get('bc_preview')
        entry['preview_objects']=len(preview.objects)
        entry['preview_texts']=sum(t.get('bc_building_id')==preview.get('bc_preview_building_id')
                                   for t in bpy.data.texts)
    assert runtime.service(scene).health(load_blueprint(bid),load_plan(bid))==[]
    state['phase']='SCREENSHOT'
    state['ready']=time.monotonic()+.15


def tick():
    try:
        now=time.monotonic()
        if now-state['started']>300:
            raise AssertionError('Measurement timeout')
        if state['phase']=='START':
            area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
            area.spaces.active.show_region_ui=True
            area.spaces.active.region_3d.view_location=(0,0,7)
            area.spaces.active.region_3d.view_distance=40
            start(next(operations))
        elif state['phase']=='RUN':
            state['gaps'].append(now-state['last_tick'])
            state['last_tick']=now
            task=runtime.monitor.recent()[0] if runtime.monitor.recent() else None
            if task:
                state['stages'].append(task['stage'])
            if (state['name'].startswith('cancel') and jobs.generation_running()
                    and task['stage']=='EVALUATE' and not state['cancelled']):
                bpy.ops.building_creator.task_cancel()
                state['cancelled']=True
            if not jobs.generation_running():
                complete(time.monotonic())
        elif state['phase']=='SCREENSHOT' and now>=state['ready']:
            bpy.ops.screen.screenshot(filepath=str(OUTPUT/(state['name']+'.png')))
            state['phase']='NEXT'
        elif state['phase']=='NEXT':
            name=next(operations,None)
            if name:
                start(name)
            else:
                bpy.context.window.scene=scene
                clear_preview()
                report['passed']=True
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
