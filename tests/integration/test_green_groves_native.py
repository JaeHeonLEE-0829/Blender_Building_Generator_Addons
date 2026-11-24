import unittest
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.operators import environment,vegetation
from building_creator.core.vegetation import KEY,rows
from building_creator.generators.green import RECEIPT


class GreenGrovesNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        self.sc=bpy.data.scenes.new('Native green grove controls');bpy.context.window.scene=self.sc;environment_runtime._development_regions=frozenset(('GREEN',));s=self.sc.bc_environment;s.development_kind='GREEN';s.size=128;s.green_path_width=3.;s.green_grove_radius=14.;s.green_tree_spacing=5.;s.green_open_radius=20.;s.green_facility_spacing=40.

    def tearDown(self):
        vegetation.cancel_all();environment.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def create(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'));q=environment._previews[self.sc.as_pointer()];raw=q['document'].dumps();self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='APPLY'));self.assertEqual(raw,self.sc['bc_environment_document']);return load_environment(self.sc),load_environment_plan(self.sc)

    def test_existing_creation_controls_changed_input_block_and_actual_groves(self):
        from array import array
        from building_creator.blender.facility_runtime import contacts
        from building_creator.validation.reconciliation import reconcile
        sc=self.sc;s=sc.bc_environment;before=inventory();s.green_tree_spacing=0
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.environment(action='PREVIEW'));self.assertNotIn('bc_environment_document',sc);self.assertEqual(before,inventory());s.green_tree_spacing=5.
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.environment(action='PREVIEW'));self.assertEqual(before,inventory());s.green_open_radius=21.
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.environment(action='APPLY'));self.assertEqual(before,inventory());self.assertNotIn('bc_environment_document',sc)
        bpy.ops.building_creator.environment(action='CANCEL');env,plan=self.create();gid=next(iter(env.data['grounds']));settings=env.data['vegetation'][gid];receipt=settings['extensions'][RECEIPT];self.assertEqual(21.,receipt['options']['open_radius']);self.assertEqual(3.,next(iter(env.data['roads'].values()))['width']);contacts(sc,env,plan)
        self.assertEqual(set(range(4)),{settings['extensions'][KEY]['entities'][p[6]]['grove'] for p in settings['frozen_points']['TREE']})
        for entry in plan.components:
            g=entry.payload['geometry']
            if g['kind']!='ENV_SCATTER':continue
            obj=next(o for o in sc.objects if o.get('bc_environment_component')==entry.component_id);expected=[p for k in ('GRASS','ROCK','SHRUB','TREE') for p in g['groups'][k]];actual=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',actual);self.assertEqual(array('f',[v for p in expected for v in p[:3]]).tobytes(),actual.tobytes())
        self.assertTrue(any(o.type=='LIGHT' and o.get('bc_environment_id')==env.building_id for o in sc.objects));self.assertEqual([],reconcile(plan,EnvironmentAdapter(sc).bindings(env.building_id)))

    def test_existing_brush_native_lock_manual_cancel_failure_and_exclusion_preservation(self):
        from building_creator.blender import vegetation_runtime as vr
        from building_creator.application.services.transaction import TransactionFailure
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        env,plan=self.create();sc=self.sc;s=sc.bc_environment;gid=next(iter(env.data['grounds']));s.veg_ground_id=gid;trees=env.data['vegetation'][gid]['frozen_points']['TREE'];locked=trees[0];manual=min(trees[1:],key=lambda p:__import__('math').dist(p[:2],locked[:2]));frame=env.data['frames'][env.data['grounds'][gid]['frame_id']]
        vr.remember_pick(sc,gid,'TREE',locked,frame);self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='LOCK'))
        vr.remember_pick(sc,gid,'TREE',manual,frame);s.veg_scale=1.05;self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='EDIT'))
        env=load_environment(sc);plan=load_environment_plan(sc);city=load_city(sc);old_points={p[6]:p for _,p in rows(env.data['vegetation'][gid])};receipt=env.data['vegetation'][gid]['extensions'][RECEIPT];s.veg_action='REMOVE';s.veg_radius=14.;sc.cursor.location=locked[:3]
        keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');raw=tuple(sc.get(k) for k in keys);before=inventory();signature=EnvironmentAdapter(sc).snapshot_signature(env.building_id)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='PREVIEW'));q=vegetation._drafts[sc.as_pointer()];self.assertTrue({locked[6],manual[6]}.issubset(q['report']['protected']));self.assertTrue(q['report']['removed']);self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='CANCEL'));self.assertEqual(before,inventory());self.assertEqual(raw,tuple(sc.get(k) for k in keys))
        obj=next(o for o in sc.objects if o.get('bc_environment_component') in {e.component_id for e in plan.components if e.geometry_value('kind')=='ENV_SCATTER' and any(p[6] in q['report']['removed'] for group in e.geometry_value('groups').values() for p in group)});pointer=obj.data.as_pointer()
        with self.assertRaises(TransactionFailure) as caught:
            for _ in commit_steps(sc,env,q['environment'],city,q['city'],input_validator=q['validate'],cancelled=lambda:obj.data.as_pointer()!=pointer):pass
        self.assertTrue(caught.exception.receipt['rollback']['succeeded']);self.assertEqual(before,inventory());self.assertEqual(raw,tuple(sc.get(k) for k in keys));self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(env.building_id))
        original=EnvironmentCityAdapter.persist
        def fail(self,*a,**kw):original(self,*a,**kw);raise RuntimeError('Green existing brush persist fault')
        EnvironmentCityAdapter.persist=fail
        try:
            with self.assertRaises(TransactionFailure) as caught:
                for _ in commit_steps(sc,env,q['environment'],city,q['city'],input_validator=q['validate']):pass
            self.assertTrue(caught.exception.receipt['rollback']['succeeded'])
        finally:EnvironmentCityAdapter.persist=original
        self.assertEqual(before,inventory());self.assertEqual(raw,tuple(sc.get(k) for k in keys));self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(env.building_id))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='APPLY'));after=load_environment(sc);points={p[6]:p for _,p in rows(after.data['vegetation'][gid])};self.assertEqual(old_points[locked[6]],points[locked[6]]);self.assertEqual(old_points[manual[6]],points[manual[6]]);self.assertEqual(receipt,after.data['vegetation'][gid]['extensions'][RECEIPT]);self.assertEqual(env.data['roads'],after.data['roads']);self.assertEqual(env.data['facilities'],after.data['facilities'])
