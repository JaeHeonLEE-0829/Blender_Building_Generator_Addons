import json,unittest,sys
from pathlib import Path
from unittest.mock import patch
import bpy
from building_creator.blender import environment_runtime
from building_creator.operators import yards
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.core.industrial_clearance import KEY as USE
from building_creator.core.industrial_service import record,records
from building_creator.core.yards import patches


class IndustrialServiceNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        self.out=Path(sys.argv[sys.argv.index('--')+1]);bpy.ops.wm.open_mainfile(filepath=str(self.out.parent/'ui-vehicle-entry-300/Entry.blend'));self.sc=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=self.sc;environment_runtime._development_regions=frozenset(('INDUSTRIAL',));self.env=load_environment(self.sc);self.city=load_city(self.sc)
        self.pid,self.yid,self.sid=next((pid,y['yard_id'],u['site_id']) for pid,p in self.env.data['parcels'].items() for y in patches(p.get('yard')) if (u:=y.get('extensions',{}).get(USE)) is not None);s=self.sc.bc_environment;s.yard_parcel_id=self.pid;s.yard_selection_id=self.yid;s.yard_action='LINK_SERVICE';s.service_entry_side='LEFT';s.service_loading_side='LEFT';s.service_entry_radius=8.;s.service_loading_radius=8.;s.service_margin=.1
    def tearDown(self):yards.cancel_all();environment_runtime._development_regions=self._prev_dev_regions
    def raw(self):return [self.sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')]
    def preview(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='PREVIEW'),self.sc.bc_environment.message);return yards._drafts[self.sc.as_pointer()]['proposal']

    def test_actual_support_preserved_authorities_typed_group_import_and_explicit_clear(self):
        from building_creator.blender.industrial_service_runtime import safety
        from building_creator.validation.reconciliation import reconcile
        from building_creator.application.commands.village import group_existing,capture,merge
        from building_creator.blender.adapters.execution import load_blueprint
        raw=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);q=self.preview();self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());bpy.ops.building_creator.yard_edit(action='CANCEL');self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));q=self.preview();desired=q['environment'].dumps();self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='APPLY'),self.sc.bc_environment.message);d=load_environment(self.sc);plan=load_environment_plan(self.sc);self.assertEqual(desired,self.sc['bc_environment_document']);self.assertEqual(raw[2:],self.raw()[2:]);self.assertEqual(self.env.data['sites'],d.data['sites']);self.assertEqual(self.env.data['roads'],d.data['roads']);self.assertFalse(reconcile(plan,EnvironmentAdapter(self.sc).bindings(d.building_id)))
        result=safety(self.sc,d,plan);self.assertEqual(1,len(result));metrics={k:v for k,v in result[0].items() if k not in ('floor','route')};self.assertTrue(metrics['continuous_BOX_and_G1_route']);(self.out/'actual-service.json').write_text(json.dumps(metrics,indent=2),encoding='utf8')
        # Model-only GROUP/import uses actual saved Blueprint Text references.
        # It does not claim an actual native materialization of the import.
        bps={key:load_blueprint(key) for key in self.city.data['designs']};self.assertTrue(all(bps.values()));grouped,town,owner=group_existing(d,self.city,'Explicit service',_development_regions=('INDUSTRIAL',));bundle=capture(grouped,town,owner,bps,include_connections=True);independent,city,blueprints,new_owner=merge(grouped,town,bundle,[400.,0.,0.]);incoming=[(pid,y,u,v) for pid,y,u,v in records(independent.data) if independent.data['parcels'][pid]['owner_id']==new_owner];self.assertEqual(1,len(incoming));self.assertNotEqual(self.sid,incoming[0][2]['site_id']);self.assertEqual(next(records(d.data))[2]['asset_binding'],incoming[0][2]['asset_binding']);self.assertEqual(next(records(d.data))[3]['surface'],incoming[0][3]['surface']);(self.out/'typed-model-import.json').write_text(json.dumps({'passed':True,'model_only_not_native_import':True,'original_scene_unchanged':desired==self.sc['bc_environment_document'],'mapped_site_id':incoming[0][2]['site_id'],'exact_local_capture_and_Asset_binding':True}),encoding='utf8')
        self.sc.bc_environment.yard_action='CLEAR_LINK';q=self.preview();self.assertEqual({'FINISHED'},bpy.ops.building_creator.yard_edit(action='APPLY'),self.sc.bc_environment.message);old=json.loads(raw[1]);from building_creator.core.contracts.generation import PlannedComponent
        self.assertEqual({cid:PlannedComponent(cid,p).hash for cid,p in old['components']},{e.component_id:e.hash for e in load_environment_plan(self.sc).components})

    def test_actual_obstacle_unknown_attachment_lock_and_stale_input_block(self):
        raw=self.raw();mesh=bpy.data.meshes.new('Owned service obstruction');mesh.from_pydata([[-.25,-.25,0],[.25,-.25,0],[.25,.25,0],[-.25,.25,0]],[],[[0,1,2,3]]);obj=bpy.data.objects.new('Preserved user resource beside entry',mesh);self.sc.collection.objects.link(obj);obj.location=(61.,40.,2.);self.sc.view_layers[0].update();self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='PREVIEW'));self.assertIn('사용자 자원',self.sc.bc_environment.message);self.assertEqual(raw,self.raw());yards.cancel_all();bpy.data.objects.remove(obj,do_unlink=True);bpy.data.meshes.remove(mesh)
        entry=next(e for e in load_environment_plan(self.sc).components if e.component['semantic']=='yard:'+self.yid);parent=next(o for o in self.sc.objects if o.get('bc_environment_component')==entry.component_id);child=bpy.data.objects.new('Preserved unknown yard attachment',None);self.sc.collection.objects.link(child);child.parent=parent;child['opaque']={'keep':[1,2]};ids=inventory();self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='PREVIEW'));self.assertIn('부착물',self.sc.bc_environment.message);self.assertEqual(ids,inventory());self.assertEqual(parent.as_pointer(),child.parent.as_pointer());self.assertEqual([1,2],list(child['opaque']['keep']));bpy.data.objects.remove(child,do_unlink=True)
        parent['bc_locked']=True;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='PREVIEW'));self.assertIn('잠금',self.sc.bc_environment.message);del parent['bc_locked'];self.assertEqual(raw,self.raw());self.preview();self.sc.bc_environment.service_entry_radius=8.2;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='APPLY'));self.assertEqual(raw,self.raw())

    def test_reached_persist_cancel_and_injected_failure_restore_raw4_all_ids_facts(self):
        from building_creator.application.services.transaction import Cancelled,TransactionFailure
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        raw=self.raw();ids=inventory();signature=EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id);q=self.preview();reached={'cancel_after_persist':False,'injected_after_persist':False}
        def cancelled():
            changed=self.sc.get('bc_environment_document')!=raw[0];reached['cancel_after_persist']|=changed;return changed
        with self.assertRaises((Cancelled,TransactionFailure)):
            for _ in commit_steps(self.sc,self.env,q['environment'],self.city,q['city'],input_validator=q['validate'],cancelled=cancelled):pass
        self.assertTrue(reached['cancel_after_persist']);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));bpy.ops.building_creator.yard_edit(action='CANCEL');self.preview();original=EnvironmentCityAdapter.persist
        def fail(adapter,*a,**kw):
            original(adapter,*a,**kw);reached['injected_after_persist']=True;raise RuntimeError('Explicit service failure after real PERSIST')
        with patch.object(EnvironmentCityAdapter,'persist',fail):self.assertEqual({'CANCELLED'},bpy.ops.building_creator.yard_edit(action='APPLY'))
        self.assertTrue(reached['injected_after_persist']);self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(self.sc).snapshot_signature(self.env.building_id));(self.out/'persist-evidence.json').write_text(json.dumps(reached),encoding='utf8')
