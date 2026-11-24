"""Private native File > Open verification; pointer identity is process-local."""
from pathlib import Path
import bpy,sys,json,hashlib,os,traceback
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
import building_creator
if not building_creator._registered:building_creator.register()
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import digest
from building_creator.operators.jobs import generation_running
sample=O.parent/'ui-regions/Untitled.blend';saved={'raw_hashes':json.loads((O.parent/'ui-regions/saved-raw.json').read_text(encoding='utf-8-sig'))};sequence=0
bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
def tick():
 global sequence
 try:
  request=O/'request.json'
  if request.exists():
   q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q['sequence']
   if q.get('quit'):os._exit(0)
   for ev in q.get('events',[]):bpy.context.window.event_simulate(**ev)
   return .8
  if generation_running():return .1
  state={'sequence':sequence,'file':bpy.data.filepath,'preserved':True,'reopened':False}
  if bpy.data.filepath:
   assert Path(bpy.data.filepath).resolve()==sample.resolve()
   scene=next(s for s in bpy.data.scenes if load_environment(s));e,c=load_environment(scene),load_city(scene)
   raw={k:hashlib.sha256((scene.get(k) or '').encode()).hexdigest() for k in saved['raw_hashes']};assert raw==saved['raw_hashes']
   assert not reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(e.building_id))
   assert not reconcile(c.plan(e.data['frames']),CityAdapter(scene).bindings(c.building_id))
   for bid in c.data['designs']:
    assert load_plan(bid).input_hash==load_blueprint(bid).hash
    assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
   keys=[]
   for entry in load_environment_plan(scene).components:
    if any(entry.component['semantic'].startswith('fence:'+fid+':') for fid,f in e.data['fences'].items() if f.get('shared')):
     obs=[o for o in scene.objects if o.get('bc_environment_component')==entry.component_id];assert len(obs)==1;o=obs[0]
     keys.append(digest([list(map(list,o.matrix_world)),[list(v.co) for v in o.data.vertices],[list(p.vertices) for p in o.data.polygons]]))
   assert len(keys)==len(set(keys))
   assert all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None))
   state.update(reopened=True,version=building_creator.bl_info['version'],loaded_path=building_creator.__file__,all_loaded_modules_installed=True,raw_hashes=raw,all_reconciliations_empty=True,blueprint_plan_input_hashes_match=True,parcels=len(e.data['parcels']),placements=len(c.data['placements']),designs=len(c.data['designs']),shared_fences=sum(bool(f.get('shared')) for f in e.data['fences'].values()),shared_actual_parts=len(keys),shared_actual_mesh_duplicates=0,source_sha256=json.loads((O.parent/'regions-source.json').read_text())['source_sha256'])
   (O/'reopen.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
  bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'));(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');return .8
 except Exception:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1,persistent=True)
