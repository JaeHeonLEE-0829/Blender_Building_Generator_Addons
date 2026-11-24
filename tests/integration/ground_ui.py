"""Native sidebar event harness on a private factory-startup GUI process."""
from pathlib import Path
import sys,json,time,traceback,os
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_ground_modes import GroundModesIntegrationTests
from building_creator.blender.adapters.environment import load_environment
from building_creator.operators.ground import _drafts as copy_drafts,_active as copy_active
from building_creator.operators.village import _drafts as village_drafts,_active as village_active
from building_creator.blender.ground_sources import source_evidence
from building_creator.ui.panels.environment import BC_PT_environment
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
BC_PT_environment.bl_options=set();building_creator.register()
case=GroundModesIntegrationTests();case.setUp();env,city,vid,bps=case.village(buildings=True)
target=case.source(x=0);source=case.source(x=100);originals={o.name:source_evidence(case.scene,o) for o in (source,target)}
scene=case.scene;scene.bc_environment.village=vid;scene.bc_environment.ground=source
SCENE_NAME=scene.name;TARGET_NAME=target.name
bpy.context.preferences.edit.use_global_undo=True
bpy.ops.ed.undo_push(message='Private ground fixture baseline')
bpy.context.preferences.view.show_splash=False
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
sequence=0;first=True;deadline=time.monotonic()+900
history=[]
class UIProbe(bpy.types.Operator):
    bl_idname='bc_test.ui_probe';bl_label='Private event observer'
    def execute(self,context):context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
    def modal(self,context,event):
        if event.type in ('MOUSEMOVE','LEFTMOUSE','F7','F8'):
            history.append((event.type,event.value,event.mouse_x,event.mouse_y,context.area.type if context.area else None));history[:]=history[-20:]
        return {'PASS_THROUGH'}
bpy.utils.register_class(UIProbe)
keymap=bpy.context.window_manager.keyconfigs.addon.keymaps.new(name='3D View',space_type='VIEW_3D')
for key,action in (('F7','APPLY'),('F8','CANCEL')):
    item=keymap.keymap_items.new('building_creator.village',key,'PRESS');item.properties.action=action
def tick():
    global sequence,first,scene
    try:
        scene=bpy.data.scenes[SCENE_NAME]
        if first:
            first=False;region=next(r for r in area.regions if r.type=='UI');region.active_panel_category='Building Creator';area.tag_redraw();bpy.ops.bc_test.ui_probe();return 1.
        path=OUT/'request.json'
        if path.exists():
            request=json.loads(path.read_text());path.unlink();sequence=request.get('sequence',sequence+1)
            if request.get('target'):scene.bc_environment.ground=bpy.data.objects[TARGET_NAME];scene.bc_environment.village=vid
            if request.get('prepare_copy'):bpy.ops.building_creator.ground_copy(action='PREVIEW');area.tag_redraw()
            if request.get('quit'):
                assert all(source_evidence(scene,bpy.data.objects[n])==v for n,v in originals.items())
                os._exit(0)
            for e in request.get('events',[]):bpy.context.window.event_simulate(**e)
            return .7
        if copy_active or village_active:return .2
        bpy.ops.screen.screenshot(filepath=str(OUT/f'ui-{sequence}.png'))
        doc=load_environment(scene)
        state={'sequence':sequence,'copy_preview':scene.as_pointer() in copy_drafts,'village_preview':scene.as_pointer() in village_drafts,
               'copies':sum(bool(o.get('bc_ground_copy')) for o in scene.objects),'links':sum(g['kind']=='LINK' for g in doc.data['grounds'].values()),
               'message':scene.bc_environment.message,'regions':[(r.type,r.x,r.y,r.width,r.height) for r in area.regions],
               'events':history,'window':[bpy.context.window.width,bpy.context.window.height],
               'originals_preserved':all(source_evidence(scene,bpy.data.objects[n])==v for n,v in originals.items())}
        (OUT/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        if time.monotonic()>deadline:raise TimeoutError('Native ground UI deadline')
        return 1.
    except Exception:
        (OUT/'error.txt').write_text(traceback.format_exc());os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)

