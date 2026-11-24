"""Explicit acceptance of edited custom normals on a rotated copied ground."""
from unittest.mock import patch
from mathutils import Vector
from test_ground_resource_pipeline import GroundResourcePipeline
from building_creator.application.commands.village import group_existing,transform
from building_creator.blender.ground_runtime import accept_proposal
from building_creator.blender.ground_sources import mesh_snapshot,source_evidence
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile

class RotatedGroundNormalAcceptance(GroundResourcePipeline):
    def test_rotated_edited_custom_normals_keep_original_and_rollback(self):
        original,source_before,proposal=self.proposal();self.publish(proposal)
        old=load_environment(self.scene);city=load_city(self.scene)
        grouped,town,owner=group_existing(old,city,'법선 지면',pivot=[100,0,0]);self.publish({'environment':grouped,'city':town})
        rotated=transform(grouped,owner,[100,0,0],.37);self.publish({'environment':rotated,'city':town})
        copied=next(o for o in self.scene.objects if o.get('bc_ground_copy'))
        normal=Vector((.23,.17,.958)).normalized();copied.data.normals_split_custom_set([normal]*len(copied.data.loops));copied.data.update();self.scene.view_layers[0].update()
        before=mesh_snapshot(self.scene,copied,include_layers=True)[0]
        self.assertIn('corner_normals',before)
        accepted=accept_proposal(self.scene,copied)
        self.assertEqual(source_before,source_evidence(self.scene,original,include_resources=True))
        raw=self.state();resources=inventory();persist=EnvironmentAdapter.persist
        def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('rotated normal persist failure')
        with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(Exception,'rotated normal persist failure'):
            self.publish(accepted)
        self.assertEqual(raw,self.state());self.assertEqual(resources,inventory())
        self.assertEqual(before,mesh_snapshot(self.scene,copied,include_layers=True)[0])
        self.publish(accepted)
        self.assertEqual(before,mesh_snapshot(self.scene,copied,include_layers=True)[0])
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(rotated.building_id)))
        self.assertEqual(source_before,source_evidence(self.scene,original,include_resources=True))
