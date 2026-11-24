"""Native external-edit resolution must respect existing component/stage locks."""
from copy import deepcopy
from unittest.mock import patch
from types import SimpleNamespace
import bpy,unittest,time
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan,object_facts,BlenderExecutionAdapter
from building_creator.blender.adapters.editing import resolve_edit
from building_creator.blender.village_runtime import inventory
from building_creator.profiles.authoring import create_blueprint
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender import thumbnail_jobs
from building_creator.operators import jobs


class ComponentEditProtectionNative(unittest.TestCase):
    def setUp(self):
        self.previous=bpy.context.window.scene;self.scene=bpy.data.scenes.new('Private protected component edit');bpy.context.window.scene=self.scene
        self.before_ids=inventory()

    def tearDown(self):
        bpy.context.window.scene=self.previous
        for obj in list(self.scene.objects):bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for kind in ('texts','collections','meshes','materials','images','node_groups'):
            ids=getattr(bpy.data,kind)
            for value in list(ids):
                if value.as_pointer() not in self.before_ids[kind] and value.users==0:ids.remove(value)

    def fixture(self,protection=None,*,authored=True):
        svc=runtime.service(self.scene)
        bp=create_blueprint('APARTMENT',parameters={'building.style':'SEOUL_LOWRISE','building.floor_count':2,'vegetation.count':0})
        bp,plan,_=svc.generate(bp)
        cid=next(k for k,v in bp.to_dict()['components'].items() if v['semantic']=='OPENING.WINDOW.SLIDING')
        if protection:
            def protect(d):
                c=d['components'][cid]
                if protection=='COMPONENT':c['state']['lock']='LOCKED'
                elif protection=='OVERRIDE':c['state']['override']='LOCKED_OVERRIDE'
                else:
                    stage=c['extensions']['org.buildingcreator.authoring']['stage']
                    next(v for v in d['stage_graph']['nodes'].values() if v['stage_type']==stage)['state']='LOCKED'
            bp,plan,_=svc.generate(bp.edited(protect),plan)
        obj=next(o for o in self.scene.objects if o.get('bc_component_id')==cid)
        # An authored but unaccepted native transform must remain visible even
        # when committing it is blocked. Never silently restore it as a side effect.
        if authored:obj.location.x+=.001
        self.scene.view_layers[0].update()
        return bp,plan,obj

    def select(self,bp,obj):
        synchronize(self.scene.bc_settings,bp)
        for other in self.scene.objects:other.select_set(False)
        obj.select_set(True);self.scene.view_layers[0].objects.active=obj

    def finish(self):
        end=time.monotonic()+90
        while jobs._active:
            op=next(iter(jobs._active));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>end:raise TimeoutError('Component lock job did not finish')

    def protected(self,kind):
        bp,plan,obj=self.fixture(kind);raw=bp.dumps();facts=deepcopy(object_facts(obj));ids=inventory()
        for action in ('ACCEPT','RESTORE','DETACH'):
            with self.assertRaisesRegex(ValueError,'[Ll]ock|[Uu]nlock|잠금'):
                resolve_edit(self.scene,obj,bp,plan,action,runtime.diagnostics())
            self.assertEqual(raw,load_blueprint(bp.building_id).dumps());self.assertEqual(plan.hash,load_plan(bp.building_id).hash)
            self.assertEqual(facts,object_facts(obj));self.assertEqual(ids,inventory())

    def test_locked_component_blocks_accept_restore_detach_without_losing_authored_edit(self):self.protected('COMPONENT')

    def test_locked_stage_blocks_accept_restore_detach_without_losing_authored_edit(self):self.protected('STAGE')

    def test_locked_override_blocks_accept_restore_detach_without_losing_authored_edit(self):self.protected('OVERRIDE')

    def test_unlocked_external_window_move_accept_and_restore_remain_available(self):
        bp,plan,obj=self.fixture();cid=obj['bc_component_id'];position=list(obj.location);raw=bp.dumps()
        accepted,new=resolve_edit(self.scene,obj,bp,plan,'ACCEPT',runtime.diagnostics())
        self.assertEqual(position,list(obj.location));self.assertEqual('OVERRIDDEN',accepted.to_dict()['components'][cid]['state']['override'])
        self.assertNotEqual(raw,accepted.dumps());self.assertEqual([],runtime.service(self.scene).health(accepted,new))
        restored,last=resolve_edit(self.scene,obj,accepted,new,'RESTORE',runtime.diagnostics())
        self.assertEqual('NONE',restored.to_dict()['components'][cid]['state']['override']);self.assertEqual([],runtime.service(self.scene).health(restored,last))

    def test_existing_operator_locks_and_unlocks_exact_target_without_geometry_or_id_change(self):
        bp,plan,obj=self.fixture(authored=False);self.select(bp,obj);cid=obj['bc_component_id'];matrix=tuple(map(tuple,obj.matrix_world));vertices=[tuple(v.co) for v in obj.data.vertices];ids=set(plan.by_id)
        with patch.object(thumbnail_jobs,'design'):
            for expected in ('LOCKED','UNLOCKED'):
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='COMPONENT_LOCK'));self.finish()
                current=load_blueprint(bp.building_id);now=load_plan(bp.building_id)
                self.assertEqual('SUCCESS',runtime.monitor.recent()[0]['state']);self.assertEqual(expected,current.component(cid)['state']['lock'])
                self.assertEqual(ids,set(now.by_id));self.assertEqual(matrix,tuple(map(tuple,obj.matrix_world)));self.assertEqual(vertices,[tuple(v.co) for v in obj.data.vertices]);self.assertEqual([],runtime.service(self.scene).health(current,now))

    def test_component_lock_preserves_committed_native_override(self):
        bp,plan,obj=self.fixture();bp,plan=resolve_edit(self.scene,obj,bp,plan,'ACCEPT',runtime.diagnostics());self.select(bp,obj);cid=obj['bc_component_id'];old=bp.component(cid)
        with patch.object(thumbnail_jobs,'design'):
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='COMPONENT_LOCK'));self.finish()
        current=load_blueprint(bp.building_id).component(cid);old['state']['lock']='LOCKED';self.assertEqual(old,current)

    def test_component_lock_write_failure_and_cancel_restore_raw_plan_and_all_resources(self):
        bp,plan,obj=self.fixture(authored=False);self.select(bp,obj);ids=inventory();facts=deepcopy(object_facts(obj));apply=BlenderExecutionAdapter.apply
        with patch.object(thumbnail_jobs,'design'):
            for mode in ('FAIL','CANCEL'):
                seen=[]
                def interrupted(adapter,*args):
                    result=apply(adapter,*args);seen.append(mode)
                    if mode=='FAIL':raise RuntimeError('Explicit component lock write fault')
                    next(iter(jobs._active))._task.request_cancel();return result
                with patch.object(BlenderExecutionAdapter,'apply',interrupted):
                    self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='COMPONENT_LOCK'));self.finish()
                self.assertTrue(seen);self.assertEqual('ROLLED_BACK' if mode=='FAIL' else 'CANCELLED',runtime.monitor.recent()[0]['state'])
                self.assertEqual(bp.dumps(),load_blueprint(bp.building_id).dumps());self.assertEqual(plan.hash,load_plan(bp.building_id).hash);self.assertEqual(ids,inventory());self.assertEqual(facts,object_facts(obj))
