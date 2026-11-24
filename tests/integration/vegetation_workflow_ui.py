"""Private installed-window acceptance. Requests contain native input events only."""
from pathlib import Path
import sys,json,time,traceback,os,hashlib
R=Path(__file__).resolve().parents[2];sys.path[:0]=[str(R/'src'),str(R/'tests/integration')]
import bpy,building_creator
from test_vegetation_edit import VegetationIntegrationTests
from building_creator.blender.village_runtime import inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.blender import thumbnail_jobs
from building_creator.core.vegetation import KEY,rows,metadata
from building_creator.ui.preset_browser import _views
from building_creator.operators.parcel_layout import _drafts
from building_creator.operators.jobs import generation_running
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
building_creator.register();case=VegetationIntegrationTests();case.setUp();e,c,g,v=case.setup_workflow();scene=case.scene;scene.name='BC 식생 편집과 여섯 필지';NAME=scene.name
from building_creator.blender.thumbnail_worker import main as thumbnail
for path in case.paths:
    before=inventory();thumbnail({'preset':str(path),'output':str(path.with_suffix('.png'))})
    added=[x for kind,known in before.items() for x in getattr(bpy.data,kind) if x.as_pointer() not in known]
    if added:bpy.data.batch_remove(added)
scene.bc_environment.layout_presets.clear()
for item in scene.bc_environment.layout_targets:item.selected=False
baseline=case.state();authority={k:e.data[k] for k in ('grounds','roads','parcels','regions','strokes')};initial_plants={p[6]:(kind,p) for kind,p in rows(e.data['vegetation'][g])}
for cls in list(building_creator._registered):
    if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__ not in ('BC_PT_vegetation','BC_PT_parcel_layout') and cls.is_registered:bpy.utils.unregister_class(cls)
bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.ops.ed.undo_push(message='Private vegetation workflow baseline')
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(0,0,0);rv.view_rotation=(1,0,0,0);rv.view_distance=125;rv.view_perspective='ORTHO'
first=True;sequence=0;deadline=time.monotonic()+5400
def tick():
    global first,sequence
    try:
        case.scene=bpy.data.scenes[NAME];scene=case.scene;s=scene.bc_environment
        area=next((a for a in bpy.context.screen.areas if a.type=='VIEW_3D'),None)
        if first and area:
            first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
        request=OUT/'request.json'
        if request.exists():
            q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q.get('sequence',sequence+1)
            if q.get('quit'):
                from building_creator.ui.preset_browser import close_all
                close_all();thumbnail_jobs.cancel_all();case.directory_patch.stop();case.library.cleanup();os._exit(0)
            for event in q.get('events',[]):bpy.context.window.event_simulate(**event)
            return .5
        if generation_running() or thumbnail_jobs.busy():return .1
        bpy.ops.screen.screenshot(filepath=str(OUT/f'ui-{sequence}.png'))
        e,c=load_environment(scene),load_city(scene);case.auto_health();points=dict((p[6],(kind,p)) for kind,p in rows(e.data['vegetation'].get(g,{})));edit=metadata(e.data['vegetation'].get(g,{}));picks={}
        if area:
            from bpy_extras.view3d_utils import location_3d_to_region_2d
            from mathutils import Vector
            region=next(r for r in area.regions if r.type=='WINDOW');rv=area.spaces.active.region_3d
            def project(name,p):
                xy=location_3d_to_region_2d(region,rv,Vector(p))
                if xy is not None:picks[name]=[round(xy.x+region.x),round(xy.y+region.y)]
            for i,x in enumerate((-45,-27,-9,9,27,45)):
                project('plot_'+str(i),[x,16,0]);project('road_'+str(i),[x,3,0])
            for i,x in enumerate((-42,-14,14,42)):project('paint_'+str(i),[x,-27,0])
            for pid,p in c.world_placements(e.data['frames']).items():project(pid,[*p['position'][:2],3])
        draft=_drafts.get(scene.as_pointer(),{})
        affected={key for stroke in edit.get('strokes',[]) for key in stroke.get('affected',[])}
        state={'sequence':sequence,'file':bpy.data.filepath,'scene':NAME,'version':building_creator.bl_info['version'],
          'plants':len(points),'initial_plants':len(initial_plants),'plant_kinds':{k:sum(kind==k for kind,p in points.values()) for k in ('TREE','SHRUB','GRASS','ROCK')},
          'protected_entities':edit.get('entities',{}),'removed_ids':list(edit.get('removed',{})),'exclusion_discs':len(edit.get('exclusion_discs',[])),'vegetation_strokes':edit.get('strokes',[]),
          'unaffected_variations_exact':all(points[key]==value for key,value in initial_plants.items() if key in points and key not in affected),
          'brush':{'action':s.veg_action,'kind':s.veg_kind,'radius':s.veg_radius,'selected':s.veg_selected,'scale':s.veg_scale},'layout_seed':s.layout_seed,'targets':[(x.parcel_id,x.selected) for x in s.layout_targets],'presets':[(x.key,x.label,x.weight) for x in s.layout_presets],
          'preview':bool(draft),'blocked':draft.get('blocked',False),'report':[{k:r.get(k) for k in ('parcel_id','placement_id','site_id','design_id','preset_key','position','yaw','reasons')} for r in draft.get('report',[])],
          'placements':c.data['placements'],'sites':e.data['sites'],'designs':{bid:{'hash':load_blueprint(bid).hash,'floors':load_blueprint(bid).parameters['building.floor_count']} for bid in c.data['designs']},
          'selected_objects':[o.name for o in bpy.context.selected_objects],'editing':{'placement':scene.bc_city.editing_placement,'design':scene.bc_settings.building_id,'floors_input':scene.bc_settings.floors},
          'raw_hashes':{k:hashlib.sha256((scene.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_environment_plan','bc_city_document')},
          'raw_baseline':case.state()==baseline,'physical_authority_unchanged':all(e.data[k]==value for k,value in authority.items()),'message':s.message,'picks':picks,
          'browser':[{'mode':x.mode,'selected':len(x.selected_ids)} for x in _views.values()],'window':[bpy.context.window.width,bpy.context.window.height]}
        if bpy.data.filepath:
            saved={'file':bpy.data.filepath,'raw_hashes':state['raw_hashes'],'designs':state['designs'],'placements':state['placements'],'protected_entities':state['protected_entities'],'removed_ids':state['removed_ids'],'exclusion_discs':state['exclusion_discs']}
            observed=OUT/'saved-observation.json'
            if not observed.exists():observed.write_text(json.dumps(saved,ensure_ascii=False,indent=2),encoding='utf8')
            state['saved_observation_exact']=saved==json.loads(observed.read_text(encoding='utf8'))
        assert state['physical_authority_unchanged'] and state['unaffected_variations_exact']
        (OUT/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        if time.monotonic()>deadline:raise TimeoutError('Private native workflow')
        return .6
    except Exception:(OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.,persistent=True)
