"""Private native boundary panel, actual mouse/keyboard events, no quit.blend."""
from pathlib import Path
import sys,json,time,traceback,os
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_regions import RegionIntegrationTests
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.environment import facts,load_environment_plan,EnvironmentAdapter
from building_creator.validation.reconciliation import reconcile
from building_creator.core.regions import polygon
from building_creator.operators.regions import _drafts,_active
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
building_creator.register();case=RegionIntegrationTests();case.setUp();env,city,a,b,v=case.setup_regions()
scene=case.scene;SCENE_NAME=scene.name;s=scene.bc_environment;s.region=a;s.region_operation='ADD';s.region_index=1;s.region_position=(-8,-16)
baseline=case.state();physical=case.pointers();before={k:env.to_dict()[k] for k in ('grounds','sites','roads','strokes','vegetation')}
def physical_values():
    return {o.get('bc_environment_component',o.get('bc_city_placement_id')):(facts(o) if o.type=='MESH' else [[float(v) for v in row] for row in o.matrix_world]) for o in case.scene.objects if not o.get('bc_region_boundary')}
baseline_values=physical_values()
bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Private region baseline')
bpy.context.preferences.view.show_splash=False
area=next(ar for ar in bpy.context.screen.areas if ar.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(0,0,0);rv.view_rotation=(1,0,0,0);rv.view_distance=60;rv.view_perspective='ORTHO'
sequence=0;first=True;deadline=time.monotonic()+1200
def tick():
    global sequence,first,scene
    try:
        scene=bpy.data.scenes[SCENE_NAME];case.scene=scene
        if first:
            first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
        path=OUT/'request.json'
        if path.exists():
            request=json.loads(path.read_text(encoding='utf-8-sig'));path.unlink();sequence=request.get('sequence',sequence+1)
            if request.get('quit'):os._exit(0)
            if request.get('prepare'):
                s=scene.bc_environment;p=request['prepare'];s.region=a;s.region_neighbor=b;s.region_operation=p['operation'];s.region_index=p.get('index',1);s.region_neighbors=p.get('neighbors',False)
                if 'position' in p:s.region_position=p['position']
                area.tag_redraw()
            for e in request.get('events',[]):bpy.context.window.event_simulate(**e)
            return .6
        if _active:return .2
        bpy.ops.screen.screenshot(filepath=str(OUT/f'ui-{sequence}.png'))
        env=load_environment(scene);p=scene.as_pointer()
        assert not reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(env.building_id))
        state={'sequence':sequence,'preview':p in _drafts,'points':[len(polygon(env.data['regions'][r])) for r in (a,b)],'junctions':len(env.data.get('region_junctions',{})),
            'raw_baseline':case.state()==baseline,'physical_meshes_reused':physical==case.pointers(),'physical_geometry_unchanged':physical_values()==baseline_values,'physical_authority_unchanged':all(env.to_dict()[k]==value for k,value in before.items()),
            'message':scene.bc_environment.message,'operation':scene.bc_environment.region_operation,'index':scene.bc_environment.region_index,'position':list(scene.bc_environment.region_position),'window':[bpy.context.window.width,bpy.context.window.height]}
        (OUT/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        if time.monotonic()>deadline:raise TimeoutError('Private regions UI deadline')
        return .8
    except Exception:
        (OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
