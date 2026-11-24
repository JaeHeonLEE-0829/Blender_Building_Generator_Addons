"""Private installed window: real panel/browser and native keyboard/mouse only."""
from pathlib import Path
import sys,json,time,traceback,os
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_parcel_layout import LayoutIntegrationTests
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.operators.parcel_layout import _drafts,_active
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
building_creator.register();case=LayoutIntegrationTests();case.setUp();e,c,ids,g,v=case.setup_layout(True)
# Render both actual fixture preset designs serially before accepting UI input.
from building_creator.blender.thumbnail_worker import main as thumbnail
for path in case.paths:thumbnail({'preset':str(path),'output':str(path.with_suffix('.png'))})
case.scene.bc_environment.layout_presets.clear()
for item in case.scene.bc_environment.layout_targets:item.selected=False
NAME=case.scene.name;baseline=case.state();authority={k:e.data[k] for k in ('grounds','roads','parcels','regions','vegetation','strokes')}
for cls in list(building_creator._registered):
    if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_parcel_layout' and cls.is_registered:bpy.utils.unregister_class(cls)
bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.ops.ed.undo_push(message='Private automatic layout baseline')
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(0,0,0);rv.view_rotation=(1,0,0,0);rv.view_distance=68;rv.view_perspective='ORTHO'
first=True;sequence=0;deadline=time.monotonic()+2400
def tick():
    global first,sequence
    try:
        case.scene=bpy.data.scenes[NAME];s=case.scene.bc_environment
        if first:
            first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
        req=OUT/'request.json'
        if req.exists():
            q=json.loads(req.read_text(encoding='utf-8-sig'));req.unlink();sequence=q.get('sequence',sequence+1)
            if q.get('quit'):
                from building_creator.ui.preset_browser import close_all
                from building_creator.blender.thumbnail_jobs import cancel_all
                close_all();cancel_all();case.directory_patch.stop();case.library.cleanup();os._exit(0)
            for event in q.get('events',[]):bpy.context.window.event_simulate(**event)
            return .5
        if _active:return .1
        bpy.ops.screen.screenshot(filepath=str(OUT/f'ui-{sequence}.png'))
        case.auto_health();e,c=load_environment(case.scene),load_city(case.scene);p=_drafts.get(case.scene.as_pointer(),{})
        from building_creator.ui.preset_browser import _views
        state={'sequence':sequence,'seed':s.layout_seed,'height':s.layout_height,'margin':s.layout_margin,
          'targets':[(x.parcel_id,x.selected) for x in s.layout_targets],'presets':[(x.key,x.label,x.weight) for x in s.layout_presets],
          'preview':bool(p),'blocked':p.get('blocked',False),'report':[{k:r.get(k) for k in ('parcel_id','placement_id','site_id','design_id','preset_key','position','yaw','reasons')} for r in p.get('report',[])],
          'placements':c.data['placements'],'sites':e.data['sites'],'designs':c.data['designs'],'raw_baseline':case.state()==baseline,
          'physical_authority_unchanged':all(e.data[k]==value for k,value in authority.items()),'message':s.message,
          'browser':[{'mode':v.mode,'selected':len(v.selected_ids),'search':getattr(v,'search','')} for v in _views.values()],
          'window':[bpy.context.window.width,bpy.context.window.height]}
        assert state['physical_authority_unchanged']
        (OUT/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        if time.monotonic()>deadline:raise TimeoutError('Automatic placement native UI deadline')
        return .6
    except Exception:(OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
