"""Private installed UI acceptance; request channel accepts native events only."""
from pathlib import Path
import sys,json,time,traceback,os,hashlib
import bpy,addon_utils
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
import building_creator
if not building_creator._registered:building_creator.register()
assert Path(building_creator.__file__).resolve()==installed/'__init__.py'
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.blender.adapters.execution import load_plan,load_blueprint,BlenderExecutionAdapter
from building_creator.blender import road_junction_runtime as road_runtime
from building_creator.operators.road_junctions import _drafts
from building_creator.operators.jobs import generation_running
from building_creator.validation.reconciliation import reconcile
sample=R/'.local/environment-v1/b1-junctions-0819/ui-native/Untitled.blend'
with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
for text in dst.texts:
    if text:text.use_fake_user=True
scene=next(s for s in bpy.data.scenes if load_environment(s));bpy.context.window.scene=scene;scene.view_layers[0].update();NAME=scene.name
# Add two explicit unoccupied fixture parcels to exercise physical collision blocks.
from building_creator.application.commands.parcels import edit,shape
from building_creator.blender.village_runtime import commit_steps
from building_creator.blender import runtime
e,c=load_environment(scene),load_city(scene);e2=e;c2=c
reg=next(k for k,r in e.data['regions'].items() if r['owner_id']!=next(iter(c.data['placements'].values()))['owner_id'])
for x in (-9,31):
    e2,c2,report=edit(e2,c2,reg,None,'CREATE',points=shape('RECTANGLE',[x+135,9],6,6,6,0))
    assert len(report)==1
with runtime.MutationGuard():
    for value in commit_steps(scene,e,e2,c,c2):
        if value=='WAIT':time.sleep(.001)
e,c=load_environment(scene),load_city(scene);baseline={k:e.data[k] for k in ('grounds','regions','parcels','sites','vegetation','strokes')};original_frontages={k:v['extensions'] for k,v in e.data['parcels'].items()};city_before=scene.get('bc_city_document');designs={bid:load_blueprint(bid).hash for bid in c.data['designs']}
s=scene.bc_environment
for cls in list(building_creator._registered):
    if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_road_junctions' and cls.is_registered:bpy.utils.unregister_class(cls)
bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
bpy.ops.ed.undo_push(message='Private junction UI baseline')
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(135,0,0);rv.view_rotation=(1,0,0,0);rv.view_distance=85;rv.view_perspective='ORTHO'
first=True;sequence=0
def tick():
    global first,sequence
    try:
        scene=bpy.data.scenes.get(NAME)
        if not scene:return .5
        s=scene.bc_environment;area=next((a for a in bpy.context.screen.areas if a.type=='VIEW_3D'),None)
        if first and area:
            first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
        request=O/'request.json'
        if request.exists():
            q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q['sequence']
            if q.get('quit'):os._exit(0)
            for ev in q.get('events',[]):bpy.context.window.event_simulate(**ev)
            return .5
        if generation_running():return .1
        e,c=load_environment(scene),load_city(scene)
        assert not reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(e.building_id))
        assert not reconcile(c.plan(e.data['frames']),CityAdapter(scene).bindings(c.building_id))
        assert all(not reconcile(load_plan(b),BlenderExecutionAdapter(source_scene(b)).bindings(b)) for b in c.data['designs'])
        preserved=all(e.data[k]==v for k,v in baseline.items() if k!='parcels') and scene.get('bc_city_document')==city_before and all(load_blueprint(b).hash==h for b,h in designs.items())
        assert preserved
        assert all({k:v for k,v in e.data['parcels'][pid].items() if k!='extensions'}=={k:v for k,v in baseline['parcels'][pid].items() if k!='extensions'} for pid in baseline['parcels'])
        p=_drafts.get(scene.as_pointer());report=p['report'] if p else None
        hashes={k:hashlib.sha256((scene.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')}
        state={'sequence':sequence,'window':[bpy.context.window.width,bpy.context.window.height],'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),
          'preserved':preserved,'roads':e.data['roads'],'junctions':e.data.get('road_junctions',{}),'regions':e.data['regions'],'parcels':len(e.data['parcels']),'placements':len(c.data['placements']),'designs':len(c.data['designs']),'plants':sum(len(p) for v in e.data['vegetation'].values() for p in v['frozen_points'].values()),'preview':bool(p),'blocked':p.get('blocked') if p else False,'report':report,'inputs':road_runtime.inputs(scene),'raw_hashes':hashes,'file':bpy.data.filepath,'message':s.message,'texts':[t.name for t in bpy.data.texts]}
        bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
        (O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        return .7
    except Exception:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.,persistent=True)

