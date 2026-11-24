"""Private installed UI acceptance. Mutations arrive as native window events."""
from pathlib import Path
import sys,json,time,traceback,os,hashlib
import bpy
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
import building_creator
if not building_creator._registered:building_creator.register()
assert Path(building_creator.__file__).resolve()==installed/'__init__.py'
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.blender.adapters.execution import load_plan,load_blueprint,BlenderExecutionAdapter
from building_creator.blender import parcel_movement as fence_runtime
from building_creator.operators.parcel_movement import _drafts
from building_creator.operators.jobs import generation_running
from building_creator.validation.reconciliation import reconcile
sample=R/'.local/environment-v1/b1-shared-fences-0822/ui-native/Untitled.blend'
with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
for text in dst.texts:
    if text:text.use_fake_user=True
scene=next(s for s in bpy.data.scenes if load_environment(s));bpy.context.window.scene=scene;scene.view_layers[0].update();NAME=scene.name
# Fixture preparation only: retain the complete sample and add one empty
# frontage parcel with deliberately stale reference for the blocked UI case.
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.blender.village_runtime import commit_steps
from building_creator.blender import runtime
original_e,original_c=load_environment(scene),load_city(scene)
e,c=original_e,original_c;rid=next(k for k,r in e.data['roads'].items() if r.get('name')=='Main');road=e.data['roads'][rid];region=next(k for k,r in e.data['regions'].items() if r['ground_id']==road['ground_id'])
e2,c2,rep=frontage(e,c,region,rid,first=2,last=2,offset=6,width=16,depth=20,setback=31,name='Broken frontage fixture');assert not rep[0]['reasons'],rep;broken_id=rep[0]['parcel_id']
from building_creator.core.road_frontage import KEY,BOUND_VERSION
front=e2.data['parcels'][broken_id]['extensions'][KEY]
def stale(d):
    f=d['parcels'][broken_id]['extensions'][KEY]
    (f['binding']['points'] if f['version']==BOUND_VERSION else f['road_snapshot']['points'])[0][1]+=.125
e2=e2.edited(stale)
with runtime.MutationGuard():
    for value in commit_steps(scene,e,e2,c,c2):
        if value=='WAIT':time.sleep(.001)
e,c=load_environment(scene),load_city(scene)
target_fence=min((f for f in e.data['fences'].values() if not f.get('shared')),key=lambda f:min(q[0] for q in e.data['parcels'][f['parcel_id']]['polygon']))
target_parcel=target_fence['parcel_id'];target_site=target_fence['gate']['site_id'];target_placement=e.data['sites'][target_site]['placement_id']
shared_parcel=next(f['parcel_id'] for f in e.data['fences'].values() if f.get('shared'));locked_parcel=next(k for k,v in e.data['parcels'].items() if v.get('locked'))
new_parcels=[target_parcel,shared_parcel,locked_parcel,broken_id]
(O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'new_empty_stale_frontage_parcel':broken_id,'target_parcel':target_parcel,'target_site':target_site,'target_placement':target_placement,'target_fence':target_fence['fence_id'],'shared_parcel':shared_parcel,'locked_parcel':locked_parcel,'existing_parcels':len(original_e.data['parcels']),'existing_placements':len(original_c.data['placements'])},indent=2))
e,c=load_environment(scene),load_city(scene);baseline={k:e.data[k] for k in ('grounds','regions','roads','road_junctions','vegetation','strokes','frames','villages')};baseline_parcels=e.to_dict()['parcels'];baseline_sites=e.to_dict()['sites'];baseline_fences=e.to_dict()['fences'];baseline_city=c.to_dict();city_before=scene.get('bc_city_document');designs={bid:load_blueprint(bid).hash for bid in c.data['designs']}
baseline_native={o['bc_environment_component']:o.as_pointer() for o in scene.objects if o.get('bc_environment_component')}
for cls in list(building_creator._registered):
    if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_parcel_movement' and cls.is_registered:bpy.utils.unregister_class(cls)
bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
bpy.ops.ed.undo_push(message='Private fence UI baseline')
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(-25,16,0);rv.view_rotation=(.91,.4,0,0);rv.view_distance=100;rv.view_perspective='ORTHO'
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
        preserved=all(e.data[k]==v for k,v in baseline.items()) and c.data['designs']==baseline_city['designs'] and all(v==baseline_city['placements'][k] for k,v in c.data['placements'].items() if k!=target_placement) and all(v==baseline_parcels[k] for k,v in e.data['parcels'].items() if k!=target_parcel) and all(v==baseline_sites[k] for k,v in e.data['sites'].items() if k!=target_site) and all({a:b for a,b in v.items() if a!='support_token'}=={a:b for a,b in baseline_fences[k].items() if a!='support_token'} for k,v in e.data['fences'].items() if k!=target_fence['fence_id']) and all(load_blueprint(b).hash==h for b,h in designs.items());assert preserved
        p=_drafts.get(scene.as_pointer());report=p['report'] if p else None
        hashes={k:hashlib.sha256((scene.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')}
        state={'sequence':sequence,'window':[bpy.context.window.width,bpy.context.window.height],'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),
          'preserved':preserved,'fences':e.data.get('fences',{}),'parcel_data':e.data['parcels'],'sites':e.data['sites'],'city_data':c.data,'parcels':len(e.data['parcels']),'placements':len(c.data['placements']),'designs':len(c.data['designs']),'plants':sum(len(p) for v in e.data['vegetation'].values() for p in v['frozen_points'].values()),'preview':bool(p),'blocked':p.get('blocked') if p else False,'report':report,'inputs':fence_runtime.inputs(scene),'raw_hashes':hashes,'file':bpy.data.filepath,'message':s.message,'texts':[t.name for t in bpy.data.texts]}
        from building_creator.blender.property_groups.parcel_movement import options
        state['enum_options']={k:options(s,k) for k in ('parcel','placement')}
        state['fixture_parcels']=new_parcels
        mesh_keys=[];shared_parts=0
        from building_creator.core.values import digest
        for entry in load_environment_plan(scene).components:
            if any(entry.component['semantic'].startswith('fence:'+fid+':') for fid,f in e.data.get('fences',{}).items() if f.get('shared')):
                objs=[o for o in scene.objects if o.get('bc_environment_component')==entry.component_id];assert len(objs)==1;obj=objs[0];shared_parts+=1
                mesh_keys.append(digest([list(map(list,obj.matrix_world)),[list(v.co) for v in obj.data.vertices],[list(p.vertices) for p in obj.data.polygons]]))
        assert len(mesh_keys)==len(set(mesh_keys))
        state['shared_actual_parts']=shared_parts;state['actual_shared_mesh_duplicates']=0
        bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
        (O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        return .7
    except Exception:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.,persistent=True)
