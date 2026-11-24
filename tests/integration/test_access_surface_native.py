import json,unittest
from pathlib import Path
from unittest.mock import patch
import bpy
from building_creator.blender import environment_runtime
from building_creator.operators import parcel_movement
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.core.access_surface import KEY,profile


class AccessSurfaceNative(unittest.TestCase):
    def setUp(self):
        import sys
        self._prev_dev_regions=environment_runtime._development_regions
        self.out=Path(sys.argv[sys.argv.index('--')+1]);path=self.out.parent/'ui-industrial-use-295/Industrial.blend'
        bpy.ops.wm.open_mainfile(filepath=str(path));self.sc=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.sc;environment_runtime._development_regions=frozenset(('INDUSTRIAL',));self.env=load_environment(self.sc);self.city=load_city(self.sc)
        self.sid,site=next((k,s) for k,s in self.env.data['sites'].items() if min(p[0] for p in s['polygon'])>0);self.pid=site['parcel_id'];self.fid,f=next((k,v) for k,v in self.env.data['fences'].items() if v.get('parcel_id')==self.pid)
        s=self.sc.bc_environment;s.move_mode='ACCESS_SURFACE';s.move_parcel_id=self.pid;s.reconnect_site_id=self.sid;s.reconnect_gate_id=f['gate']['gate_id'];s.access_vehicle_width=3.2;s.access_vehicle_end=2;s.access_vehicle_transition=3.

    def tearDown(self):parcel_movement.cancel_all();environment_runtime._development_regions=getattr(self,'_prev_dev_regions',environment_runtime._development_regions)
    def raw(self):return [self.sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')]
    def preview(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'),self.sc.bc_environment.message);q=parcel_movement._drafts[self.sc.as_pointer()];self.assertFalse(q['blocked'],q['report']['reasons']);return q

    def test_actual_road_seam_closed_slab_unchanged_protections_and_width_edit(self):
        from building_creator.validation.reconciliation import reconcile
        from building_creator.blender.access_runtime import safety
        from building_creator.core.ground_surface import mesh_height
        from building_creator.blender.road_crossing_runtime import verified_mesh
        before=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);q=self.preview();self.assertEqual(before,self.raw());self.assertEqual(ids,inventory());self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='CANCEL'));self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id))
        q=self.preview();desired=q['environment'].dumps();self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='APPLY'),self.sc.bc_environment.message);self.assertEqual(desired,self.sc['bc_environment_document']);env=load_environment(self.sc);plan=load_environment_plan(self.sc);self.assertFalse(reconcile(plan,EnvironmentAdapter(self.sc).bindings(env.building_id)));self.assertEqual(before[2:],self.raw()[2:]);s=env.data['sites'][self.sid]
        self.assertEqual(self.env.data['sites'][self.sid]['access'][-3:],s['access'][-3:]);self.assertEqual(self.env.data['fences'][self.fid]['samples'],env.data['fences'][self.fid]['samples']);self.assertEqual(self.env.data['fences'][self.fid]['gate'],env.data['fences'][self.fid]['gate']);safety(self.sc,self.env,env,plan,q['report'],actual=True)
        def observed_surface(semantic):
            entry=next(e for e in plan.components if e.component['semantic']==semantic);obj=verified_mesh(self.sc,env,entry,subject='차량 진입 실제 접합');vertices=[list(obj.matrix_world@v.co) for v in obj.data.vertices];triangles=[]
            for face in obj.data.polygons:
                for i in range(1,len(face.vertices)-1):
                    t=[face.vertices[0],face.vertices[i],face.vertices[i+1]];a,b,c=[vertices[j] for j in t]
                    if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-9:triangles.append(t)
            return {'vertices':vertices,'triangles':triangles}
        site_mesh=observed_surface('site:'+self.sid);road_mesh=observed_surface('road:'+profile(s)['road_id']);a=s['access'][0];errors=[]
        for dx in (-1.5,0,1.5):errors.append(abs(mesh_height(site_mesh,a[0]+dx,a[1])-mesh_height(road_mesh,a[0]+dx,a[1])))
        self.assertLessEqual(max(errors),.001)
        self.sc.bc_environment.access_vehicle_width=3.5;self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='LOAD_ACCESS_SURFACE'));self.assertAlmostEqual(3.2,self.sc.bc_environment.access_vehicle_width,places=5);self.assertEqual(3,self.sc.bc_environment.access_vehicle_end);self.sc.bc_environment.access_vehicle_width=3.3;q2=self.preview();self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='APPLY'),self.sc.bc_environment.message);self.assertEqual(s['access'],load_environment(self.sc).data['sites'][self.sid]['access'])
        (self.out/'actual-seam.json').write_text(json.dumps({'max_road_slab_seam_m':max(errors),'road_gate_site_ids':[profile(s)['road_id'],profile(s)['gate_id'],self.sid],'door_gate_heights_preserved':True,'scope':'actual explicit paving, not a connected vehicle maneuver route'},indent=2),encoding='utf8')

    def test_persist_cancel_failure_restore_raw_plans_all_ids_and_actual_facts(self):
        from building_creator.application.services.transaction import Cancelled,TransactionFailure
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        raw=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);q=self.preview();reached={'cancel_after_persist':False,'injected_after_persist':False}
        def cancelled():
            changed=self.sc.get('bc_environment_document')!=raw[0]
            reached['cancel_after_persist']|=changed
            return changed
        with self.assertRaises((Cancelled,TransactionFailure)):
            for _ in commit_steps(self.sc,self.env,q['environment'],self.city,q['city'],input_validator=q['validate'],cancelled=cancelled):pass
        self.assertTrue(reached['cancel_after_persist']);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.parcel_movement(action='CANCEL');self.preview();persist=EnvironmentCityAdapter.persist
        def failure(adapter,*args,**kw):
            persist(adapter,*args,**kw);reached['injected_after_persist']=True
            raise RuntimeError('Vehicle slab PERSIST after actual materialization')
        with patch.object(EnvironmentCityAdapter,'persist',failure):self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_movement(action='APPLY'))
        self.assertTrue(reached['injected_after_persist']);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));(self.out/'persist-evidence.json').write_text(json.dumps(reached),encoding='utf8')

    def test_actual_gate_lock_user_obstacle_and_stale_width_block(self):
        from building_creator.core.fences import layout
        s=self.sc.bc_environment;raw=self.raw();f=self.env.data['fences'][self.fid];part=next(v for v in layout(self.env.data,f) if v['role'] in ('SLIDE','SWING'));entry=next(e for e in load_environment_plan(self.sc).components if e.geometry_value('fence_part')==part['part_id']);obj=next(o for o in self.sc.objects if o.get('bc_environment_component')==entry.component_id)
        obj['bc_locked']=True;self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'));self.assertTrue(parcel_movement._drafts[self.sc.as_pointer()]['blocked']);del obj['bc_locked'];bpy.ops.building_creator.parcel_movement(action='CANCEL');self.assertEqual(raw,self.raw())
        mesh=bpy.data.meshes.new('Preserved explicit obstacle');mesh.from_pydata([[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]],[],[[0,1,2,3]]);obstacle=bpy.data.objects.new('Preserved user overhead at vehicle approach',mesh);self.sc.collection.objects.link(obstacle);obstacle.location=(64,10,2);self.sc.view_layers[0].update();self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'));q=parcel_movement._drafts[self.sc.as_pointer()];self.assertTrue(q['blocked']);self.assertIn('사용자 자원',' / '.join(q['report']['reasons']));self.assertEqual(raw,self.raw());bpy.ops.building_creator.parcel_movement(action='CANCEL');bpy.data.objects.remove(obstacle,do_unlink=True);bpy.data.meshes.remove(mesh)
        self.preview();s.access_vehicle_width=3.3;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.parcel_movement(action='APPLY'));self.assertEqual(raw,self.raw())
