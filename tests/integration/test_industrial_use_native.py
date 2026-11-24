import math,json,unittest
from pathlib import Path
from unittest.mock import patch
import bpy
from building_creator.blender import environment_runtime
from building_creator.operators import environment,yards
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.core.yards import patches
from building_creator.core.industrial_clearance import KEY,zones
from building_creator.assets.industrial_vehicle import KIND,resolve


class IndustrialUseNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        prev=environment_runtime._development_regions
        try:
            cls.out=Path(sys.argv[sys.argv.index('--')+1]);cls.path=cls.out/'Native-industrial-base.blend';sc=bpy.data.scenes.new('Industrial operational space native');bpy.context.window.scene=sc
            environment_runtime._development_regions=frozenset(('INDUSTRIAL',));s=sc.bc_environment;s.development_kind='INDUSTRIAL';s.size=256;s.industrial_factory_offset=10
            assert bpy.ops.building_creator.environment(action='PREVIEW')=={'FINISHED'},s.message
            assert bpy.ops.building_creator.environment(action='APPLY')=={'FINISHED'},s.message
            bpy.ops.wm.save_as_mainfile(filepath=str(cls.path),check_existing=False)
        finally:
            environment_runtime._development_regions=prev

    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        bpy.ops.wm.open_mainfile(filepath=str(self.path));self.sc=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.sc;environment_runtime._development_regions=frozenset(('INDUSTRIAL',));self.env=load_environment(self.sc);self.city=load_city(self.sc);self.pid,p=next(iter(self.env.data['parcels'].items()));self.yard=patches(p['yard'])[0];sid=next(k for k,v in self.env.data['sites'].items() if v.get('parcel_id')==self.pid);f=next(f for f in self.env.data['fences'].values() if f.get('parcel_id')==self.pid)
        lo,hi=min(v[0] for v in self.yard['polygon']),max(v[0] for v in self.yard['polygon']);front=min(v[1] for v in self.yard['polygon']);value={'version':'1.0.0','vehicle_kind':KIND,'asset_binding':resolve()['binding'],'turn_center':[0,0],'turn_radius':8.,'loading_center':[0,0],'loading_length':10.,'loading_width':4.,'loading_yaw':math.pi/2};radius=zones(value)['outer_radius']
        s=self.sc.bc_environment;s.yard_parcel_id=self.pid;s.yard_selection_id=self.yard['yard_id'];s.yard_action='SERVICE';s.industrial_site_id=sid;s.industrial_gate_id=f['gate']['gate_id'];s.industrial_turn_center=(lo+radius+.5,front+radius+.5);s.industrial_turn_radius=8;s.industrial_loading_center=(hi-2.5,front+radius+.5);s.industrial_loading_length=10;s.industrial_loading_width=4;s.industrial_loading_yaw=90

    def tearDown(self):yards.cancel_all();environment.cancel_all();environment_runtime._development_regions=self._prev_dev_regions
    def raw(self):return [self.sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')]
    def preview(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='PREVIEW'),self.sc.bc_environment.message)
        return yards._drafts[self.sc.as_pointer()]['proposal']

    def test_actual_paint_only_selected_yard_preservation_load_remove_and_exact_cancel(self):
        from building_creator.validation.reconciliation import reconcile
        from building_creator.blender.yard_runtime import contacts,service_contacts
        raw=self.raw();ids=inventory();before=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);q=self.preview();self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='CANCEL'));self.assertEqual(before,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id))
        q=self.preview();desired=q['environment'].dumps();self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='APPLY'),self.sc.bc_environment.message);self.assertEqual(desired,self.sc['bc_environment_document']);env=load_environment(self.sc);plan=load_environment_plan(self.sc);entry=next(e for e in plan.components if e.component['semantic']=='yard:'+self.yard['yard_id']);g=entry.payload['geometry'];obj=next(o for o in self.sc.objects if o.get('bc_environment_component')==entry.component_id)
        self.assertGreater(len(obj.data.vertices),g['industrial_paint_start']);self.assertEqual(len(g['faces']),len(obj.data.polygons));self.assertTrue(any(p.material_index==1 for p in obj.data.polygons));self.assertFalse(reconcile(plan,EnvironmentAdapter(self.sc).bindings(env.building_id)));contacts(self.sc,env,plan);service_contacts(self.sc,env);self.assertEqual(raw[2:],self.raw()[2:])
        for key in env.data:
            if key not in ('parcels','version','revision'):self.assertEqual(self.env.data[key],env.data[key],key)
        self.sc.bc_environment.industrial_turn_radius=12;self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='LOAD'));self.assertEqual(8.,self.sc.bc_environment.industrial_turn_radius)
        self.sc.bc_environment.yard_action='CLEAR_SERVICE';q=self.preview();self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='APPLY'));self.assertEqual(self.env.data['parcels'],load_environment(self.sc).data['parcels'])

    def test_persist_cancel_and_failure_restore_all_documents_resources_and_actual_facts(self):
        from building_creator.application.services.transaction import Cancelled,TransactionFailure
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        raw=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);q=self.preview()
        with self.assertRaises((Cancelled,TransactionFailure)):
            for _ in commit_steps(self.sc,self.env,q['environment'],self.city,q['city'],input_validator=q['validate'],cancelled=lambda:self.sc.get('bc_environment_document')!=raw[0]):pass
        self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.yard_edit(action='CANCEL')
        self.preview();persist=EnvironmentCityAdapter.persist
        def failure(adapter,*args,**kw):persist(adapter,*args,**kw);raise RuntimeError('Industrial use PERSIST after real marked-yard materialization')
        with patch.object(EnvironmentCityAdapter,'persist',failure):self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='APPLY'))
        self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id))

    def test_actual_gate_lock_user_obstacle_and_stale_inputs_block(self):
        s=self.sc.bc_environment;raw=self.raw();q=self.preview();use=q['report']['after']['extensions'][KEY];f=next(v for v in self.env.data['fences'].values() if v.get('gate',{}).get('gate_id')==use['gate_id']);bpy.ops.building_creator.yard_edit(action='CANCEL')
        from building_creator.core.fences import layout
        part=next(v for v in layout(self.env.data,f) if v['role'] in ('SLIDE','SWING'));entry=next(e for e in load_environment_plan(self.sc).components if e.geometry_value('fence_part')==part['part_id']);obj=next(o for o in self.sc.objects if o.get('bc_environment_component')==entry.component_id)
        obj['bc_locked']=True;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='PREVIEW'));del obj['bc_locked'];self.assertEqual(raw,self.raw())
        mesh=bpy.data.meshes.new('Explicit user obstacle');mesh.from_pydata([[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]],[],[[0,1,2,3]]);obstacle=bpy.data.objects.new('Preserved user overhead obstacle',mesh);self.sc.collection.objects.link(obstacle);obstacle.location=(*s.industrial_turn_center,2.);self.sc.view_layers[0].update()
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='PREVIEW'));self.assertIn('사용자 자원',s.message);self.assertEqual(raw,self.raw());self.assertIn(obstacle,self.sc.objects[:]);bpy.data.objects.remove(obstacle,do_unlink=True);bpy.data.meshes.remove(mesh)
        self.preview();s.industrial_loading_width=4.1;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='APPLY'));self.assertEqual(raw,self.raw())
