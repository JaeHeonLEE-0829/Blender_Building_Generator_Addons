import unittest
import bpy
from building_creator.blender import environment_runtime
from building_creator.operators import environment
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory
from building_creator.blender.cultivation_runtime import contacts
from building_creator.validation.reconciliation import reconcile


class CountrysideDevelopmentNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions

    def tearDown(self):
        environment.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def scene(self):
        sc=bpy.data.scenes.new('Inactive countryside native');bpy.context.window.scene=sc
        environment_runtime._development_regions=frozenset(('COUNTRYSIDE',));sc.bc_environment.development_kind='COUNTRYSIDE';sc.bc_environment.size=128
        return sc

    def test_actual_creation_farm_reference_and_exact_crop_guard(self):
        sc=self.scene();before=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'))
        preview=environment._previews[sc.as_pointer()];raw=preview['document'].dumps();city=preview['city'].dumps();self.assertEqual(before,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='APPLY'))
        env=load_environment(sc);plan=load_environment_plan(sc);self.assertEqual(raw,env.dumps());self.assertEqual(city,load_city(sc).dumps());contacts(sc,env,plan)
        self.assertEqual([],reconcile(plan,EnvironmentAdapter(sc).bindings(env.building_id)))
        self.assertEqual(4,sum(bool(o.get('bc_cultivation_surface')) for o in sc.objects));self.assertEqual(1,len(load_city(sc).data['placements']))
        roots=[o for o in sc.objects if o.get('bc_city_placement_id')];self.assertTrue(roots)
        obj=next(o for o in sc.objects if o.get('bc_cultivation_surface'));old=obj.data.vertices[0].co.z;obj.data.vertices[0].co.z+=.000001
        with self.assertRaisesRegex(ValueError,'직접 편집'):contacts(sc,env,plan)
        self.assertNotEqual(old,obj.data.vertices[0].co.z);obj.data.vertices[0].co.z=old;contacts(sc,env,plan)

    def test_failure_after_farm_source_compilation_restores_every_owned_resource(self):
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        from building_creator.operators.jobs import generation_running
        sc=self.scene();before=inventory();keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');raw=tuple(sc.get(k) for k in keys)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'));original=EnvironmentCityAdapter.persist
        def fail(self,*args,**kw):original(self,*args,**kw);raise RuntimeError('Rural creation fault after actual house source realization')
        EnvironmentCityAdapter.persist=fail
        try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.environment(action='APPLY'))
        finally:EnvironmentCityAdapter.persist=original
        self.assertEqual(raw,tuple(sc.get(k) for k in keys));self.assertEqual(before,inventory());self.assertFalse(generation_running());self.assertFalse(sc.bc_environment.busy)
