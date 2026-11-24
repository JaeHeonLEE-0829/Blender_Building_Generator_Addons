"""Installed brush path on a copied occupied, road/wire-connected specimen."""
from pathlib import Path
from threading import Event
from unittest.mock import patch
import unittest
import bpy

from building_creator.blender import runtime,vegetation_runtime as vr
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,source_scene,CityAdapter
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.core.road_connections import typed
from building_creator.validation.reconciliation import reconcile

SPECIMEN=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\intervillage-roads-076\ui-deferred\InterVillageRoads.blend')


def drain(steps):
    while True:
        try:
            if next(steps)=='WAIT':
                import time
                time.sleep(.001)
        except StopIteration as done:return done.value


class SharedGroundVegetationNative(unittest.TestCase):
    def setUp(self):
        # This driver runs only in its own background Blender. Never the user.
        self.assertTrue(bpy.app.background)
        bpy.ops.wm.open_mainfile(filepath=str(SPECIMEN))
        self.scene=bpy.data.scenes['BC inter-village roads 076'];bpy.context.window.scene=self.scene
        self.env,self.city=load_environment(self.scene),load_city(self.scene)
        self.connection=next(iter(typed(self.env.data).values()));self.gid=self.connection['ground_id']
        s=self.scene.bc_environment;s.veg_ground_id=self.gid;s.veg_action='ADD';s.veg_kind='GRASS';s.veg_radius=2;s.veg_spacing=1;s.veg_density=1;s.veg_scale=.1;s.veg_scale_jitter=0;s.veg_seed=771
        s.veg_slope_max=90;s.veg_height_min=-10000;s.veg_height_max=10000;s.veg_water_distance=0

    def state(self):return tuple(self.scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))
    def physical(self):return {o.as_pointer():(o.data.as_pointer() if o.data else None,facts(o)) for o in EnvironmentAdapter(self.scene).objects(self.env.building_id)}
    def publish(self,p,**kwargs):
        with runtime.MutationGuard():return drain(commit_steps(self.scene,load_environment(self.scene),p['environment'],load_city(self.scene),p['city'],input_validator=p['validate'],**kwargs))
    def health(self):
        env,city,plan=load_environment(self.scene),load_city(self.scene),load_environment_plan(self.scene)
        self.assertFalse(reconcile(plan,EnvironmentAdapter(self.scene).bindings(env.building_id)))
        self.assertFalse(reconcile(city.plan(env.data['frames']),CityAdapter(self.scene).bindings(city.building_id)))
        for bid in city.data['designs']:
            self.assertTrue(load_blueprint(bid));self.assertFalse(reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid)))

    def test_shared_root_road_block_and_valid_brush_keep_existing_native_sources(self):
        before=self.state();ids=inventory();native=self.physical();designs={bid:load_blueprint(bid).dumps() for bid in self.city.data['designs']}
        blocked=vr.proposal(self.scene,[[200,-8,0]])
        self.assertFalse(blocked['report']['added']);self.assertTrue(any('도로' in reason for reason in blocked['report']['skipped']))
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        q=vr.proposal(self.scene,[[267,25,0]]);self.assertTrue(q['report']['added'])
        repeat=vr.proposal(self.scene,[[267,25,0]])
        self.assertEqual(q['environment'].data['vegetation'][self.gid]['frozen_points'],repeat['environment'].data['vegetation'][self.gid]['frozen_points'])
        self.publish(q);actual=load_environment(self.scene)
        self.assertEqual(q['environment'].data['vegetation'][self.gid],actual.data['vegetation'][self.gid])
        target=[e for e in load_environment_plan(self.scene).components if e.component['semantic'].startswith('scatter:'+self.gid+':')]
        self.assertTrue(target)
        realized={row[6] for e in target for values in e.geometry_value('groups').values() for row in values}
        self.assertEqual(set(q['report']['added']),realized)
        for key in ('grounds','regions','roads','sites','parcels','frames','connections','facilities','utility_spans'):
            self.assertEqual(self.env.data.get(key),actual.data.get(key),key)
        for gid,s in self.env.data['vegetation'].items():self.assertEqual(s,actual.data['vegetation'][gid])
        self.assertEqual(self.city.dumps(),load_city(self.scene).dumps())
        for bid,raw in designs.items():self.assertEqual(raw,load_blueprint(bid).dumps())
        after=self.physical()
        for pointer,record in native.items():self.assertEqual(record,after[pointer])
        self.health()

    def test_staged_failures_native_cancel_and_lock_restore_raw_and_every_resource(self):
        q=vr.proposal(self.scene,[[267,25,0]]);self.assertTrue(q['report']['added'])
        raw=self.state();ids=inventory();native=self.physical()
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Injected '+phase)
            with self.assertRaisesRegex(Exception,'Injected '+phase):self.publish(q,fault=fault)
            self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical())
        stop=Event();apply=EnvironmentAdapter.apply
        def changed(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_SCATTER':stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception) as failure:self.publish(q,cancelled=stop.is_set)
        self.assertTrue(stop.is_set(),str(failure.exception));self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical())
        persist=EnvironmentAdapter.persist
        def wrong(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected persist')
        with patch.object(EnvironmentAdapter,'persist',wrong),self.assertRaisesRegex(Exception,'Injected persist'):self.publish(q)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical())
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component') and load_environment_plan(self.scene).by_id[o['bc_environment_component']].component['semantic']=='mesh:'+self.gid)
        previous=obj.get('bc_locked');obj['bc_locked']=True
        with self.assertRaisesRegex(ValueError,'잠금'):vr.proposal(self.scene,[[267,25,0]])
        if previous is None:del obj['bc_locked']
        else:obj['bc_locked']=previous
        self.health()

    def test_silent_generator_omission_is_detected_and_rolled_back(self):
        from building_creator.blender import village_runtime
        from building_creator.core.contracts.generation import GenerationPlan
        q=vr.proposal(self.scene,[[267,25,0]]);self.assertTrue(q['report']['added'])
        raw=self.state();ids=inventory();native=self.physical();prepare=village_runtime.prepare_environment
        def omitted(*args):
            plan,planner=prepare(*args)
            components=tuple(e for e in plan.components if not e.component['semantic'].startswith('scatter:'+self.gid+':'))
            return GenerationPlan(plan.building_id,plan.input_hash,components),planner
        with patch.object(village_runtime,'prepare_environment',omitted),self.assertRaisesRegex(Exception,'모두 반영'):self.publish(q)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical());self.health()
