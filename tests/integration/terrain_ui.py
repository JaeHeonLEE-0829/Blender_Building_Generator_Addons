"""Private native sidebar and Undo/Redo input; never writes quit.blend."""
from pathlib import Path
import sys,json,time,traceback,os
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_ground_modes import GroundModesIntegrationTests
from building_creator.blender.adapters.environment import load_environment
from building_creator.operators.village import _drafts,_active
from building_creator.blender.ground_sources import source_evidence,validate_links
from building_creator.ui.panels.environment import BC_PT_environment
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
BC_PT_environment.bl_options=set();building_creator.register()
case=GroundModesIntegrationTests();case.setUp();env,city,vid,bps=case.village(buildings=True)
source=case.source(x=-100,z=-2);source.rotation_euler.z=0;source.scale=(1,1,1);case.scene.view_layers[0].update()
original=source_evidence(case.scene,source);p,target=case.copy(source,offset=(100,0,0))
scene=case.scene;scene.bc_environment.village=vid;scene.bc_environment.ground=target;scene.bc_environment.village_ground_mode='APPLY_TERRAIN'
SCENE_NAME=scene.name;SOURCE_NAME=source.name;TARGET_NAME=target.name;baseline=case.state()
bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Private terrain baseline')
bpy.context.preferences.view.show_splash=False
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
sequence=0;first=True;deadline=time.monotonic()+900
def tick():
    global sequence,first,scene
    try:
        scene=bpy.data.scenes[SCENE_NAME];case.scene=scene
        if first:
            first=False;region=next(r for r in area.regions if r.type=='UI');region.active_panel_category='Building Creator';area.tag_redraw();return 1.
        path=OUT/'request.json'
        if path.exists():
            request=json.loads(path.read_text(encoding='utf8'));path.unlink();sequence=request.get('sequence',sequence+1)
            if request.get('quit'):
                assert source_evidence(scene,bpy.data.objects[SOURCE_NAME])==original
                os._exit(0)
            for event in request.get('events',[]):bpy.context.window.event_simulate(**event)
            return .7
        if _active:return .2
        bpy.ops.screen.screenshot(filepath=str(OUT/f'ui-{sequence}.png'))
        env=load_environment(scene);target=bpy.data.objects[TARGET_NAME]
        applied=any(g.get('applications') for g in env.data['grounds'].values())
        if applied:validate_links(scene,env)
        state={'sequence':sequence,'preview':scene.as_pointer() in _drafts,'applied':applied,'raw_baseline':case.state()==baseline,
               'target_max_z':max(v.co.z for v in target.data.vertices),'target_min_z':min(v.co.z for v in target.data.vertices),
               'message':scene.bc_environment.message,'original_preserved':source_evidence(scene,bpy.data.objects[SOURCE_NAME])==original,
               'window':[bpy.context.window.width,bpy.context.window.height]}
        (OUT/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        if time.monotonic()>deadline:raise TimeoutError('Private terrain UI deadline')
        return 1.
    except Exception:
        (OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
