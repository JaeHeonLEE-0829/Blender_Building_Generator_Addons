import bpy
from test_countryside_development_native import CountrysideDevelopmentNative
from building_creator.operators import environment
from building_creator.blender.village_runtime import inventory
from building_creator.generators.countryside import CREATION_RECEIPT


class CountrysideTreebeltNative(CountrysideDevelopmentNative):
    def scene(self):
        self.created_scene=super().scene();self.created_scene.bc_environment.countryside_tree_spacing=12.;return self.created_scene

    def test_actual_creation_farm_reference_and_exact_crop_guard(self):
        super().test_actual_creation_farm_reference_and_exact_crop_guard()
        from building_creator.blender.adapters.environment import load_environment
        env=load_environment(self.created_scene);points=next(iter(env.data['vegetation'].values()))['frozen_points']['TREE'];self.assertEqual(12,len(points));self.assertEqual(12.,env.data['extensions'][CREATION_RECEIPT]['tree_spacing']);self.assertEqual(12,env.data['extensions'][CREATION_RECEIPT]['tree_count'])

    def test_spacing_change_invalidates_existing_preview_without_mutation(self):
        sc=self.scene();before=inventory();self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'));draft=environment._previews[sc.as_pointer()];self.assertEqual(12.,draft['document'].data['extensions'][CREATION_RECEIPT]['tree_spacing'])
        sc.bc_environment.countryside_tree_spacing=10.;self.assertEqual({'CANCELLED'},bpy.ops.building_creator.environment(action='APPLY'));self.assertIsNone(sc.get('bc_environment_document'));self.assertEqual(before,inventory());self.assertFalse(sc.bc_environment.busy)
