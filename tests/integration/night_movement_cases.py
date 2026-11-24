"""Finite correctness audit, not a benchmark; installed runtime, private scene."""
from pathlib import Path
import sys,json,hashlib,unittest,os
R=Path(r'C:\blender_background_generator_addon');O=R/'.local/environment-v1/night-20261025';O.mkdir(exist_ok=True)
sys.path[:0]=[r'C:\Users\pllop\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons',str(R/'tests/integration'),str(R/'tests')]
import bpy,building_creator
from test_parcel_movement_native import ParcelMovementNativeTests,snapshots
from building_creator.blender.parcel_movement import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import planned_surface
from building_creator.blender.environment_runtime import prepare_environment
from building_creator.blender.village_runtime import inventory
from building_creator.core.fences import layout
from building_creator.core.frames import point
from building_creator.blender.ground_sources import mesh_snapshot,value_surface
from mathutils import Matrix,Euler,Vector

class Cases(ParcelMovementNativeTests):
 def actual_plan_surface(self,document,plan,gid):
  vertices=[];faces=[]
  for entry in plan.components:
   if not entry.component['semantic'].startswith('terrain:'+gid+':'):continue
   g=entry.payload['geometry'];m=bpy.data.meshes.new('NIGHT contact diagnostic mesh');m.from_pydata(g['vertices'],[],g['faces']);m.update();ob=bpy.data.objects.new(m.name,m);self.scene.collection.objects.link(ob)
   frame=g.get('frame',{'origin':[0,0,0],'yaw':0});ob.matrix_world=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4();self.scene.view_layers[0].update()
   captured,_=mesh_snapshot(self.scene,ob);offset=len(vertices);vertices.extend(captured['vertices']);faces.extend([[offset+i for i in t] for t in captured['triangles']]);bpy.data.objects.remove(ob,do_unlink=True);bpy.data.meshes.remove(m)
  return value_surface(vertices,faces)
 def run_cases(self,label):
  env=load_environment(self.scene);old=load_environment_plan(self.scene);before=self.state();native=snapshots(self.scene);ids=inventory();settings=self.scene.bc_environment
  gid=env.data['parcels'][settings.move_parcel_id]['ground_id'];old_surface=planned_surface(self.scene,env,old,gid);rows=[]
  for mode,delta in [('HOUSE',[.17,0]),('HOUSE',[-.23,.11]),('HOUSE',[.73,0]),('HOUSE',[1.6,0]),('PARCEL',[.17,0]),('PARCEL',[.73,0]),('PARCEL',[1,0]),('PARCEL',[1.37,.19]),('PARCEL',[2.37,0])]:
   settings.move_mode=mode;settings.move_delta=delta;q=proposal(self.scene);row={'mode':mode,'delta':delta,'blocked':q['blocked'],'reasons':q['report']['reasons']}
   if q['environment'].to_dict()!=env.to_dict():
    desired,_=prepare_environment(q['environment'],env,old);value=planned_surface(self.scene,q['environment'],desired,gid);actual=self.actual_plan_surface(q['environment'],desired,gid);changes=[]
    for fid in q['report']['fence_ids']:
     f=q['environment'].data['fences'][fid];frame=q['environment'].data['frames'][f['frame_id']]
     for part in layout(q['environment'].data,f):
      queries=[part['a'],[(part['a'][i]+part['b'][i])/2 for i in (0,1)],part['b'],*part['footprint']]
      for i,p in enumerate(queries):
       x,y=point(frame,p)[:2];z=actual(x,y)-frame['origin'][2];expected=f['samples'][part['part_id']][i]
       changes.append({'part_id':part['part_id'],'query':i,'xy':[x,y],'protected':expected,'actual':z,'desired_plan':value(x,y)-frame['origin'][2],'delta':z-expected})
    changes.sort(key=lambda v:abs(v['delta']),reverse=True);row['largest_fence_contact_changes']=changes[:3];row['max_actual_vs_planned_error']=max((abs(v['actual']-v['desired_plan']) for v in changes),default=0)
   self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(ids,inventory());rows.append(row)
  return {'label':label,'cases':rows,'diagnosis_observational_raw_resources_exact':True}
 def test_night_fractional_cases(self):
  parcel,site,pid=self.fixture();sets=[self.run_cases('64m flat authored terrain')]
  # Exercise an allowed non-grid HOUSE delta through the real transaction.
  self.scene.bc_environment.move_mode='HOUSE';self.scene.bc_environment.move_delta=(.17,0);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health()
  finalhash={k:hashlib.sha256((self.scene.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')}
  result={'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'source_sha256':json.loads((R/'.local/environment-v1/b1-parcel-movement-0823/final-source.json').read_text())['source_sha256'],'sets':sets,'non_grid_HOUSE_commit_passed':True,'committed_raw_hashes':finalhash,'formal_performance':False}
  (O/'unit1-fractional-cases.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')

result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Cases('test_night_fractional_cases')]))
sys.stdout.flush();sys.stderr.flush();os._exit(0 if result.wasSuccessful() else 1)
