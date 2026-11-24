"""Private installed native split/merge panel journey driven by real UI events."""
from pathlib import Path
import sys,json,time,traceback,os
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_parcel_topology import TopologyIntegrationTests
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.property_groups.environment import parcel_items
from building_creator.validation.reconciliation import reconcile
from building_creator.operators.parcels import _drafts,_active
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
building_creator.register();case=TopologyIntegrationTests();case.setUp();e,c,r,p,v=case.setup_topology();case.scene.bc_environment.region=r
NAME=case.scene.name;baseline=case.state();physical=case.physical();authority={k:e.data[k] for k in ('grounds','sites','roads','strokes','vegetation')}
bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Private topology baseline');bpy.context.preferences.view.show_splash=False
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(0,0,0);rv.view_rotation=(1,0,0,0);rv.view_distance=56;rv.view_perspective='ORTHO'
first=True;sequence=0;deadline=time.monotonic()+1200
def tick():
    global first,sequence
    try:
        case.scene=bpy.data.scenes[NAME];s=case.scene.bc_environment
        if first:
            first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
        req=OUT/'request.json'
        if req.exists():
            q=json.loads(req.read_text(encoding='utf-8-sig'));req.unlink();sequence=q.get('sequence',sequence+1)
            if q.get('quit'):os._exit(0)
            for event in q.get('events',[]):bpy.context.window.event_simulate(**event)
            return .5
        if _active:return .1
        bpy.ops.screen.screenshot(filepath=str(OUT/f'ui-{sequence}.png'))
        e=load_environment(case.scene);assert not reconcile(load_environment_plan(case.scene),EnvironmentAdapter(case.scene).bindings(e.building_id))
        state={'sequence':sequence,'preview':case.scene.as_pointer() in _drafts,'count':len(e.data['parcels']),'parcels':e.data['parcels'],'choices':[v[0] for v in parcel_items(s,None)],'selected':s.parcel_selection_id,'merge_selected':s.parcel_merge_selection_id,
            'operation':s.parcel_operation,'raw_baseline':case.state()==baseline,'physical_geometry_unchanged':case.physical()==physical,'physical_authority_unchanged':all(e.data[k]==val for k,val in authority.items()),'message':s.message,'window':[bpy.context.window.width,bpy.context.window.height]}
        (OUT/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        if time.monotonic()>deadline:raise TimeoutError('Native topology UI deadline')
        return .6
    except Exception:(OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
