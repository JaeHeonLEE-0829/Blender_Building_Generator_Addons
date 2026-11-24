"""Focused native transaction/clearance checks in a private test scene."""
from unittest.mock import patch

import bpy

from test_ground_modes import GroundModesIntegrationTests,inventory
from test_utility_connections import fixture
from building_creator.application.commands.ground import copy_surface,link_village
from building_creator.application.commands.village import capture,merge
from building_creator.blender.adapters.environment import EnvironmentAdapter,facts,load_environment,load_environment_plan
from building_creator.blender.ground_sources import surface
from building_creator.blender.utility_contacts import contacts
from building_creator.blender.utility_runtime import proposal
from building_creator.application.services.transaction import TransactionFailure


class InterVillageUtilityNative(GroundModesIntegrationTests):
    def test_retire_restore_keeps_original_curves_and_protects_inputs(self):
        from building_creator.operators.utility_connections import _drafts
        s=self.scene.bc_environment
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'))
        original=_drafts[self.scene.as_pointer()]['proposal'];sid=original['report']['span_id'];self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='APPLY'))
        original_env=load_environment(self.scene);span=original_env.data['utility_spans'][sid]
        s.utility_action='RETIRE';s.utility_selection_id=sid
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='APPLY'))
        before=self.state();ids=inventory();physical=self.physical();s.utility_action='RESTORE';s.utility_retired_id=sid
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'))
        draft=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(draft['blocked'],draft['report']);self.assertEqual(span,draft['report']['after'])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'))
        def fail(stage):
            if stage=='PRECOMMIT':raise RuntimeError('wire restore failure')
        with self.assertRaisesRegex(Exception,'wire restore failure'):self.publish(_drafts[self.scene.as_pointer()]['proposal'],fault=fail)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='APPLY'))
        actual=load_environment(self.scene);self.assertEqual(span,actual.data['utility_spans'][sid]);contacts(self.scene,actual,load_environment_plan(self.scene))
        self.assertEqual(4,len([o for o in self.scene.objects if o.type=='CURVE' and o.get('bc_environment_id')==actual.building_id]))

    def setUp(self):
        super().setUp()
        e,c,_=fixture(stations=getattr(self,'stations',(90,6)));owner=next(iter(e.data['villages']));preset=capture(e,c,owner,{})
        mesh={'vertices':[[100,-180,0],[450,-180,0],[450,180,0],[100,180,0]],
              'faces':[[0,1,2,3]],'triangles':[[0,1,2],[0,2,3]],'face_materials':[0],'extensions':{}}
        e,c,target=copy_surface(e,c,mesh,[]);self.publish({'environment':e,'city':c})
        _,evidence=surface(self.scene,e,target,plan=load_environment_plan(self.scene));villages=[]
        for x in (200,335):
            e,c,_,vid=merge(e,c,preset,[x,0,0],validate=False)
            e,c=link_village(e,c,vid,target,evidence);villages.append(vid)
        if getattr(self,'common_yaw',0):
            import math
            angle=self.common_yaw;co,si=math.cos(angle),math.sin(angle)
            def rotate(d):
                for frame in d['frames'].values():
                    if frame['owner_id'] in villages:
                        x,y,z=frame['origin'];frame['origin']=[co*x-si*y,si*x+co*y,z];frame['yaw']=angle
            e=e.edited(rotate)
        from building_creator.core.regions import promote
        target_region=next(k for k,v in e.data['regions'].items() if v['owner_id']==villages[1])
        e=e.edited(lambda d:promote(d,target_region))
        self.publish({'environment':e,'city':c});self.env,self.city,self.villages=e,c,villages
        poles=[[v for v in e.data['facilities'].values() if v['owner_id']==vid and v['asset_kind']=='POLE_KR'] for vid in villages]
        self.source=max(poles[0],key=lambda p:p['position'][0])['facility_id']
        self.target=min(poles[1],key=lambda p:p['position'][0])['facility_id']
        s=self.scene.bc_environment;s.utility_action='CREATE';s.utility_source_id=self.source;s.utility_target_id=self.target;s.utility_cross_village=True

    def tearDown(self):
        from building_creator.operators.utility_connections import cancel_all
        cancel_all();super().tearDown()

    def physical(self):
        return {o.as_pointer():(o.data.as_pointer(),facts(o)) for o in self.scene.objects if o.get('bc_environment_id')}

    def test_native_preview_cancel_failure_apply_and_both_region_locks(self):
        before=self.state();native=self.physical();resources=inventory()
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report'])
        original=EnvironmentAdapter.apply
        def fail_after_curve(adapter,change,context):
            result=original(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_CURVE':raise RuntimeError('cross-village wire injected failure')
            return result
        with patch.object(EnvironmentAdapter,'apply',fail_after_curve),self.assertRaises(TransactionFailure):self.publish(q)
        self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'))
        from building_creator.operators.utility_connections import _drafts
        draft=_drafts[self.scene.as_pointer()]['proposal'];sid=draft['report']['span_id'];wire_ids=draft['report']['wire_ids']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='CANCEL'))
        self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='PREVIEW'))
        draft=_drafts[self.scene.as_pointer()]['proposal'];sid=draft['report']['span_id'];wire_ids=draft['report']['wire_ids']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.utility_connection_edit(action='APPLY'))
        env=load_environment(self.scene);self.assertEqual(wire_ids,sorted(v['wire_id'] for v in env.data['utility_spans'][sid]['channels'].values()))
        plan=load_environment_plan(self.scene);contacts(self.scene,env,plan)
        self.assertEqual(4,len([o for o in self.scene.objects if o.type=='CURVE' and o.get('bc_environment_id')==env.building_id]))
        for obj in self.scene.objects:
            if obj.as_pointer() in native:self.assertEqual(native[obj.as_pointer()],(obj.data.as_pointer(),facts(obj)))
        s=self.scene.bc_environment;s.utility_selection_id=sid;s.utility_action='EDIT';s.utility_sag=.8
        target_region=env.data['facilities'][self.target]['region_id']
        entry=next(p for p in plan.components if p.component['semantic']=='region:'+target_region)
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);obj['bc_locked']=True
        blocked_state=self.state();blocked_native=self.physical();blocked_resources=inventory()
        try:
            with self.assertRaisesRegex(ValueError,'잠금'):proposal(self.scene)
            self.assertEqual(blocked_state,self.state());self.assertEqual(blocked_native,self.physical());self.assertEqual(blocked_resources,inventory())
        finally:del obj['bc_locked']

    def test_native_second_region_lock_blocks_before_preview(self):
        plan=load_environment_plan(self.scene);region_id=self.env.data['facilities'][self.target]['region_id']
        entry=next(p for p in plan.components if p.component['semantic']=='region:'+region_id)
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
        obj['bc_locked']=True;before=self.state();native=self.physical();resources=inventory()
        try:
            with self.assertRaisesRegex(ValueError,'잠금'):proposal(self.scene)
            self.assertEqual(before,self.state());self.assertEqual(native,self.physical());self.assertEqual(resources,inventory())
        finally:del obj['bc_locked']
