"""Installed bundle application/recovery. Real renderer/UI are separate proofs."""
from pathlib import Path
from unittest.mock import patch
import bpy,unittest,tempfile,time,hashlib
from building_creator.blender import runtime,thumbnail_jobs,preset_browser_index
from building_creator.blender.village_runtime import inventory,commit_steps,verify_capture
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.persistence import villages
from building_creator.application.commands.village import capture,merge
from building_creator.validation.reconciliation import reconcile

def drain(it):
    for state in it:
        if state=='WAIT':time.sleep(.001)

class VillageBundlesNative(unittest.TestCase):
    def setUp(self):
        self.old=bpy.context.window.scene;self.before=inventory();self.scene=bpy.data.scenes.new('Private village bundles');bpy.context.window.scene=self.scene
        self.root=Path(tempfile.mkdtemp(prefix='owned-village-library-',dir=tempfile.gettempdir()))
    def tearDown(self):
        from building_creator.operators.village import cancel_all
        from building_creator.operators.environment import cancel_all as cancel_environment
        cancel_all();cancel_environment();thumbnail_jobs.cancel_all();preset_browser_index.shutdown();bpy.context.window.scene=self.old
        added=[v for kind,known in self.before.items() for v in getattr(bpy.data,kind) if v.as_pointer() not in known]
        if added:bpy.data.batch_remove(added)
        runtime.lifecycle()
    def publish(self,e,c,**kw):
        with runtime.MutationGuard():drain(commit_steps(self.scene,load_environment(self.scene),e,load_city(self.scene),c,**kw))
    def raw(self):return tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document'))
    def shared(self):
        from test_shared_fences import fixture,create
        e,c,ids=fixture();q=create(e,c,ids);self.assertFalse(q['blocked'],q['report']);e=q['environment'];self.publish(e,c);owner=e.data['parcels'][ids[0]]['owner_id'];return e,c,owner
    def test_village_provider_reads_actual_file_previews_cancels_and_applies_same_IDs(self):
        e,c,owner=self.shared();verify_capture(self.scene,e,c);p=villages.write(self.root/'actual.bcvillage.json',capture(e,c,owner,{}));before=self.raw();native=inventory();self.scene.cursor.location=(150,0,0)
        with patch.object(villages,'directory',return_value=self.root),patch.object(thumbnail_jobs,'village') as enqueue:
            lib=preset_browser_index.get_library('VILLAGE',self.scene);lib.poll();self.assertEqual(1,len(lib.items));self.assertTrue(enqueue.called);item=next(iter(lib.items.values()));self.assertEqual(str(p),item['path'])
            preset_browser_index.activate(lib,item,bpy.context)
        from building_creator.operators.village import _drafts
        draft=_drafts[self.scene.as_pointer()];planned=draft['result'][0].dumps();self.assertEqual(before,self.raw());self.assertEqual(native,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.raw());self.assertEqual(native,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(p)));planned=_drafts[self.scene.as_pointer()]['result'][0].dumps()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(planned,load_environment(self.scene).dumps());self.assertEqual(2,len(load_environment(self.scene).data['fences']));self.assertFalse(_drafts)
        self.assertFalse(reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(e.building_id)));verify_capture(self.scene,load_environment(self.scene),load_city(self.scene))
    def test_owner_attachment_delete_after_persist_failure_restores_both_villages(self):
        from test_facilities import fixture,FLAT
        from building_creator.application.commands.facilities import propose
        from building_creator.application.commands.village import remove
        e,c,owner,region=fixture()
        q=propose(e,c,region,'CREATE',position=[20,30],surface_triangles=FLAT)
        self.assertFalse(q['blocked'],q['report']);e=q['environment']
        e,c,_,other=merge(e,c,capture(e,c,owner,{}),[200,0,0])
        self.publish(e,c)
        raw=self.raw();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects}
        d,t,_=remove(e,c,owner,True,remove_owned_attachments=True)
        persist=EnvironmentAdapter.persist
        def fail_after_native_deletion(adapter,*args):
            persist(adapter,*args)
            raise RuntimeError('Injected owned-attachment publication failure')
        with patch.object(EnvironmentAdapter,'persist',fail_after_native_deletion),self.assertRaises(Exception):
            self.publish(d,t)
        self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        verify_capture(self.scene,load_environment(self.scene),load_city(self.scene))
        self.assertIn(other,load_environment(self.scene).data['villages'])

    def test_village_import_phase_apply_and_persist_faults_restore_exact_resources_and_raw(self):
        e,c,owner=self.shared();preset=capture(e,c,owner,{});d,t,_,_=merge(e,c,preset,[150,0,0]);raw=self.raw();ids=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects}
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Owned village fault '+phase)
            with self.assertRaises(Exception):self.publish(d,t,fault=fault)
            self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        original=EnvironmentAdapter.apply
        def failed(adapter,change,context):original(adapter,change,context);raise RuntimeError('Owned native write fault')
        with patch.object(EnvironmentAdapter,'apply',failed),self.assertRaises(Exception):self.publish(d,t)
        self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
        persist=EnvironmentAdapter.persist
        def failed_publish(adapter,*args):persist(adapter,*args);raise RuntimeError('Owned publication fault')
        with patch.object(EnvironmentAdapter,'persist',failed_publish),self.assertRaises(Exception):self.publish(d,t)
        self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());verify_capture(self.scene,e,c)
    def test_village_changed_source_rejects_apply_but_cancel_and_existing_source_remain(self):
        e,c,owner=self.shared();p=villages.write(self.root/'changed.bcvillage.json',capture(e,c,owner,{}));raw=self.raw();ids=inventory();self.scene.cursor.location=(150,0,0)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(p)));p.write_bytes(p.read_bytes()+b'\n ')
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        bpy.ops.building_creator.village(action='CANCEL');self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        saved=p.read_bytes()
        with self.assertRaises(FileExistsError):villages.write(p,capture(e,c,owner,{}))
        self.assertEqual(saved,p.read_bytes())
    def test_village_scene_owned_wire_bundle_produces_four_native_curves_per_copy(self):
        from test_utility_connections import fixture
        from building_creator.core.utility_connections import create
        e,c,ids=fixture();span=create(e.data,*ids);e=e.edited(lambda d:(d.update(version='1.20.0'),d.setdefault('utility_spans',{}).__setitem__(span['span_id'],span)));self.publish(e,c);owner=e.data['facilities'][ids[0]]['owner_id']
        p=capture(e,c,owner,{},include_connections=True);d,t,_,_=merge(e,c,p,[150,0,0],.3);self.publish(d,t)
        curves=[o for o in self.scene.objects if o.type=='CURVE'];self.assertEqual(8,len(curves));self.assertTrue(all(len(o.data.splines[0].points)==33 for o in curves));self.assertEqual(2,len(d.data['utility_spans']));verify_capture(self.scene,d,t)
    def test_village_cached_document_validation_does_not_hide_actual_mesh_edit(self):
        e,c,owner=self.shared();load_environment(self.scene);load_environment(self.scene)
        obj=next(o for o in self.scene.objects if o.type=='MESH' and o.get('bc_environment_component'));co=obj.data.vertices[0].co.copy();obj.data.vertices[0].co.x+=.03125
        try:
            with self.assertRaisesRegex(ValueError,'수정'):verify_capture(self.scene,load_environment(self.scene),c)
        finally:obj.data.vertices[0].co=co
        verify_capture(self.scene,e,c)
