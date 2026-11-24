"""One observational reproduction; retain the failure, never bypass validation."""
from pathlib import Path
import sys,json,os,traceback,unittest,tempfile
R=Path(r'D:\blender_background_generator_addon');O=Path(sys.argv[sys.argv.index('--')+1]);status=1
try:
 import bpy
 installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'));sys.path[:0]=[str(installed),str(R/'tests/integration'),str(R/'tests'),str(R/'tests/unit')]
 import building_creator
 from test_road_crossings_native import RoadCrossingsNative
 from test_streetlight_native import snapshots
 from test_ground_modes import inventory
 from building_creator.blender import road_crossing_runtime as runtime
 from building_creator.blender.adapters.environment import load_environment
 from building_creator.core.road_junctions import basis,position,coordinates
 from building_creator.core.road_crossings import known,layout
 from building_creator.core.frames import point
 from array import array
 from mathutils import Matrix,Euler,Vector
 original=runtime.contacts
 def traced(scene,document,plan,**kwargs):
  try:return original(scene,document,plan,**kwargs)
  except ValueError:
   report=[]
   for jid,j in document.data.get('road_junctions',{}).items():
    if not j.get('crossings'):continue
    sampler=runtime.surface(scene,document,plan,jid,planned=kwargs.get('planned',False),accepted=kwargs.get('accepted'));frame=document.data['frames'][j['frame_id']];u,v=basis(document.data,j)
    entry=next(e for e in plan.components if e.component['semantic']=='junction:'+jid);g=entry.payload['geometry'];obj=next(o for o in scene.objects if o.get('bc_environment_component')==entry.component_id);matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4();coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords)
    for child in j['crossings'].values():
     if not known(child):continue
     item=layout(document.data,j,child);world=[point(frame,p) for p in item['frame_polygon']];samples=list(sampler.contact_points(world));bad=[]
     for along in (0,-item['band']/2+1e-4,item['band']/2-1e-4):
      for across in (-item['span'],-item['half']-item['ramp']/2,-item['half'],0,item['half'],item['half']+item['ramp']/2,item['span']):
       local=position(*[item['center'][k]+along*item['axis'][k]+across*item['normal'][k] for k in (0,1)],j['center'][2],j['center'],u,v);samples.append(point(frame,local)[:2])
     for x,y in samples:
      local=point(frame,[x,y,0],inverse=True);q=coordinates(local,j['center'],u,v);delta=[q[k]-item['center'][k] for k in (0,1)];along=sum(delta[k]*item['axis'][k] for k in (0,1));across=abs(sum(delta[k]*item['normal'][k] for k in (0,1)))
      if abs(along)>=item['band']/2-1e-6:continue
      expected=j['center'][2]+frame['origin'][2]+.15*max(0,min(1,(across-item['half'])/item['ramp']));actual=sampler(x,y)
      if abs(actual-expected)>.001:bad.append({'world':[x,y],'local':local,'along':along,'side_distance_m':item['band']/2-abs(along),'across':across,'expected_height':expected,'actual_height':actual,'difference':actual-expected})
     report.append({'junction_id':jid,'crossing_id':child['crossing_id'],'frame':frame,'vertices_exact_float32':coords.tobytes()==array('f',[x for p in g['vertices'] for x in p]).tobytes(),'faces_exact':[list(p.vertices) for p in obj.data.polygons]==g['faces'],'native_matrix_exact':tuple(map(tuple,obj.matrix_world))==tuple(map(tuple,matrix)),'native_matrix':list(map(list,obj.matrix_world)),'expected_matrix':list(map(list,matrix)),'bad_samples':bad})
   (O/'frame-contact-trace.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');raise
 runtime.contacts=traced
 class Observed(RoadCrossingsNative):
  def publish(self,p,**kwargs):
   before=self.state();physical=snapshots(self.scene);resources=inventory();old=load_environment(self.scene);changed=old is not None and old.data['frames']!=p['environment'].data['frames']
   try:return super().publish(p,**kwargs)
   except Exception:
    if changed:
     proof={'raw_exact':before==self.state(),'native_facts_exact':physical==snapshots(self.scene),'resource_ID_inventory_exact':resources==inventory()};(O/'failed-frame-rollback.json').write_text(json.dumps(proof,indent=2),encoding='utf8')
    raise
 result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Observed('test_crossing_opaque_native_properties_and_rigid_frame_mesh_reuse')]))
 m=json.loads((R/'.local/environment-v1/full-goal-20261025/crossings-source.json').read_text(encoding='utf8'));(O/'result.json').write_text(json.dumps({'feature_passed':result.wasSuccessful(),'source_sha256':m['source_sha256'],'diagnostic_only':True,'validation_not_bypassed':True,'loaded_path':building_creator.__file__},indent=2),encoding='utf8');status=0 if result.wasSuccessful() else 1
except BaseException:
 (O/'driver-error.txt').write_text(traceback.format_exc(),encoding='utf8');traceback.print_exc()
finally:sys.stdout.flush();sys.stderr.flush();os._exit(status)
