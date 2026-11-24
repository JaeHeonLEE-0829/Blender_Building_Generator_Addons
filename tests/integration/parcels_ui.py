"""Private native panel and mouse/keyboard events. Exits without quit.blend."""
from pathlib import Path
import sys,json,time,traceback,os
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_parcels import ParcelIntegrationTests
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.validation.reconciliation import reconcile
from building_creator.operators.parcels import _drafts,_active
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
building_creator.register();case=ParcelIntegrationTests();case.setUp();e,c,r,v,bps=case.setup_parcels()
SCENE_NAME=case.scene.name;baseline=case.state()
def physical():return {o.get('bc_environment_component',o.get('bc_city_placement_id')):(facts(o) if o.type=='MESH' else [list(row) for row in o.matrix_world]) for o in case.scene.objects if not o.get('bc_parcel_boundary')}
initial=physical();authority={k:e.data[k] for k in ('grounds','sites','roads','strokes','vegetation')}
bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Private parcel baseline')
bpy.context.preferences.view.show_splash=False
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(0,0,0);rv.view_rotation=(1,0,0,0);rv.view_distance=56;rv.view_perspective='ORTHO'
sequence=0;first=True;deadline=time.monotonic()+1800
def tick():
    global sequence,first
    try:
        case.scene=bpy.data.scenes[SCENE_NAME];scene=case.scene
        if first:
            first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
        req=OUT/'request.json'
        if req.exists():
            request=json.loads(req.read_text(encoding='utf-8-sig'));req.unlink();sequence=request.get('sequence',sequence+1)
            if request.get('quit'):os._exit(0)
            if request.get('prepare'):
                # Scenario setup only; all previews/confirmation/cancellation and edits use native events.
                s=scene.bc_environment
                for key,val in request['prepare'].items():setattr(s,key,val)
                area.tag_redraw()
            for event in request.get('events',[]):bpy.context.window.event_simulate(**event)
            return .5
        if _active:return .1
        bpy.ops.screen.screenshot(filepath=str(OUT/f'ui-{sequence}.png'))
        e=load_environment(scene);s=scene.bc_environment
        assert not reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(e.building_id))
        result={'sequence':sequence,'preview':scene.as_pointer() in _drafts,'parcels':e.data.get('parcels',{}),'count':len(e.data.get('parcels',{})),
            'raw_baseline':case.state()==baseline,'physical_geometry_unchanged':physical()==initial,'physical_authority_unchanged':all(e.data[k]==val for k,val in authority.items()),
            'operation':s.parcel_operation,'shape':s.parcel_shape,'width':s.parcel_width,'index':s.parcel_index,'position':list(s.parcel_position),
            'message':s.message,'window':[bpy.context.window.width,bpy.context.window.height]}
        (OUT/'state.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        if time.monotonic()>deadline:raise TimeoutError('Native parcel UI deadline')
        return .6
    except Exception:
        (OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
