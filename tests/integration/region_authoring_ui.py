"""Actual private-window UI events; preparation and observation are separate."""
from pathlib import Path
from copy import deepcopy
import bpy,sys,os,time,json,hashlib,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests')]
import building_creator
if not building_creator._registered:building_creator.register()
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.village_runtime import commit_steps
from building_creator.blender import runtime
from building_creator.operators.jobs import generation_running
from building_creator.operators.regions import _drafts
from building_creator.validation.reconciliation import reconcile
from building_creator.core.environment import EnvironmentDocument
from region_authoring_fixture import fixture
sample=R/'.local/environment-v1/night-20261025/ui-unit3/Untitled.blend'
with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
for text in dst.texts:
 if text:text.use_fake_user=True
scene=next(s for s in dst.scenes if load_environment(s));bpy.context.window.scene=scene;scene.view_layers[0].update();original=load_environment(scene);city=load_city(scene)
e,c,g,west,v=fixture();e=e.edited(lambda d:d['frames'][d['grounds'][g]['frame_id']].update(origin=[800,0,0]));d=original.to_dict();extra=e.to_dict()
for category in ('grounds','regions','roads','sites','parcels','vegetation','villages'):
 assert not set(d.get(category,{})).intersection(extra.get(category,{}));d.setdefault(category,{}).update(extra.get(category,{}))
d['frames'].update({k:f for k,f in extra['frames'].items() if f['owner_id'] in extra['villages']});d['revision']+=1
with runtime.MutationGuard():
 for value in commit_steps(scene,original,EnvironmentDocument(d),city,city):
  if value=='WAIT':time.sleep(.001)
scene.name='BC full goal region authoring';NAME=scene.name;initial_pointer=scene.as_pointer();baseline=load_environment(scene).to_dict();city_baseline=city.dumps();designs={bid:load_blueprint(bid).hash for bid in city.data['designs']}
physical={o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer() if o.data else None,facts(o)) for o in scene.objects if o.get('bc_environment_component') and not o.get('bc_region_boundary')}
(O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'sample':str(sample),'ground_id':g,'west_region':west,'owner_id':v,'world_origin':[800,0,0],'old_region_ids':list(original.data['regions']),'old_parcels':len(original.data['parcels']),'old_buildings':len(city.data['placements'])},indent=2),encoding='utf8')
for cls in list(building_creator._registered):
 if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_regions' and cls.is_registered:bpy.utils.unregister_class(cls)
bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True;rv=area.spaces.active.region_3d;rv.view_location=(800,0,0);rv.view_rotation=(.91,.4,0,0);rv.view_distance=110;rv.view_perspective='ORTHO'
bpy.ops.ed.undo_push(message='Private region authoring baseline');first=True;sequence=0
def tick():
 global first,sequence
 try:
  current=bpy.data.scenes.get(NAME)
  if current is None:return .5
  area=next((a for a in bpy.context.screen.areas if a.type=='VIEW_3D'),None)
  if first and area:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
  request=O/'request.json'
  if request.exists():
   q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q['sequence']
   if q.get('quit'):os._exit(0)
   if q.get('mark_saved'):
    assert Path(bpy.data.filepath).resolve()==(O/'Untitled.blend').resolve();(O/'saved-raw.json').write_text(json.dumps({k:hashlib.sha256((current.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},indent=2),encoding='utf8')
   for ev in q.get('events',[]):bpy.context.window.event_simulate(**ev)
   return .5
  if generation_running():return .1
  env,c=load_environment(current),load_city(current);assert not reconcile(load_environment_plan(current),EnvironmentAdapter(current).bindings(env.building_id));assert not reconcile(c.plan(env.data['frames']),CityAdapter(current).bindings(c.building_id))
  for bid in c.data['designs']:
   assert load_blueprint(bid).hash==designs[bid]==load_plan(bid).input_hash
   assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
  preserved=all(env.data[k]==baseline[k] for k in ('grounds','roads','sites','parcels','vegetation','strokes','frames','villages','fences','road_junctions')) and c.dumps()==city_baseline and all(env.data['regions'][rid]==original.data['regions'][rid] for rid in original.data['regions']);assert preserved
  raw={k:hashlib.sha256((current.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')};reopened=current.as_pointer()!=initial_pointer
  for cid,(objptr,meshptr,value) in physical.items():
   objects=[o for o in current.objects if o.get('bc_environment_component')==cid];assert len(objects)==1;o=objects[0];assert facts(o)==value
   if not reopened:assert o.as_pointer()==objptr and (o.data.as_pointer() if o.data else None)==meshptr
  if reopened:assert raw==json.loads((O/'saved-raw.json').read_text())
  from building_creator.blender.property_groups.environment import region_items,region_ground_items,region_junction_items
  s=current.bc_environment;draft=_drafts.get(current.as_pointer());report=draft['proposal']['report'] if draft else None
  state={'sequence':sequence,'preserved':preserved,'reopened':reopened,'file':bpy.data.filepath,'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),'preview':bool(draft),'report':report,'raw_hashes':raw,'regions':env.data['regions'],'region_junctions':env.data.get('region_junctions',{}),'operation':s.region_operation,'region_selected':s.region,'point_index':s.region_index,'joint_selected':s.region_junction_id,'include_neighbors':s.region_neighbors,'message':s.message,'enum_options':{'region':region_items(s,None),'ground':region_ground_items(s,None),'junction':region_junction_items(s,None)},'physical_unchanged':True,'all_reconciliations_empty':True}
  bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'));(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');return .7
 except Exception:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1,persistent=True)
