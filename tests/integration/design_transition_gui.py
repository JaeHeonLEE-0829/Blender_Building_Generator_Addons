"""Exercise actual profile callback/dialog cancellation in Blender's event loop.

Run with --enable-event-simulate --factory-startup --python SCRIPT -- ABS_OUTPUT.
"""
from pathlib import Path
import sys
import time
import json
import traceback
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.operators import jobs
from building_creator.blender.persistence import presets
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.profiles.authoring import create_blueprint
from building_creator.ui.panels.building import BC_PT_building

OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve(); OUT.mkdir(parents=True,exist_ok=True)
library=OUT/'preset-library'; library.mkdir(exist_ok=True)
presets.directory=lambda:library
BC_PT_building.bl_category='Item'; BC_PT_building.bl_order=-1
building_creator.register()
scene=bpy.context.scene
bpy.context.preferences.view.show_splash=False
with runtime.MutationGuard():
    bp,plan,_=runtime.service(scene).generate(create_blueprint(parameters={
        'building.floor_count':1,'facade.bays':2,'vegetation.count':0,'roof.design':'MINIMAL'}))
synchronize(scene.bc_settings,bp)
root=next(o for o in scene.objects if o.get('bc_semantic')=='BUILDING.MASSING')
for obj in scene.objects:
    obj.select_set(False)
root.select_set(True); scene.view_layers[0].objects.active=root
before=BlenderExecutionAdapter(scene).snapshot_signature(bp.building_id)
state={'phase':'START','start':time.monotonic(),'at':time.monotonic()}
report={'passed':False}


def key(kind):
    bpy.context.window.event_simulate(type=kind,value='PRESS')
    bpy.context.window.event_simulate(type=kind,value='RELEASE')


def tick():
    try:
        now=time.monotonic()
        if now-state['start']>90:
            raise AssertionError('GUI transition timeout')
        phase=state['phase']
        if phase=='START':
            area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
            area.spaces.active.show_region_ui=True
            area.spaces.active.region_3d.view_location=(0,0,2)
            area.spaces.active.region_3d.view_distance=30
            scene.bc_settings.profile='HOUSE'
            assert scene.bc_settings.profile=='APARTMENT'
            state.update(phase='CANCEL_DIALOG',at=now)
        elif phase=='CANCEL_DIALOG' and now-state['at']>1:
            bpy.ops.screen.screenshot(filepath=str(OUT/'profile-save-dialog.png'))
            key('ESC')
            state.update(phase='CHECK_CANCEL',at=now)
        elif phase=='CHECK_CANCEL' and now-state['at']>.6:
            assert not jobs.generation_running()
            assert BlenderExecutionAdapter(scene).snapshot_signature(bp.building_id)==before
            assert not list(library.glob('*.json'))
            report['dialog_cancel_preserved_source']=True
            scene.bc_settings.profile='HOUSE'
            state.update(phase='CONFIRM_DIALOG',at=now)
        elif phase=='CONFIRM_DIALOG' and now-state['at']>1:
            key('RET')
            state.update(phase='WAIT_JOB',at=now)
        elif phase=='WAIT_JOB' and now-state['at']>.5:
            if not jobs.generation_running() and runtime.monitor.recent()[0]['state']=='SUCCESS':
                current=load_blueprint(bp.building_id)
                if current.to_dict()['parameters']['building.type']!='HOUSE':
                    return .05
                assert scene.bc_settings.profile=='HOUSE'
                assert len(list(library.glob('*.json')))==1
                assert runtime.service(scene).health(current,load_plan(bp.building_id))==[]
                report['automatic_transition_and_save']=True
                state.update(phase='DONE',at=now)
        elif phase=='DONE' and now-state['at']>.5:
            bpy.ops.screen.screenshot(filepath=str(OUT/'house-after-switch.png'))
            report['passed']=True
            (OUT/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            bpy.ops.wm.quit_blender()
            return None
    except Exception:
        report['error']=traceback.format_exc()
        (OUT/'result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(report['error'],flush=True)
        bpy.ops.wm.quit_blender()
        return None
    return .05


bpy.app.timers.register(tick,first_interval=1)
