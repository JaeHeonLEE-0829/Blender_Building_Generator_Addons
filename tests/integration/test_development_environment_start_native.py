"""Existing environment UI/operator creates the inactive C recipes atomically."""
import unittest
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile
from building_creator.operators import environment


class DevelopmentEnvironmentStartNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions

    def tearDown(self):
        environment.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def scene(self,kind,size):
        scene=bpy.data.scenes.new('Development creation isolated');bpy.context.window.scene=scene
        environment_runtime._development_regions=frozenset((kind,));s=scene.bc_environment;s.development_kind=kind;s.size=size;return scene

    def test_three_real_recipes_preview_cancel_stable_ids_and_paired_publication(self):
        for kind,size in [('SEA',64),('VALLEY',96),('MOUNTAIN',96)]:
            scene=self.scene(kind,size);scene.cursor.location=(17.25,-21.5,2.25);before=inventory()
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'))
            preview=environment._previews[scene.as_pointer()];desired=preview['document'];ids={k:set(desired.data.get(k,{})) for k in ('grounds','regions','roads','coasts','water_nodes','water_edges')}
            self.assertEqual(before,inventory());self.assertIsNone(load_environment(scene));self.assertTrue(all(f['origin']==[17.25,-21.5,2.25] for f in desired.data['frames'].values()))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='CANCEL'));self.assertEqual(before,inventory());self.assertFalse(environment._previews);self.assertIsNone(environment._handler)
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'));desired=environment._previews[scene.as_pointer()]['document'];expected=desired.dumps();ids={k:set(desired.data.get(k,{})) for k in ids}
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='APPLY'));self.assertEqual(expected,scene['bc_environment_document']);self.assertEqual('1.2.0',load_city(scene).data['version'])
            self.assertEqual(ids,{k:set(load_environment(scene).data.get(k,{})) for k in ids});self.assertEqual([],reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(desired.building_id)))
            self.assertFalse(environment._previews);self.assertIsNone(environment._handler)

    def test_creation_failure_restores_both_documents_resources_and_releases_job(self):
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        from building_creator.operators.jobs import generation_running
        scene=self.scene('SEA',64);before=inventory();raw={k:scene.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')}
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'));original=EnvironmentCityAdapter.persist
        def fail(self,*args,**kwargs):original(self,*args,**kwargs);raise RuntimeError('Development creation injected persistence failure')
        EnvironmentCityAdapter.persist=fail
        try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.environment(action='APPLY'))
        finally:EnvironmentCityAdapter.persist=original
        self.assertEqual(raw,{k:scene.get(k) for k in raw});self.assertEqual(before,inventory());self.assertFalse(scene.bc_environment.busy);self.assertFalse(generation_running())
