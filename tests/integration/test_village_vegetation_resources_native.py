"""Unknown scatter data through existing group/capture/merge transactions."""
import unittest
from unittest.mock import patch
import bpy
from test_village_vegetation_resources import fixture
from test_shared_ground_vegetation_native import drain
from building_creator.blender import runtime
from building_creator.blender.village_runtime import commit_steps,inventory,verify_capture
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.commands.village import group_existing,capture,merge
from building_creator.core.vegetation import rows
from building_creator.validation.reconciliation import reconcile

class VillageVegetationResourcesNative(unittest.TestCase):
    def test_backup_review_compares_actual_vegetation_prototypes(self):
        import tempfile
        from pathlib import Path
        from building_creator.blender.vegetation_resources import capture as capture_vegetation
        from building_creator.blender.persistence import villages
        from building_creator.operators.village import _backup_reviews,cancel_all
        original=bpy.context.window.scene;before_ids=inventory();scene=bpy.data.scenes.new('Private vegetation backup review');bpy.context.window.scene=scene
        try:
            e,c,g=fixture();drain(EnvironmentService(EnvironmentAdapter(scene),Diagnostics()).execute_steps(None,e,None));grouped,city,vid=group_existing(e,c,'Vegetation backup',pivot=[0,0,0])
            with runtime.MutationGuard():drain(commit_steps(scene,e,grouped,None,city))
            copied,check=capture_vegetation(scene,grouped,vid);check();preset=capture(copied,city,vid,{})
            raw=tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'));ids=inventory()
            with tempfile.TemporaryDirectory() as tmp:
                path=villages.write(Path(tmp)/'vegetation.bcvillage.json',preset)
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village_backup_review(filepath=str(path),village_id=vid));result=_backup_reviews[scene.as_pointer()]['result']
                self.assertTrue(result['documents_equal'],result);self.assertIn('vegetation.static_resources',result['tested_resources']);self.assertFalse(result['deletion_authorized'])
                self.assertEqual(raw,tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')));self.assertEqual(ids,inventory())
        finally:
            cancel_all();bpy.context.window.scene=original
            added=[v for kind,known in before_ids.items() for v in getattr(bpy.data,kind) if v.as_pointer() not in known]
            if added:bpy.data.batch_remove(added)
            runtime.lifecycle()

    def test_group_failure_capture_two_imports_and_unknown_rows_exact(self):
        self.assertTrue(bpy.app.background);scene=bpy.data.scenes.new('Vegetation village tail084');bpy.context.window.scene=scene;e,c,g=fixture()
        drain(EnvironmentService(EnvironmentAdapter(scene),Diagnostics()).execute_steps(None,e,None));raw=tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'));ids=inventory()
        grouped,city,vid=group_existing(e,c,'Family assets',pivot=[0,0,0]);original={p[6]:(kind,p[3:]) for kind,p in rows(e.data['vegetation'][g])}
        def fail(at):
            if at=='PRECOMMIT':raise RuntimeError('Injected unknown-tail group PRECOMMIT')
        with runtime.MutationGuard(),self.assertRaisesRegex(Exception,'Injected unknown-tail group PRECOMMIT'):drain(commit_steps(scene,e,grouped,None,city,fault=fail))
        self.assertEqual(raw,tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')));self.assertEqual(ids,inventory())
        with runtime.MutationGuard():drain(commit_steps(scene,e,grouped,None,city))
        verify_capture(scene,load_environment(scene),load_city(scene));preset=capture(grouped,city,vid,{})
        a,ac,_,av=merge(grouped,city,preset,[100,0,0]);b,bc,_,bv=merge(a,ac,preset,[200,0,0])
        with runtime.MutationGuard():drain(commit_steps(scene,grouped,b,city,bc))
        actual=load_environment(scene);self.assertEqual(b.dumps(),actual.dumps());self.assertEqual(bc.dumps(),load_city(scene).dumps());self.assertNotEqual(av,bv)
        for owner in (vid,av,bv):
            gid=next(k for k,v in actual.data['grounds'].items() if v['owner_id']==owner);self.assertEqual(original,{p[6]:(kind,p[3:]) for kind,p in rows(actual.data['vegetation'][gid])});self.assertEqual(6,actual.data['vegetation'][gid]['resource_version'])
        self.assertFalse(reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(e.building_id)))
