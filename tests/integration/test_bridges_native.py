"""Isolated Blender bridge-transaction tests, not actual UI acceptance."""
import unittest
import bpy
from test_bridges import fixture
from building_creator.core.environment import EnvironmentDocument
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment_plan
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure
from building_creator.blender.village_runtime import inventory


def consume(steps):
    while True:
        try:next(steps)
        except StopIteration as done:return done.value


class BridgeNative(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.data.scenes.new('Bridge native test');bpy.context.window.scene=self.scene
        if self._testMethodName=='test_road_bridge_actual_asphalt_sidewalk_seams':
            from test_bridges import road_fixture
            d,self.bridge,self.edge=road_fixture()
        else:d,self.bridge,self.edge=fixture()
        d['version']='1.38.0';self.desired=EnvironmentDocument(d);d.pop('bridges');d['version']='1.37.0';self.baseline=EnvironmentDocument(d)
        self.adapter=EnvironmentAdapter(self.scene);self.service=EnvironmentService(self.adapter,Diagnostics());self.plan=consume(self.service.execute_steps(None,self.baseline))

    def test_native_water_piers_and_unchanged_soil_meshes(self):
        from building_creator.blender.bridge_runtime import contacts
        old={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component')};plan=consume(self.service.execute_steps(self.baseline,self.desired,self.plan));contacts(self.scene,self.desired,plan)
        self.assertEqual(9,len([o for o in self.scene.objects if o.get('bc_environment_component') not in old]));self.assertTrue(all(old[o['bc_environment_component']]==o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component') in old))

    def test_road_bridge_actual_asphalt_sidewalk_seams(self):
        from building_creator.blender.bridge_runtime import contacts
        old={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component')};plan=consume(self.service.execute_steps(self.baseline,self.desired,self.plan));contacts(self.scene,self.desired,plan)
        preserved=[e for e in plan.components if e.component['semantic'].startswith(('terrain:','water-'))];actual={o['bc_environment_component']:o for o in self.scene.objects if o.get('bc_environment_component')};self.assertTrue(all(old[e.component_id]==actual[e.component_id].data.as_pointer() for e in preserved))

    def test_post_mutation_cancel_restores_raw_plan_and_every_resource(self):
        raw=tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan'));before=inventory();self.adapter=EnvironmentAdapter(self.scene);self.service=EnvironmentService(self.adapter,Diagnostics())
        with self.assertRaises(TransactionFailure) as error:consume(self.service.execute_steps(self.baseline,self.desired,self.plan,cancelled=lambda:bool(self.adapter.touched)))
        self.assertEqual('CANCELLED',error.exception.receipt['outcome']);self.assertTrue(error.exception.receipt['rollback']['succeeded']);self.assertEqual(raw,tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan')));self.assertEqual(before,inventory())

    def test_silent_native_partial_bridge_is_rejected_and_rolled_back(self):
        before=inventory();raw=tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan'));original=self.adapter.apply
        def partial(change,context):
            original(change,context)
            if change.after and change.after.geometry_value('bridge_id'):
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);obj.data.vertices[0].co.z+=.03
        self.adapter.apply=partial
        with self.assertRaises(TransactionFailure) as error:consume(self.service.execute_steps(self.baseline,self.desired,self.plan))
        self.assertTrue(error.exception.receipt['rollback']['succeeded']);self.assertEqual(before,inventory());self.assertEqual(raw,tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan')))


if __name__=='__main__':unittest.main()


class BridgeEditorNative(unittest.TestCase):
    def setUp(self):
        import building_creator
        building_creator.register();self.scene=bpy.data.scenes.new('Bridge editor isolated');bpy.context.window.scene=self.scene

    def realize(self,road=False):
        from test_bridges import road_fixture
        from building_creator.blender.adapters.city import CityAdapter
        from building_creator.core.city import CityDocument
        d,self.bridge,self.edge=road_fixture() if road else fixture();d.pop('bridges');d['version']='1.37.0';self.source=EnvironmentDocument(d);consume(EnvironmentService(EnvironmentAdapter(self.scene),Diagnostics()).execute_steps(None,self.source))
        city=CityDocument().edited(lambda x:x.update(version='1.2.0'));CityAdapter(self.scene).persist(city,city.plan(self.source.data['frames']));s=self.scene.bc_environment;s.region=self.bridge['region_id'];s.bridge_start,s.bridge_end=self.bridge['points'];s.bridge_kind=self.bridge['kind']
        from building_creator.application.commands.bridges import PARAMETERS
        for key in PARAMETERS:setattr(s,'bridge_'+key,self.bridge[key])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='REFRESH'))
        for row in s.bridge_waters:row.selected=row.identity==self.edge
        if road:
            for prefix,ref in zip(('bridge_road_a','bridge_road_b'),self.bridge['road_endpoints']):setattr(s,prefix+'_id',ref['road_id']);setattr(s,prefix+'_end','START' if self.source.data['roads'][ref['road_id']]['point_ids'][0]==ref['point_id'] else 'END')

    def test_operator_preview_cancel_apply_and_real_user_obstacle_refusal(self):
        from building_creator.operators.bridges import _drafts
        from building_creator.blender.road_runtime import raw
        self.realize();s=self.scene.bc_environment;baseline=raw(self.scene);before=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);expected=q['environment'].dumps();bid=q['report']['bridge_id'];self.assertEqual(baseline,raw(self.scene));self.assertEqual(before,inventory())
        bpy.ops.building_creator.bridge_edit(action='CANCEL');self.assertEqual(baseline,raw(self.scene));self.assertEqual(before,inventory())
        bpy.ops.building_creator.bridge_edit(action='PREVIEW');q=_drafts[self.scene.as_pointer()]['proposal'];expected=q['environment'].dumps();bid=q['report']['bridge_id'];self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='APPLY'));self.assertEqual(expected,self.scene['bc_environment_document'])
        s.bridge_action='EDIT';s.bridge_id=bid;bpy.ops.building_creator.bridge_edit(action='LOAD');s.bridge_width=2.5
        bpy.ops.mesh.primitive_cube_add(size=1.,location=(17,0,7.6));obstacle=bpy.context.object;obstacle['user_payload']='keep';raw_before=raw(self.scene);before=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertTrue(q['blocked']);self.assertIn('사용자 자원',str(q['report']['reasons']));bpy.ops.building_creator.bridge_edit(action='CANCEL');self.assertEqual(raw_before,raw(self.scene));self.assertEqual(before,inventory());self.assertEqual('keep',obstacle['user_payload'])

    def test_operator_road_width_change_requires_explicit_coedit(self):
        from building_creator.operators.bridges import _drafts
        self.realize(True);s=self.scene.bc_environment
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);bid=q['report']['bridge_id'];bpy.ops.building_creator.bridge_edit(action='APPLY')
        s.bridge_action='EDIT';s.bridge_id=bid;bpy.ops.building_creator.bridge_edit(action='LOAD');s.bridge_width=6.5
        from building_creator.blender.road_runtime import raw
        baseline=raw(self.scene);before=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='PREVIEW'));blocked=_drafts[self.scene.as_pointer()]['proposal'];self.assertTrue(blocked['blocked']);self.assertEqual(6.5,blocked['report']['after']['width']);self.assertEqual(2,len(blocked['report']['affected_road_ids']));self.assertEqual(9,len(blocked['report']['affected_part_ids']));self.assertEqual(baseline,raw(self.scene));bpy.ops.building_creator.bridge_edit(action='CANCEL');self.assertEqual(before,inventory());self.assertEqual(baseline,raw(self.scene))
        s.bridge_coedit_roads=True;self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);self.assertEqual(2,len(q['report']['changed_roads']));expected=q['environment'].dumps()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='APPLY'));self.assertEqual(expected,self.scene['bc_environment_document'])

    def test_obstacle_only_under_abutment_overhang_is_blocked_without_mutation(self):
        from building_creator.operators.bridges import _drafts
        from building_creator.blender.road_runtime import raw
        self.realize();bpy.ops.mesh.primitive_cube_add(size=.1,location=(18.1,-12,7.1));obstacle=bpy.context.object;obstacle['user_payload']='keep-abutment';baseline=raw(self.scene);before=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.bridge_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertTrue(q['blocked']);self.assertIn('사용자 자원',str(q['report']['reasons']));bpy.ops.building_creator.bridge_edit(action='CANCEL');self.assertEqual(baseline,raw(self.scene));self.assertEqual(before,inventory());self.assertEqual('keep-abutment',obstacle['user_payload'])
