"""Isolated C development checks. Not enabled-user-UI or B/C gate evidence."""
import os
import unittest
import bpy

from building_creator.generators.valley import valley
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment_plan
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile


def consume(steps):
    while True:
        try:next(steps)
        except StopIteration as done:return done.value


class ValleyDevelopmentNative(unittest.TestCase):
    def test_real_connected_mesh_edit_rollback_and_owned_save(self):
        scene=bpy.data.scenes.new('Inactive valley development');bpy.context.window.scene=scene
        document=valley(size=96,seed=81)
        def service():return EnvironmentService(EnvironmentAdapter(scene),Diagnostics(),EnvironmentGenerator(_development_regions=('VALLEY',)))
        plan=consume(service().execute_steps(None,document))
        self.assertEqual([],reconcile(plan,EnvironmentAdapter(scene).bindings(document.building_id)))
        self.assertEqual(document.dumps(),scene['bc_environment_document'])
        water=[o for o in scene.objects if o.get('bc_water_surface')]
        self.assertGreaterEqual(len(water),6)
        self.assertTrue(all(o.data.polygons and o.data.uv_layers.get('RiverFlow') for o in water))
        before=inventory();raw=(scene['bc_environment_document'],scene['bc_environment_plan'])
        signature=EnvironmentAdapter(scene).snapshot_signature(document.building_id)
        eid=next(iter(document.data['water_edges']))
        desired=document.edited(lambda d:d['water_edges'][eid].update(flow_speed=2.))
        cancelled=service()
        with self.assertRaises(TransactionFailure) as caught:
            consume(cancelled.execute_steps(document,desired,plan,cancelled=lambda:bool(cancelled.adapter.touched)))
        self.assertTrue(caught.exception.receipt['rollback']['succeeded'])
        self.assertEqual(before,inventory());self.assertEqual(raw,(scene['bc_environment_document'],scene['bc_environment_plan']))
        self.assertEqual(signature,EnvironmentAdapter(scene).snapshot_signature(document.building_id))
        failed=service();persist=failed.adapter.persist
        def fail(*args,**kwargs):
            persist(*args,**kwargs);raise RuntimeError('valley injected persistence failure')
        failed.adapter.persist=fail
        with self.assertRaises(TransactionFailure) as caught:consume(failed.execute_steps(document,desired,plan))
        self.assertTrue(caught.exception.receipt['rollback']['succeeded'])
        self.assertEqual(before,inventory());self.assertEqual(raw,(scene['bc_environment_document'],scene['bc_environment_plan']))
        self.assertEqual(signature,EnvironmentAdapter(scene).snapshot_signature(document.building_id))
        # Native edits remain protected by the original adapter/reconciliation.
        obj=water[0];old=tuple(obj.data.vertices[0].co);obj.data.vertices[0].co.z+=.02
        with self.assertRaises(TransactionFailure):consume(service().execute_steps(document,desired,plan))
        self.assertAlmostEqual(old[2]+.02,obj.data.vertices[0].co.z,places=5)
        obj.data.vertices[0].co=old
        self.assertEqual(raw,(scene['bc_environment_document'],scene['bc_environment_plan']))
        applied=consume(service().execute_steps(document,desired,plan))
        self.assertEqual(desired.dumps(),scene['bc_environment_document'])
        self.assertEqual(applied.hash,load_environment_plan(scene).hash)
        self.assertEqual([],reconcile(applied,EnvironmentAdapter(scene).bindings(desired.building_id)))
        path=os.environ.get('BC_VALLEY_SAMPLE')
        if path:bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)


if __name__=='__main__':unittest.main()
