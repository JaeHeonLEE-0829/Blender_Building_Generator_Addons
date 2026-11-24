"""Actual installed panel, driven only by native mouse/keyboard events in a private process."""
from pathlib import Path
import sys,json,time,traceback,os
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_road_frontage import FrontageIntegrationTests
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.operators.parcels import _drafts,_active
from building_creator.validation.reconciliation import reconcile
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
building_creator.register();case=FrontageIntegrationTests();case.setUp();e,c,r,road,v=case.setup_frontage();s=case.scene.bc_environment;s.parcel_operation='CREATE';s.region_selection_id='';s.frontage_road_id=''
NAME=case.scene.name;baseline=case.state();physical=case.physical();authority={k:e.data[k] for k in ('grounds','roads','sites','strokes','vegetation','regions')}
# Isolate the existing real panel in this private window, without replacing its draw code.
for cls in list(building_creator._registered):
    if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_parcels' and cls.is_registered:bpy.utils.unregister_class(cls)
bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.ops.ed.undo_push(message='Private frontage baseline')
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(0,0,0);rv.view_rotation=(1,0,0,0);rv.view_distance=48;rv.view_perspective='ORTHO'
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
        draft=_drafts.get(case.scene.as_pointer(),{}).get('proposal',{});report=draft.get('report',[])
        state={'sequence':sequence,'operation':s.parcel_operation,'region':s.region_selection_id,'road':s.frontage_road_id,'side':s.frontage_side,'count_input':s.frontage_count,'entry_angle':s.frontage_entry,'preview':bool(draft),'blocked':draft.get('blocked',False),'candidates':[{'id':v['parcel_id'],'reasons':v.get('reasons',[])} for v in report],'count':len(e.data['parcels']),'ids':list(e.data['parcels']),'raw_baseline':case.state()==baseline,'physical_geometry_unchanged':case.physical()==physical,'physical_authority_unchanged':all(e.data[k]==v for k,v in authority.items()),'message':s.message,'window':[bpy.context.window.width,bpy.context.window.height]}
        (OUT/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        if time.monotonic()>deadline:raise TimeoutError('Frontage native UI deadline')
        return .6
    except Exception:(OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
