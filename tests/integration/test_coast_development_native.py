"""C sea development: native geometry, motion and existing transactions."""
import os,unittest
import bpy
from building_creator.generators.sea import sea
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.application.commands.coasts import edit
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment_plan
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile
from building_creator.core.coasts import wave,height


def consume(steps):
    while True:
        try:next(steps)
        except StopIteration as done:return done.value


class CoastDevelopmentNative(unittest.TestCase):
    def test_existing_operator_preview_cancel_block_and_combined_transaction(self):
        from building_creator.blender import environment_runtime
        from building_creator.blender.adapters.city import CityAdapter
        from building_creator.core.city import CityDocument
        from building_creator.operators.coasts import _drafts
        from building_creator.blender.adapters.environment import load_environment
        sc=bpy.data.scenes.new('Coast operator isolated');bpy.context.window.scene=sc;env=sea(size=64)
        consume(EnvironmentService(EnvironmentAdapter(sc),Diagnostics(),EnvironmentGenerator(_development_regions=('SEA',))).execute_steps(None,env))
        city=CityDocument().edited(lambda d:d.update(version='1.2.0'));CityAdapter(sc).persist(city,city.plan(env.data['frames']))
        cid=next(iter(env.data['coasts']));sc.bc_environment.coast_selection=cid
        self.assertTrue(bpy.ops.building_creator.coast_edit.poll())
        prev=environment_runtime._development_regions
        environment_runtime._development_regions=frozenset(('SEA',))
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.coast_edit(action='LOAD'))
            raw=(sc['bc_environment_document'],sc['bc_environment_plan']);ids=inventory()
            sc.bc_environment.coast_wave_amplitude=.4
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.coast_edit(action='PREVIEW'))
            q=_drafts[sc.as_pointer()];self.assertFalse(q['blocked'],q['report']);self.assertEqual(raw,(sc['bc_environment_document'],sc['bc_environment_plan']));self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.coast_edit(action='CANCEL'));self.assertEqual(ids,inventory());self.assertEqual(raw,(sc['bc_environment_document'],sc['bc_environment_plan']))
            sc.bc_environment.coast_wave_amplitude=2.
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.coast_edit(action='PREVIEW'));self.assertTrue(_drafts[sc.as_pointer()]['blocked']);bpy.ops.building_creator.coast_edit(action='CANCEL')
            sc.bc_environment.coast_wave_amplitude=.4
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.coast_edit(action='PREVIEW'));q=_drafts[sc.as_pointer()];self.assertFalse(q['blocked'],q['report']);expected=q['environment'].dumps()
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.coast_edit(action='APPLY'));self.assertEqual(expected,sc['bc_environment_document']);self.assertNotIn(sc.as_pointer(),_drafts)
            self.assertEqual(city.dumps(),sc['bc_city_document']);self.assertEqual([],reconcile(load_environment_plan(sc),EnvironmentAdapter(sc).bindings(env.building_id)))
            self.assertEqual(env.data['coasts'][cid]['point_ids'],load_environment(sc).data['coasts'][cid]['point_ids'])
        finally:environment_runtime._development_regions=prev

    def test_mesh_motion_exact_rollback_direct_edit_protection_and_save(self):
        sc=bpy.data.scenes.new('Inactive sea development');bpy.context.window.scene=sc
        env=sea(size=64);cid=next(iter(env.data['coasts']));record=env.data['coasts'][cid]
        def service():return EnvironmentService(EnvironmentAdapter(sc),Diagnostics(),EnvironmentGenerator(_development_regions=('SEA',)))
        plan=consume(service().execute_steps(None,env))
        self.assertEqual([],reconcile(plan,EnvironmentAdapter(sc).bindings(env.building_id)))
        obj=next(o for o in sc.objects if o.get('bc_coast_surface')==cid);initial=[tuple(v.co) for v in obj.data.vertices];positions=[]
        for frame in (1,120):
            sc.frame_set(frame);sc.view_layers[0].update();evaluated=obj.evaluated_get(sc.view_layers[0].depsgraph);mesh=evaluated.to_mesh()
            try:
                points=[tuple(v.co) for v in mesh.vertices];positions.append(points);seconds=frame*sc.render.fps_base/sc.render.fps
                for base,current in zip(initial,points):
                    self.assertEqual(base[:2],current[:2]);expected=base[2]+wave(record,*base[:2],seconds,'ANIME')
                    self.assertAlmostEqual(expected,current[2],delta=8e-6)
                    self.assertGreaterEqual(current[2],height(record,*base[:2])-1e-7)
            finally:evaluated.to_mesh_clear()
        self.assertNotEqual(positions[0],positions[1]);sc.frame_set(1)
        raw=(sc['bc_environment_document'],sc['bc_environment_plan']);ids=inventory();signature=EnvironmentAdapter(sc).snapshot_signature(env.building_id)
        desired=edit(env,cid,wave_amplitude=.4)
        cancelled=service()
        with self.assertRaises(TransactionFailure) as error:consume(cancelled.execute_steps(env,desired,plan,cancelled=lambda:bool(cancelled.adapter.touched)))
        self.assertTrue(error.exception.receipt['rollback']['succeeded']);self.assertEqual(ids,inventory());self.assertEqual(raw,(sc['bc_environment_document'],sc['bc_environment_plan']));self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(env.building_id))
        failed=service();persist=failed.adapter.persist
        def fail(*args,**kwargs):persist(*args,**kwargs);raise RuntimeError('coast persistence failure')
        failed.adapter.persist=fail
        with self.assertRaises(TransactionFailure) as error:consume(failed.execute_steps(env,desired,plan))
        self.assertTrue(error.exception.receipt['rollback']['succeeded']);self.assertEqual(ids,inventory());self.assertEqual(raw,(sc['bc_environment_document'],sc['bc_environment_plan']));self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(env.building_id))
        uv=obj.data.uv_layers['CoastCoord'];before=tuple(uv.data[0].uv);uv.data[0].uv.x+=.001
        with self.assertRaises(TransactionFailure):consume(service().execute_steps(env,desired,plan))
        self.assertNotEqual(before,tuple(uv.data[0].uv));uv.data[0].uv=before
        applied=consume(service().execute_steps(env,desired,plan));self.assertEqual(desired.dumps(),sc['bc_environment_document']);self.assertEqual(applied.hash,load_environment_plan(sc).hash)
        self.assertEqual([],reconcile(applied,EnvironmentAdapter(sc).bindings(env.building_id)))
        if path:=os.environ.get('BC_COAST_SAMPLE'):bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)
