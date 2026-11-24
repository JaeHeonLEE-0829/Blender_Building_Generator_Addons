import bpy,unittest
from threading import Event
from unittest.mock import patch
from test_ground_modes import GroundModesIntegrationTests,inventory
from parcel_movement_fixture import fixture
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,root_for
from building_creator.blender.parcel_movement import proposal
from building_creator.validation.reconciliation import reconcile
def snapshots(scene):
    from building_creator.blender.adapters.restoration import value
    return {o.as_pointer():facts(o) if o.type=='MESH' else (tuple(v for r in o.matrix_world for v in r),{k:value(v) for k,v in o.items()},o.empty_display_size) for o in scene.objects}
class ParcelMovementNativeTests(GroundModesIntegrationTests):
    def fixture(self):
        e,c,p,s,plc,bp=fixture(False);self.publish({'environment':e,'city':c},blueprints={bp.building_id:bp});settings=self.scene.bc_environment;settings.fence_parcel_id=p;settings.fence_site_id=s;settings.fence_gate='SWING'
        from building_creator.blender.fence_runtime import proposal as fence
        q=fence(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);settings.move_parcel_id=p;settings.move_placement_id=plc;settings.move_delta=(.3,0)
        return p,s,plc
    def health(self):
        e=load_environment(self.scene);self.assertFalse(reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(e.building_id)))
    def test_movement_modes_actual_fixed_fence_and_rigid_whole(self):
        pid,sid,plc=self.fixture();e=load_environment(self.scene);c=load_city(self.scene);plan=load_environment_plan(self.scene);old={o.get('bc_environment_component'):(o.as_pointer(),facts(o)) for o in self.scene.objects if o.get('bc_environment_component')};p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);self.health()
        for entry in plan.components:
            if entry.component['semantic'].startswith(('fence:','parcel:','road:')):
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);self.assertEqual(old[entry.component_id],(obj.as_pointer(),facts(obj)))
        # Repeated house edits retain generated interior proof and gate anchor.
        self.scene.bc_environment.move_delta=(-.1,0);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        self.scene.bc_environment.move_mode='PARCEL';self.scene.bc_environment.move_delta=(2,0);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q);self.health();d=load_environment(self.scene)
        self.assertEqual(e.data['roads'],d.data['roads']);self.assertEqual(e.data['vegetation'],d.data['vegetation']);self.assertEqual(e.data['parcels'][pid]['point_ids'],d.data['parcels'][pid]['point_ids'])
    def test_movement_cancel_failures_raw_native_resources_exact(self):
        self.fixture();p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);before=self.state();ids=inventory();native=snapshots(self.scene)
        bpy.ops.building_creator.parcel_movement(action='PREVIEW');bpy.ops.building_creator.parcel_movement(action='CANCEL');self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Movement fault '+phase)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        apply=EnvironmentCityAdapter.apply
        for stop_at in (1,2):
            stop=Event();writes=[]
            def changed(adapter,change,context):
                result=apply(adapter,change,context);writes.append(change.component_id)
                if len(writes)==stop_at:stop.set()
                return result
            with patch.object(EnvironmentCityAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
            self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,snapshots(self.scene))
        persist=EnvironmentAdapter.persist
        def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Movement persist fault')
        with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
    def test_movement_locks_tiny_edit_late_unknown_and_silent_partial(self):
        pid,sid,plc=self.fixture();obj=root_for(self.scene,plc)
        for flag in ('bc_locked','bc_detached'):
            obj[flag]=True;self.assertTrue(proposal(self.scene)['blocked']);del obj[flag]
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);matrix=obj.matrix_world.copy();obj.matrix_world.translation.x+=.000001
        with self.assertRaises(ValueError):p['validate']()
        obj.matrix_world=matrix;p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);obj['late']={'values':[1]}
        with self.assertRaises(ValueError):p['validate']()
        del obj['late'];p=proposal(self.scene);before=self.state();ids=inventory();apply=EnvironmentAdapter.apply
        def wrong(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_MESH':
                o=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);o.data.vertices[0].co.z+=.02
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.health()
    def test_movement_legacy_city_move_reuses_safe_path(self):
        p,s,plc=self.fixture();c=load_city(self.scene);world=c.world_placements(load_environment(self.scene).data['frames'])[plc];old=c.data['placements'][plc]['position'];position=[world['position'][0]+.2,world['position'][1],world['position'][2]]
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='MOVE',placement_id=plc,position=position,yaw=world['yaw']))
        self.assertAlmostEqual(old[0]+.2,load_city(self.scene).data['placements'][plc]['position'][0],places=5);self.health()

    def test_movement_lifecycle_cancels_preview_and_real_paused_transaction(self):
        from types import SimpleNamespace
        from building_creator.blender import runtime
        from building_creator.operators import parcel_movement as operators
        from building_creator.blender.village_runtime import commit_steps
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        from test_ground_modes import drain
        self.fixture();before=self.state();ids=inventory();native=snapshots(self.scene)
        for boundary in (runtime.before_save,runtime.before_load,runtime.before_undo):
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'));self.assertTrue(operators._drafts)
            boundary()
            if boundary==runtime.before_undo:runtime.after_undo()
            self.assertFalse(operators._drafts);self.assertFalse(operators._active);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);stop=Event();writes=[];finished=[];apply=EnvironmentCityAdapter.apply
        def actual(adapter,change,context):
            result=apply(adapter,change,context);writes.append(change.component_id);return result
        class Paused:
            def cancel(job,context):operators.BC_OT_parcel_movement.cancel(job,context)
            def _finish(job,*args):operators.BC_OT_parcel_movement._finish(job,*args)
        with runtime.MutationGuard(),patch.object(EnvironmentCityAdapter,'apply',actual):
            steps=commit_steps(self.scene,load_environment(self.scene),p['environment'],load_city(self.scene),p['city'],input_validator=p['validate'],cancelled=stop.is_set)
            for value in steps:
                if writes:break
            self.assertTrue(writes);self.assertNotEqual(native,snapshots(self.scene))
            job=Paused();job.scene=self.scene;job._timer=None;job._guard=None;job._steps=steps;job._task=SimpleNamespace(request_cancel=stop.set,finish=lambda outcome,error:finished.append(outcome));operators._active.add(job)
            runtime.before_save()
            self.assertTrue(stop.is_set());self.assertEqual(['CANCELLED'],finished);self.assertFalse(operators._active)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,snapshots(self.scene));self.health()
