"""Private Blender scene: actual rigid transforms, atomic rollback and merge."""
from pathlib import Path
import sys,math,unittest,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene,discard_source,create_source
from building_creator.blender.village_runtime import commit_steps,inventory
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.commands.village import group_existing,transform,capture,merge,remove
from building_creator.generators.environment import hillside
from building_creator.core.city import CityDocument
from building_creator.core.frames import point
from building_creator.profiles.authoring import create_blueprint


def drain(steps):
    while True:
        try:
            if next(steps)=='WAIT':time.sleep(.001)
        except StopIteration as done:return done.value


class PendingImportTests(unittest.TestCase):
    def test_stale_or_cancelled_requests_cannot_replace_another_preview(self):
        from threading import Event
        from types import SimpleNamespace
        from unittest.mock import patch
        from building_creator.operators import village as operator,environment
        class Scene(dict):
            def as_pointer(self):return id(self)
        class Request:pass
        scene=Scene(bc_environment_document='A',bc_city_document='B')
        scene.cursor=SimpleNamespace(location=(4,6,8))
        scene.bc_environment=SimpleNamespace(village_ground_mode='SELF',ground=None,ground_requested=False)
        request=Request();request._scene=scene
        request.filepath=request._import_filepath='chosen.bcvillage.json'
        request.expected_file_hash=request._import_hash='source'
        request.yaw=request._import_yaw=.2;request._import_stamp=None
        request._task=SimpleNamespace(cancelled=Event(),report=lambda *args,**kw:None)
        request._import_path=request.filepath
        request._import_selection=operator._import_selection(scene)
        request._import_raw=operator._scene_documents(scene)
        request._current_import=lambda:operator.BC_OT_village._current_import(request)
        class Ready:
            def done(self):return True
            def result(self):return {},{'sha256':'source'},{'src':[(0,0,0)]*24},None,None
        class Pool:
            def __init__(self,**kw):pass
            def submit(self,*args):
                if args[0] is not operator._read_outlines:raise AssertionError('Resolved destination before first outline')
                return Ready()
            def shutdown(self,**kw):pass
        key=scene.as_pointer()
        def publish(scene,points,**fields):
            environment._previews[key]=fields
            return fields
        with patch.object(operator,'_active',{request}),patch.object(environment,'_previews',{}),patch.object(operator,'_drafts',{}),patch.object(operator,'ThreadPoolExecutor',Pool),patch.object(environment,'_line_preview',publish):
            steps=operator.BC_OT_village._import_outlines(request,None)
            self.assertEqual(next(steps),'WAIT')
            entry=environment._previews[key]
            self.assertEqual(entry['stage'],'BUILDING_OUTLINES_PENDING')
            self.assertNotIn(key,operator._drafts)
            self.assertTrue(entry['current']())
            scene.cursor.location=(0,0,0)
            self.assertFalse(entry['current']())
            scene.cursor.location=(4,6,8)
            scene['bc_environment_document']='edit'
            self.assertFalse(entry['current']())
            scene['bc_environment_document']='A'
            request._task.cancelled.set()
            self.assertFalse(entry['current']())
            request._task.cancelled.clear()
            replacement={'owner':'REGION'}
            environment._previews[key]=replacement
            self.assertFalse(entry['current']())
            steps.close()
            self.assertIs(environment._previews[key],replacement)


class VillageIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):building_creator.register()
    @classmethod
    def tearDownClass(cls):building_creator.unregister()
    def setUp(self):
        self.original=bpy.context.window.scene
        self.scene=bpy.data.scenes.new('Village integration')
        bpy.context.window.scene=self.scene
        self.env=hillside(size=32,origin=(13,7,2),road=False)
        self.city=CityDocument()
        with runtime.MutationGuard():drain(EnvironmentService(EnvironmentAdapter(self.scene),runtime.diagnostics()).execute_steps(None,self.env))
        self.grouped,self.town,self.vid=group_existing(self.env,self.city,'A',[11,6,1.3])
        with runtime.MutationGuard():drain(commit_steps(self.scene,self.env,self.grouped,None,self.town))
    def tearDown(self):
        bpy.context.window.scene=self.original
        for obj in list(self.scene.objects):bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
    def execute(self,old,new,city=None,blueprints=None,**kwargs):
        with runtime.MutationGuard():return drain(commit_steps(self.scene,old,new,load_city(self.scene),city or self.town,blueprints,**kwargs))

    def test_one_source_validation_preserves_independent_merge_and_blockout(self):
        from copy import deepcopy
        from itertools import count
        from unittest.mock import patch
        from building_creator.blender.persistence import villages
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.values import digest,stable_id
        from building_creator.generators.environment import EnvironmentGenerator
        bp=create_blueprint('HOUSE')
        town=self.town.edited(lambda d:d['designs'].update({bp.building_id:{
            'design_id':bp.building_id,'name':'Original','owner_id':self.vid}}))
        preset=capture(self.grouped,town,self.vid,{bp.building_id:bp})
        original=deepcopy(preset)
        source=preset['payload']['environment']
        init=EnvironmentDocument.__init__
        def perform(shared):
            sequence=count()
            admissions=[]
            def observed(doc,data=None,**kwargs):
                if data==source:admissions.append(data)
                init(doc,data,**kwargs)
            def fresh(prefix):
                return stable_id(prefix,'import comparison',str(next(sequence)))
            with patch.object(EnvironmentDocument,'__init__',observed),patch('building_creator.application.commands.village.new_id',fresh):
                if shared:
                    result,resources,textures=villages.merge_transport(self.grouped,self.town,preset,[130,40,0],.4)
                    self.assertIsNone(resources)
                    self.assertIsNone(textures)
                else:
                    villages.validate_transport(preset)
                    result=merge(self.grouped,self.town,preset,[130,40,0],.4)
            env,city,designs,owner=result
            return (env.dumps(),city.dumps(),{k:v.dumps() for k,v in designs.items()},owner,
                    EnvironmentGenerator().generate(env,blockout=True).hash),len(admissions)
        prior,old_calls=perform(False)
        current,new_calls=perform(True)
        self.assertEqual((2,1),(old_calls,new_calls))
        self.assertEqual(prior,current)
        self.assertEqual(original,preset)
        preset['payload']['city']['revision']+=1
        with self.assertRaisesRegex(ValueError,'checksum'):
            villages.merge_transport(self.grouped,self.town,preset,[130,40,0],.4)
        preset['payload']['blueprints'][bp.building_id]['schema_version']='99.0.0'
        preset['sha256']=digest(preset['payload'])
        with self.assertRaisesRegex(ValueError,'설계 참조'):
            villages.merge_transport(self.grouped,self.town,preset,[130,40,0],.4)

    def test_rigid_move_reuses_every_mesh_and_matches_world_transform(self):
        meshes={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects}
        local={o['bc_environment_component']:[tuple(v.co) for v in o.data.vertices] for o in self.scene.objects}
        moved=transform(self.grouped,self.vid,[140,30,8],.7)
        self.execute(self.grouped,moved)
        frame=moved.data['frames'][moved.data['villages'][self.vid]['frame_id']]
        for obj in self.scene.objects:
            key=obj['bc_environment_component'];self.assertEqual(meshes[key],obj.data.as_pointer())
            for v,p in zip(obj.data.vertices,local[key]):
                self.assertLess(math.dist(obj.matrix_world@v.co,point(frame,p)),.001)
        self.assertEqual(moved.hash,load_environment(self.scene).hash)
        from building_creator.validation.reconciliation import reconcile
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(moved.building_id)))

    def test_apply_identity_index_is_shared_only_until_the_next_yield(self):
        from unittest.mock import patch
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.core.contracts.generation import PlanDiffService
        old=load_environment_plan(self.scene)
        planner=EnvironmentGenerator();planner.seed(self.grouped,old)
        moved=transform(self.grouped,self.vid,[140,30,8],.7)
        changes=PlanDiffService().diff(old,planner.generate(moved))
        adapter=EnvironmentAdapter(self.scene);adapter.configure_changes(changes)
        snapshot=adapter.snapshot(self.grouped.building_id)
        context=runtime.diagnostics().operation()
        try:
            adapter.begin(context);adapter.observation_slice()
            with patch.object(adapter,'objects',wraps=adapter.objects) as lookup:
                adapter.apply(changes.changes[0],context)
                adapter.apply(changes.changes[1],context)
                self.assertEqual(1,lookup.call_count)
                target=next(o for o in self.scene.objects if o.get('bc_environment_component')==changes.changes[2].component_id)
                duplicate=target.copy();self.scene.collection.objects.link(duplicate)
                adapter.observation_slice()
                with self.assertRaisesRegex(ValueError,'Duplicate'):
                    adapter.apply(changes.changes[2],context)
                self.assertEqual(2,lookup.call_count)
        finally:
            adapter.restore(snapshot,context)
        self.assertEqual(adapter.signature(snapshot),adapter.snapshot_signature(self.grouped.building_id))

    def test_cancel_after_actual_transform_restores_document_and_mesh_identity(self):
        before=EnvironmentAdapter(self.scene).snapshot_signature(self.grouped.building_id)
        matrices={o['bc_environment_component']:tuple(tuple(r) for r in o.matrix_world) for o in self.scene.objects}
        moved=transform(self.grouped,self.vid,[120,20,9],.4)
        with self.assertRaises(Exception):
            self.execute(self.grouped,moved,cancelled=lambda:any(abs(o.location.x-120)<.001 for o in self.scene.objects))
        self.assertEqual(before,EnvironmentAdapter(self.scene).snapshot_signature(self.grouped.building_id))
        self.assertEqual(matrices,{o['bc_environment_component']:tuple(tuple(r) for r in o.matrix_world) for o in self.scene.objects})

    def test_city_snapshot_preserves_controls_without_creating_backup_ids(self):
        # A real instance root is enough to exercise the adapter's write set;
        # no source design is compiled or modified for this rollback test.
        obj=bpy.data.objects.new('Snapshot placement',None);self.scene.collection.objects.link(obj)
        obj['bc_city_placement_id']='snapshot-test';obj['bc_city_id']=self.town.building_id
        obj['future']={'values':[1,2]};obj.lock_scale=(False,True,False)
        obj.lock_rotation=(False,True,False);obj.empty_display_size=1.7
        self.scene.view_layers[0].update();before=inventory()
        adapter=CityAdapter(self.scene);snapshot=adapter.snapshot(self.town.building_id)
        self.assertEqual(before,inventory())
        obj.location.x=17;obj.lock_scale=(True,True,True);obj.lock_rotation=(True,True,True)
        obj.empty_display_size=.2;obj['future']['values'][0]=9
        adapter.restore(snapshot,None)
        self.assertEqual((False,True,False),tuple(obj.lock_scale))
        self.assertEqual((False,True,False),tuple(obj.lock_rotation))
        self.assertAlmostEqual(1.7,obj.empty_display_size,places=5)
        self.assertEqual([1,2],list(obj['future']['values']))
        self.assertEqual(before,inventory())
        self.assertEqual(adapter.signature(snapshot),adapter.snapshot_signature(self.town.building_id))

    def test_two_imports_and_delete_preserve_first_village(self):
        preset=capture(self.grouped,self.town,self.vid,{})
        both,city,designs,other=merge(self.grouped,self.town,preset,[120,0,0],.5)
        first={o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer(),tuple(tuple(r) for r in o.matrix_world)) for o in self.scene.objects}
        self.execute(self.grouped,both,city,designs)
        self.assertEqual(2,len(load_environment(self.scene).data['villages']))
        for obj in self.scene.objects:
            if (key:=obj.get('bc_environment_component')) in first:
                self.assertEqual(first[key],(obj.as_pointer(),obj.data.as_pointer(),tuple(tuple(r) for r in obj.matrix_world)))
        deleted,new_city,_=remove(both,city,other,remove_terrain=True)
        self.execute(both,deleted,new_city)
        self.assertEqual(self.grouped.data['villages'],load_environment(self.scene).data['villages'])
        self.assertEqual(set(first),{o['bc_environment_component'] for o in self.scene.objects})

    def test_exact_recovery_operator_preview_cancel_and_apply(self):
        import tempfile
        from building_creator.blender.persistence.villages import write
        from building_creator.operators.village import _drafts,cancel_all
        preset=capture(self.grouped,self.town,self.vid,{})
        with tempfile.TemporaryDirectory() as tmp:
            path=write(Path(tmp)/'recover.bcvillage.json',preset)
            deleted,town,_=remove(self.grouped,self.town,self.vid,remove_terrain=True)
            self.execute(self.grouped,deleted,town)
            before=(self.scene['bc_environment_document'],self.scene['bc_city_document'],self.scene['bc_environment_plan'],inventory())
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                draft=_drafts[self.scene.as_pointer()];self.assertEqual('RECOVER',draft['kind']);self.assertEqual(self.vid,draft['result'][3])
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
                self.assertEqual(before,(self.scene['bc_environment_document'],self.scene['bc_city_document'],self.scene['bc_environment_plan'],inventory()))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                original=path.read_bytes();path.write_bytes(original+b' ')
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='APPLY'))
                self.assertEqual(before,(self.scene['bc_environment_document'],self.scene['bc_city_document'],self.scene['bc_environment_plan'],inventory()))
                path.write_bytes(original)
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                restored=load_environment(self.scene);self.assertEqual(self.grouped.data['villages'],restored.data['villages'])
                self.assertEqual(self.grouped.data['grounds'],restored.data['grounds'])
            finally:cancel_all()

    def test_exact_recovery_building_sources_and_failure_rollback(self):
        from building_creator.core.city import placement
        from building_creator.application.commands.village_exact_recovery import prepare
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        p=placement(bp.building_id,(0,5,0));p.update(owner_id=self.vid,frame_id=self.grouped.data['villages'][self.vid]['frame_id'],environment_id=self.grouped.building_id)
        town=self.town.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'House','owner_id':self.vid}),d['placements'].__setitem__(p['placement_id'],p)))
        self.execute(self.grouped,self.grouped,town,{bp.building_id:bp})
        preset=capture(self.grouped,town,self.vid,{bp.building_id:bp})
        deleted,remaining,_=remove(self.grouped,town,self.vid,remove_terrain=True);self.execute(self.grouped,deleted,remaining)
        self.assertIsNone(source_scene(bp.building_id))
        q=prepare(deleted,remaining,preset);before=(self.scene['bc_environment_document'],self.scene['bc_city_document'],self.scene['bc_environment_plan'],inventory())
        def fault(phase):
            if phase=='SOURCE':raise RuntimeError('injected recovery source failure')
        with self.assertRaisesRegex(RuntimeError,'injected recovery source failure'):
            self.execute(deleted,q['environment'],q['city'],q['blueprints'],fault=fault)
        self.assertEqual(before,(self.scene['bc_environment_document'],self.scene['bc_city_document'],self.scene['bc_environment_plan'],inventory()))
        self.assertIsNone(source_scene(bp.building_id))
        self.execute(deleted,q['environment'],q['city'],q['blueprints'])
        self.assertIsNotNone(source_scene(bp.building_id));self.assertIn(p['placement_id'],load_city(self.scene).data['placements'])
        from building_creator.blender.adapters.city import root_for
        bpy.data.objects.remove(root_for(self.scene,p['placement_id']),do_unlink=True)
        discard_source(bp.building_id)

    def test_exact_recovery_lighting_resource_keeps_world_and_rolls_back(self):
        import tempfile
        from building_creator.blender import look_runtime as look
        from building_creator.blender.adapters.scene_look import world_facts
        from building_creator.blender.persistence import village_resources as resources,villages
        from building_creator.application.commands import village_resources as transport
        from building_creator.application.commands.village_exact_recovery import prepare
        from building_creator.operators.village import _drafts,cancel_all
        with tempfile.TemporaryDirectory() as tmp:
            hdri=Path(tmp)/'original.exr';im=bpy.data.images.new('recovery HDRI',width=4,height=2,float_buffer=True)
            im.pixels=[.2,.4,.6,1.]*8;im.filepath_raw=str(hdri);im.file_format='OPEN_EXR';im.save();bpy.data.images.remove(im)
            look.load_controls(self.scene);settings=self.scene.bc_environment;settings.look_mode='HDRI';settings.look_hdri=str(hdri)
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_controls(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_confirm())
            bundle=transport.export(capture(self.grouped,self.town,self.vid,{}),resources.capture(self.scene,'Recovery light'))
            path=villages.write(Path(tmp)/'light.bcvillage.json',bundle);original=hdri.read_bytes();world=self.scene.world;world_before=world_facts(world,2)
            deleted,town,_=remove(self.grouped,self.town,self.vid,remove_terrain=True);self.execute(self.grouped,deleted,town)
            q=prepare(deleted,town,bundle);env,package=resources.prepare(q['environment'],self.vid,q['resources']);root=Path(package['root'])
            before=(self.scene['bc_environment_document'],self.scene['bc_city_document'],self.scene['bc_environment_plan'],inventory())
            def fault(phase):
                if phase=='RESOURCE':raise RuntimeError('injected recovery lighting failure')
            try:
                with self.assertRaisesRegex(RuntimeError,'injected recovery lighting failure'):self.execute(deleted,env,town,resource_package=package,fault=fault)
                self.assertFalse(root.exists());self.assertEqual(before,(self.scene['bc_environment_document'],self.scene['bc_city_document'],self.scene['bc_environment_plan'],inventory()))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertFalse(root.exists());self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                self.assertEqual(original,(root/'environment.exr').read_bytes());self.assertIs(world,self.scene.world);self.assertEqual(world_before,world_facts(world,2))
                imported=load_environment(self.scene);imported_city=load_city(self.scene)
                removed,remaining,_=remove(imported,imported_city,self.vid,remove_terrain=True);self.execute(imported,removed,remaining)
                restored_file=root/'environment.exr';before_again=(self.scene['bc_environment_document'],self.scene['bc_city_document'])
                restored_file.write_bytes(b'user changed HDRI')
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual(b'user changed HDRI',restored_file.read_bytes());self.assertEqual(before_again,(self.scene['bc_environment_document'],self.scene['bc_city_document']))
                restored_file.write_bytes(original);stamp=restored_file.stat().st_mtime_ns
                again=prepare(removed,remaining,bundle);reused,existing=resources.prepare(again['environment'],self.vid,again['resources'],allow_existing=True)
                with self.assertRaisesRegex(RuntimeError,'injected recovery lighting failure'):self.execute(removed,reused,remaining,resource_package=existing,fault=fault)
                self.assertEqual(stamp,restored_file.stat().st_mtime_ns);self.assertEqual(original,restored_file.read_bytes());self.assertEqual(before_again,(self.scene['bc_environment_document'],self.scene['bc_city_document']))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                self.assertEqual(stamp,restored_file.stat().st_mtime_ns);self.assertIs(world,self.scene.world);self.assertEqual(world_before,world_facts(world,2))
            finally:cancel_all();look.cancel(self.scene)

    def test_import_failures_leave_no_sources_meshes_or_other_ids(self):
        # One compact real source exercises the unpublished source boundary.
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        from building_creator.core.city import placement
        p=placement(bp.building_id,(0,5,0));p.update(owner_id=self.vid,frame_id=self.grouped.data['villages'][self.vid]['frame_id'],environment_id=self.grouped.building_id)
        city=self.town.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'House'}),d['placements'].__setitem__(p['placement_id'],p)))
        preset=capture(self.grouped,city,self.vid,{bp.building_id:bp})
        desired,town,designs,other=merge(self.grouped,self.town,preset,[130,0,0])
        for phase in ('BEFORE','SOURCE','PRECOMMIT'):
            before=inventory();raw=self.scene['bc_environment_document']
            def fail(at):
                if at==phase:raise RuntimeError('Injected '+phase)
            with self.assertRaisesRegex(RuntimeError,'Injected'):
                self.execute(self.grouped,desired,town,designs,fault=fail)
            self.assertEqual(raw,self.scene['bc_environment_document'])
            self.assertEqual(before,inventory(),phase)

    def test_actual_building_import_move_and_delete_with_scene_transaction(self):
        from building_creator.core.city import placement
        from building_creator.blender.adapters.city import root_for
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        p=placement(bp.building_id,(0,5,0));p.update(owner_id=self.vid,frame_id=self.grouped.data['villages'][self.vid]['frame_id'],environment_id=self.grouped.building_id)
        template=self.town.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'House'}),d['placements'].__setitem__(p['placement_id'],p)))
        preset=capture(self.grouped,template,self.vid,{bp.building_id:bp})
        desired,town,designs,other=merge(self.grouped,self.town,preset,[130,0,3],.5)
        self.execute(self.grouped,desired,town,designs)
        pid=next(iter(town.data['placements']));root=root_for(self.scene,pid)
        expected=town.world_placements(desired.data['frames'])[pid]
        self.assertLess(math.dist(root.location,expected['position']),.001)
        moved=transform(desired,other,[180,12,6],1.1)
        self.execute(desired,moved,town)
        expected=town.world_placements(moved.data['frames'])[pid]
        self.assertLess(math.dist(root.location,expected['position']),.001)
        self.assertEqual([],__import__('building_creator.application.services.city',fromlist=['CityService']).CityService(CityAdapter(self.scene),runtime.diagnostics()).health(town))
        removed,new_city,design_ids=remove(moved,town,other)
        self.execute(moved,removed,new_city)
        self.assertIsNone(root_for(self.scene,pid))
        self.assertTrue(all(source_scene(bid) is None for bid in design_ids))

    def test_ui_operator_scope_and_move(self):
        self.scene.bc_environment.village=self.vid
        result=bpy.ops.building_creator.village(action='MOVE',village_id=self.vid,position=(130,12,3),yaw=.7)
        self.assertEqual({'FINISHED'},result)
        frame=load_environment(self.scene).data['frames'][self.grouped.data['villages'][self.vid]['frame_id']]
        self.assertLess(math.dist(frame['origin'],[130,12,3]),.001)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SELECT',village_id=self.vid))
        self.assertEqual(len(self.scene.objects),len(bpy.context.selected_objects))

    def test_save_load_and_undo_boundaries_discard_unconfirmed_village_drafts(self):
        from building_creator.operators.village import _drafts
        for boundary in (runtime.before_save,runtime.before_load,runtime.before_undo):
            _drafts[self.scene.as_pointer()]={'test':'unconfirmed'}
            boundary()
            self.assertFalse(_drafts)

    def test_unmanaged_ground_blocks_new_terrain_before_sources_or_documents_change(self):
        preset=capture(self.grouped,self.town,self.vid,{})
        desired,city,designs,other=merge(self.grouped,self.town,preset,[130,0,0])
        bpy.ops.mesh.primitive_plane_add(size=40,location=(130,0,0))
        bpy.context.view_layer.update()
        before=inventory();raw=self.scene['bc_environment_document']
        with self.assertRaisesRegex(ValueError,'기존 지면'):
            self.execute(self.grouped,desired,city,designs)
        self.assertEqual(raw,self.scene['bc_environment_document'])
        self.assertEqual(before,inventory())

    def test_active_village_is_a_stable_id_when_registry_order_changes(self):
        self.scene.bc_environment.village=self.vid
        from building_creator.core.values import new_id
        other='vlg_00000000-0000-4000-8000-000000000001';fid=new_id('frame')
        def add(d):
            d['villages'][other]={'name':'Earlier sort order','frame_id':fid}
            d['frames'][fid]={'origin':[100,0,0],'yaw':0,'owner_id':other}
        changed=self.grouped.edited(add)
        self.scene['bc_environment_document']=changed.dumps()
        self.assertEqual(self.vid,self.scene.bc_environment.village)
        self.assertEqual(self.vid,self.scene.bc_environment.village_selection_id)

    def test_village_delete_blocks_live_component_locks(self):
        from building_creator.core.city import placement
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        p=placement(bp.building_id,(0,5,0));p.update(owner_id=self.vid,frame_id=self.grouped.data['villages'][self.vid]['frame_id'],environment_id=self.grouped.building_id)
        city=self.town.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'House','owner_id':self.vid}),d['placements'].__setitem__(p['placement_id'],p)))
        self.execute(self.grouped,self.grouped,city,{bp.building_id:bp})
        obj=next(iter(source_scene(bp.building_id).objects));obj['bc_locked']=True
        desired,new_city,_=remove(self.grouped,city,self.vid)
        before=inventory();raw=self.scene['bc_environment_document']
        with self.assertRaisesRegex(ValueError,'보호'):
            self.execute(self.grouped,desired,new_city)
        self.assertEqual(before,inventory());self.assertEqual(raw,self.scene['bc_environment_document'])
        obj['bc_locked']=False
        from building_creator.blender.adapters.city import root_for
        bpy.data.objects.remove(root_for(self.scene,p['placement_id']),do_unlink=True)
        discard_source(bp.building_id)

    def test_source_retirement_preserves_external_users_before_and_after_persist(self):
        from building_creator.core.city import placement
        from building_creator.blender.adapters.city import source_collection, root_for
        from building_creator.application.services.transaction import TransactionFailure
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        bid=bp.building_id
        place=placement(bid,(0,5,0))
        place.update(owner_id=self.vid,frame_id=self.grouped.data['villages'][self.vid]['frame_id'],
                     environment_id=self.grouped.building_id)
        town=self.town.edited(lambda d:(d['designs'].update({bid:{'design_id':bid,'name':'House','owner_id':self.vid}}),
                                        d['placements'].update({place['placement_id']:place})))
        self.execute(self.grouped,self.grouped,town,{bid:bp})
        new_env,new_city,_=remove(self.grouped,town,self.vid)
        collection=source_collection(bid)
        part=next(iter(collection.objects))
        root=root_for(self.scene,place['placement_id'])
        source=source_scene(bid)
        foreign=bpy.data.objects.new('Foreign source visitor',None)
        self.scene.collection.objects.link(foreign)
        note=bpy.data.texts.new('Unrecognized design attachment')
        note['bc_building_id']=bid;note['bc_role']='third-party';note.write('preserve')
        def state():
            return (self.scene['bc_environment_document'],self.scene['bc_environment_plan'],
                    self.scene['bc_city_document'],self.scene['bc_city_design_bindings'],inventory())
        before=state()
        try:
            collection.objects.link(foreign)
            self.scene.collection.objects.link(part)
            with self.assertRaises(ValueError) as caught:
                self.execute(self.grouped,new_env,new_city)
            self.assertIn(foreign.name,str(caught.exception));self.assertIn(part['bc_component_id'],str(caught.exception))
            self.assertEqual(before,state())
            collection.objects.unlink(foreign);self.scene.collection.objects.unlink(part)
            references=[]
            def late(stage,**kwargs):
                if stage=='COMMIT' and not references:
                    constraint=foreign.constraints.new('COPY_LOCATION')
                    constraint.target=part;references.append(constraint)
            with self.assertRaises(TransactionFailure) as caught:
                self.execute(self.grouped,new_env,new_city,progress=late)
            self.assertIn(foreign.name,str(caught.exception))
            self.assertTrue(caught.exception.receipt['rollback']['succeeded'])
            self.assertEqual(before,state());self.assertEqual(references[0].target,part)
            self.assertEqual(root_for(self.scene,place['placement_id']),root)
            self.assertEqual(source_scene(bid),source)
            foreign.constraints.remove(references[0])
            self.execute(self.grouped,new_env,new_city)
            self.assertIsNone(source_scene(bid))
            self.assertEqual(bpy.data.objects[foreign.name],foreign)
            self.assertEqual(bpy.data.texts[note.name].as_string(),'preserve')
        finally:
            bpy.data.texts.remove(note)
            bpy.data.objects.remove(foreign,do_unlink=True)

    def test_cancel_import_after_scene_mutation_removes_unpublished_sources_and_all_ids(self):
        from threading import Event
        from building_creator.core.city import placement
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        p=placement(bp.building_id,(0,5,0));p.update(owner_id=self.vid,frame_id=self.grouped.data['villages'][self.vid]['frame_id'],environment_id=self.grouped.building_id)
        template=self.town.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'House','owner_id':self.vid}),d['placements'].__setitem__(p['placement_id'],p)))
        preset=capture(self.grouped,template,self.vid,{bp.building_id:bp})
        desired,town,designs,_=merge(self.grouped,self.town,preset,[130,0,0])
        stop=Event();before=inventory();raw=self.scene['bc_environment_document'];count=len(self.scene.objects)
        with self.assertRaises(Exception),runtime.MutationGuard():
            steps=commit_steps(self.scene,self.grouped,desired,self.town,town,designs,cancelled=stop.is_set)
            while True:
                status=next(steps)
                if len(self.scene.objects)>count:stop.set()
                if status=='WAIT':time.sleep(.001)
        self.assertTrue(stop.is_set(),'Cancellation must occur after a real scene mutation')
        self.assertEqual(raw,self.scene['bc_environment_document'])
        self.assertEqual(before,inventory())


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():raise RuntimeError('Village integration failed')
