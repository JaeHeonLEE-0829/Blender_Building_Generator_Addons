"""Read-only diagnostic of evaluated instances in an owned copy of a sample."""
from pathlib import Path
import sys,os,json,hashlib,traceback,tempfile
O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 assert Path(tempfile.gettempdir()).resolve()==(O/'private-temp').resolve()
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent));import building_creator
 if not building_creator._registered:building_creator.register()
 from building_creator.blender.adapters.environment import load_environment_plan
 sample=O.parent/'ui-road-signs-mount/Signs.blend';sample_hash=hashlib.sha256(sample.read_bytes()).hexdigest()
 with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
 sc=next(s for s in dst.scenes if s.get('bc_environment_document'));bpy.context.window.scene=sc;raw={k:sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document')};sc.view_layers[0].update();dg=sc.view_layers[0].depsgraph
 p=load_environment_plan(sc);expected=0
 for e in p.components:
  if e.geometry_value('kind')=='ENV_SCATTER':expected+=sum(map(len,e.payload['geometry']['groups'].values()))
 counts={};examples=[];resource_instances=0;members={o.as_pointer() for o in sc.objects};visibility_counts={};direct_examples=[]
 for item in dg.object_instances:
  obj=item.object.original;parent=item.parent.original if item.parent else None
  key=('INSTANCE' if item.is_instance else 'DIRECT')+'/'+obj.type+('/scatter_resource' if obj.get('bc_environment_resource') else '')+('/city_parent' if parent and parent.get('bc_city_placement_id') else '')+('/scatter_parent' if parent and parent.get('bc_environment_id') else '')
  counts[key]=counts.get(key,0)+1
  visibility_key=key+('/IN_SCENE' if obj.as_pointer() in members else '/DEPENDENCY_ONLY')+('/SHOW' if item.show_self else '/HIDDEN')+('/hide_render' if obj.hide_render else '')+('/building' if obj.get('bc_building_id') else '')+('/environment' if obj.get('bc_environment_id') else '')
  visibility_counts[visibility_key]=visibility_counts.get(visibility_key,0)+1
  if not item.is_instance and obj.type=='MESH' and len(direct_examples)<5:direct_examples.append({'label_observation_only':obj.name,'in_scene':obj.as_pointer() in members,'show_self':item.show_self,'hide_render':obj.hide_render,'managed_building':bool(obj.get('bc_building_id')),'semantic':obj.get('bc_environment_component')})
  if item.is_instance and obj.get('bc_environment_resource'):
   resource_instances+=1
   if len(examples)<3:examples.append({'object_label_observation_only':obj.name,'parent_label_observation_only':parent.name if parent else None,'position':list(item.matrix_world.translation),'resource_key':obj.get('bc_environment_resource')})
 assert raw=={k:sc.get(k) for k in raw};assert sample_hash==hashlib.sha256(sample.read_bytes()).hexdigest()
 result={'pid':os.getpid(),'source_sha256':json.loads((O.parent/'utility-source.json').read_text())['source_sha256'],'loaded_path':building_creator.__file__,'expected_frozen_plants':expected,'evaluated_resource_instances':resource_instances,'counts':counts,'visibility_counts':visibility_counts,'direct_examples':direct_examples,'examples':examples,'raw_and_original_file_exact':True,'diagnostic_only_not_user_workflow_or_performance_proof':True};(O/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');status=0
except BaseException:(O/'probe-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
