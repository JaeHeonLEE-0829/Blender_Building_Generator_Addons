"""Run only in an isolated Blender. API proof, not native UI acceptance."""
import os
import unittest
from copy import deepcopy
import bpy

from test_water_surface import supported_fixture
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan,facts
from building_creator.blender.village_runtime import inventory
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import digest


def consume(steps):
    while True:
        try:next(steps)
        except StopIteration as done:return done.value


class WaterNetworkNative(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.data.scenes.new('Water network isolated');bpy.context.window.scene=self.scene
        self.document,self.ids=supported_fixture();self.adapter=EnvironmentAdapter(self.scene);self.service=EnvironmentService(self.adapter,Diagnostics())

    def execute(self,previous=None,desired=None,plan=None,cancelled=lambda:False):
        return consume(self.service.execute_steps(previous,desired or self.document,plan,cancelled=cancelled))

    def changed(self,field='flow_speed',value=2.):
        d=self.document.to_dict();eid=next(iter(d['water_edges']));d['water_edges'][eid][field]=value;d['revision']+=1
        return EnvironmentDocument(d)

    def test_real_mesh_contacts_motion_uv_and_roundtrip(self):
        plan=self.execute();self.assertEqual([],reconcile(plan,self.adapter.bindings(self.document.building_id)))
        self.assertEqual(self.document.dumps(),load_environment(self.scene).dumps());self.assertEqual(plan.hash,load_environment_plan(self.scene).hash)
        water=[o for o in self.scene.objects if o.get('bc_water_surface')];self.assertEqual(9,len(water))
        before={o.as_pointer():digest(facts(o)) for o in water};samples=[]
        for frame in (1,25):
            self.scene.frame_set(frame);self.scene.view_layers[0].update();depsgraph=self.scene.view_layers[0].depsgraph
            obj=next(o for o in water if o['bc_water_surface'] in self.document.data['water_edges']);evaluated=obj.evaluated_get(depsgraph);mesh=evaluated.to_mesh()
            try:
                attribute=mesh.attributes['bc_water_time'];samples.append(attribute.data[0].value)
            finally:evaluated.to_mesh_clear()
        self.assertAlmostEqual(1.,samples[1]-samples[0],places=5)
        self.assertEqual(before,{o.as_pointer():digest(facts(o)) for o in water});self.assertEqual([],reconcile(plan,self.adapter.bindings(self.document.building_id)))
        self.scene.frame_set(1)
        path=os.environ.get('BC_WATER_SAMPLE')
        if path:bpy.ops.wm.save_as_mainfile(filepath=path,check_existing=False)

    def test_cancel_after_real_mutation_restores_raw_plan_and_every_resource(self):
        plan=self.execute();before=inventory();raw=tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan'));signature=EnvironmentAdapter(self.scene).snapshot_signature(self.document.building_id)
        self.adapter=EnvironmentAdapter(self.scene);self.service=EnvironmentService(self.adapter,Diagnostics())
        with self.assertRaises(TransactionFailure) as error:self.execute(self.document,self.changed(),plan,cancelled=lambda:bool(self.adapter.touched))
        self.assertEqual('CANCELLED',error.exception.receipt['outcome']);self.assertTrue(error.exception.receipt['rollback']['succeeded'])
        self.assertEqual(raw,tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan')));self.assertEqual(before,inventory());self.assertEqual(signature,EnvironmentAdapter(self.scene).snapshot_signature(self.document.building_id))

    def test_failure_creating_water_restores_baseline_and_new_materials_motion_graphs(self):
        d=self.document.to_dict();d['water_nodes'].clear();d['water_edges'].clear();baseline=EnvironmentDocument(d);plan=self.execute(desired=baseline);before=inventory();raw=tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan'))
        original=self.adapter.persist
        def fail(*args,**kwargs):
            original(*args,**kwargs)
            raise RuntimeError('water native injected persistence failure')
        self.adapter.persist=fail
        with self.assertRaises(TransactionFailure) as error:self.execute(baseline,self.document,plan)
        self.assertEqual('ROLLED_BACK',error.exception.receipt['outcome']);self.assertTrue(error.exception.receipt['rollback']['succeeded']);self.assertEqual(raw,tuple(self.scene.get(k) for k in ('bc_environment_document','bc_environment_plan')));self.assertEqual(before,inventory())

    def test_actual_uv_edit_without_update_is_not_overwritten(self):
        plan=self.execute();obj=next(o for o in self.scene.objects if o.get('bc_water_surface') in self.document.data['water_edges']);obj.data.uv_layers['RiverFlow'].data[0].uv.x+=.125
        before=inventory();value=obj.data.uv_layers['RiverFlow'].data[0].uv.x;raw=self.scene['bc_environment_document']
        with self.assertRaises(TransactionFailure):self.execute(self.document,self.changed(),plan)
        self.assertEqual(value,obj.data.uv_layers['RiverFlow'].data[0].uv.x);self.assertEqual(before,inventory());self.assertEqual(raw,self.scene['bc_environment_document'])

    def test_missing_or_partial_native_realization_is_caught_before_commit(self):
        original=self.adapter.apply
        def partial(change,context):
            original(change,context)
            if change.after and change.after.geometry_value('water_identity'):
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id)
                obj.data.vertices[0].co.z+=.03
        self.adapter.apply=partial;before=inventory()
        with self.assertRaises(TransactionFailure) as error:self.execute()
        self.assertTrue(error.exception.receipt['rollback']['succeeded']);self.assertEqual(before,inventory());self.assertIsNone(load_environment(self.scene))

    def test_partial_confluence_actual_soil_and_water_cover_authored_node(self):
        from building_creator.blender.water_runtime import contacts
        from building_creator.core.environment import polygon_distance
        from building_creator.core.water_surface import layout
        d=self.document.to_dict();d['water_edges']={eid:e for eid,e in d['water_edges'].items() if e['target_id']==self.ids['JOIN']};next(iter(d['water_edges'].values())).update(width=1.8,depth=1.25)
        partial=EnvironmentDocument(d);plan=self.execute(desired=partial);contacts(self.scene,partial,plan)
        hub=layout(partial.data)['water-node:'+self.ids['JOIN']];p=partial.data['water_nodes'][self.ids['JOIN']]['position'];self.assertLess(polygon_distance(*p[:2],hub['outline']),0)
        obj=next(o for o in self.scene.objects if o.get('bc_water_surface')==self.ids['JOIN']);self.assertTrue(obj.data.polygons);self.assertEqual([],reconcile(plan,self.adapter.bindings(partial.building_id)))


class WaterEditorNative(unittest.TestCase):
    def setUp(self):
        import building_creator
        building_creator.register();self.scene=bpy.data.scenes.new('Water editor isolated');bpy.context.window.scene=self.scene
        self.document,self.ids=supported_fixture()

    def realize(self,document=None):
        from building_creator.blender.adapters.city import CityAdapter
        from building_creator.core.city import CityDocument
        document=document or self.document;consume(EnvironmentService(EnvironmentAdapter(self.scene),Diagnostics()).execute_steps(None,document))
        city=CityDocument().edited(lambda d:d.update(version='1.2.0'));CityAdapter(self.scene).persist(city,city.plan(document.data['frames']))
        self.scene.bc_environment.region=next(iter(document.data['regions']))

    def test_operator_dimension_preview_cancel_apply_preserves_loaded_exact_values(self):
        from building_creator.operators.water_network import _drafts
        self.realize();s=self.scene.bc_environment;s.water_mode='EDGE';s.water_edge_action='EDIT';s.water_edge_id=next(iter(self.document.data['water_edges']))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='LOAD'));s.water_width=1.8;raw=(self.scene['bc_environment_document'],self.scene['bc_environment_plan']);before=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report'])
        actual=q['environment'].data['water_edges'][s.water_edge_id];self.assertEqual(.2,actual['wet_width']);self.assertEqual(raw,(self.scene['bc_environment_document'],self.scene['bc_environment_plan']));self.assertEqual(before,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='CANCEL'));self.assertEqual(raw,(self.scene['bc_environment_document'],self.scene['bc_environment_plan']));self.assertEqual(before,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];expected=q['environment'].dumps()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='APPLY'));self.assertEqual(expected,self.scene['bc_environment_document']);self.assertNotIn(self.scene.as_pointer(),_drafts)
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(self.document.building_id)))

    def test_operator_node_and_edge_creation_keep_preview_ids_and_frame_precision(self):
        from building_creator.operators.water_network import _drafts
        d=self.document.to_dict();d['water_nodes'].clear();d['water_edges'].clear();self.realize(EnvironmentDocument(d));s=self.scene.bc_environment;ids=[]
        for role,position in (('SOURCE',[-12.123456789,0,5]),('OUTLET',[12,0,4])):
            s.water_mode='NODE';s.water_node_action='CREATE';s.water_role=role;s.water_position=position
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);identity=q['report']['node_id'];expected=q['environment'].dumps()
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='APPLY'));self.assertEqual(expected,self.scene['bc_environment_document']);self.assertIn(identity,load_environment(self.scene).data['water_nodes']);ids.append(identity)
        s.water_mode='EDGE';s.water_edge_action='CREATE';s.water_source_id,s.water_target_id=ids
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);expected=q['environment'].dumps();identity=q['report']['edge_id']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='APPLY'));self.assertEqual(expected,self.scene['bc_environment_document']);self.assertIn(identity,load_environment(self.scene).data['water_edges'])
        # Re-load an authored double which rounds in native UI, then edit only
        # the role. The unchanged displayed position must preserve authority.
        env=load_environment(self.scene);d=env.to_dict();d['water_nodes'][ids[0]]['position'][0]=-12.123456789;desired=EnvironmentDocument(d);consume(EnvironmentService(EnvironmentAdapter(self.scene),Diagnostics()).execute_steps(env,desired,load_environment_plan(self.scene)))
        s.water_mode='NODE';s.water_node_action='EDIT';s.water_node_id=ids[0]
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='LOAD'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);self.assertEqual(-12.123456789,q['environment'].data['water_nodes'][ids[0]]['position'][0]);bpy.ops.building_creator.water_network_edit(action='CANCEL')

    def test_height_only_native_RNA_edit_preserves_unmodified_rotated_remote_axes(self):
        from building_creator.operators.water_network import _drafts
        from building_creator.blender.water_editor import capture
        from building_creator.core.frames import point
        d=self.document.to_dict();d['water_edges'].clear();nid=self.ids['A'];d['water_nodes']={nid:d['water_nodes'][nid]};local=[-15.123456789,12.234567891,5.000000123];d['water_nodes'][nid]['position']=local
        frame=d['frames'][d['water_nodes'][nid]['frame_id']];frame.update(origin=[6500.1234567,-2200.987654321,10.123456789],yaw=.37);self.realize(EnvironmentDocument(d))
        s=self.scene.bc_environment;s.water_mode='NODE';s.water_node_action='EDIT';s.water_node_id=nid
        bpy.ops.building_creator.water_network_edit(action='LOAD');s.water_position.z=16.;captured=capture(self.scene)[3]['local_position']
        self.assertEqual(local[:2],captured[:2]);self.assertEqual(16.-frame['origin'][2],captured[2]);raw=self.scene['bc_environment_document'];before=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);self.assertEqual(captured,q['environment'].data['water_nodes'][nid]['position'])
        bpy.ops.building_creator.water_network_edit(action='CANCEL');self.assertEqual(raw,self.scene['bc_environment_document']);self.assertEqual(before,inventory())
        # Changing only displayed world X preserves authored world Y and Z;
        # it is a world-axis edit, not a local-axis snap.
        bpy.ops.building_creator.water_network_edit(action='LOAD');s.water_position.x+=.5;captured=capture(self.scene)[3]['local_position'];actual=point(frame,captured);original=point(frame,local)
        self.assertEqual(local[2],captured[2]);self.assertAlmostEqual(original[1],actual[1],places=10);self.assertAlmostEqual(s.water_position.x,actual[0],places=10)

    def test_explicit_locks_and_unknown_point_reference_are_blocked_previews(self):
        from building_creator.operators.water_network import _drafts
        from building_creator.application.commands.water_network import edge
        from building_creator.core.city import CityDocument
        from building_creator.blender.road_runtime import raw
        eid=next(eid for eid,e in self.document.data['water_edges'].items() if e['source_id']==self.ids['A']);q=edge(self.document,CityDocument().edited(lambda x:x.update(version='1.2.0')),'ADD_POINT',edge_id=eid,index=0,position=[-7.5,6,4.5]);self.realize(q['environment'])
        pid=q['environment'].data['water_edges'][eid]['point_ids'][0];s=self.scene.bc_environment;s.water_mode='EDGE';s.water_edge_id=eid;s.water_edge_action='LOCK_POINT';s.water_index=1
        bpy.ops.building_creator.water_network_edit(action='PREVIEW');q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);self.assertEqual([],q['report']['changed_components']);expected=q['environment'].dumps()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='APPLY'));self.assertEqual(expected,self.scene['bc_environment_document']);baseline=raw(self.scene);before=inventory()
        s.water_edge_action='MOVE_POINT';bpy.ops.building_creator.water_network_edit(action='LOAD');s.water_position.z=4.6
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertTrue(q['blocked']);self.assertIn(pid,str(q['report']['reasons']));self.assertEqual([pid],q['report']['affected_point_ids']);self.assertEqual(1,len(q['report']['network_before']['outlet_ids']));self.assertEqual(baseline,raw(self.scene));self.assertEqual(before,inventory());bpy.ops.building_creator.water_network_edit(action='CANCEL')
        s.water_edge_action='UNLOCK_POINT';bpy.ops.building_creator.water_network_edit(action='PREVIEW');self.assertFalse(_drafts[self.scene.as_pointer()]['proposal']['blocked']);bpy.ops.building_creator.water_network_edit(action='APPLY')
        env=load_environment(self.scene);desired=env.edited(lambda d:d['extensions'].update(future_water_reference={'point':pid}));consume(EnvironmentService(EnvironmentAdapter(self.scene),Diagnostics()).execute_steps(env,desired,load_environment_plan(self.scene)))
        baseline=raw(self.scene);before=inventory();s.water_edge_action='DELETE_POINT';self.assertEqual({'FINISHED'},bpy.ops.building_creator.water_network_edit(action='PREVIEW'));q=_drafts[self.scene.as_pointer()]['proposal'];self.assertTrue(q['blocked']);self.assertIn('참조',str(q['report']['reasons']));self.assertEqual([pid],q['report']['affected_point_ids']);bpy.ops.building_creator.water_network_edit(action='CANCEL');self.assertEqual(baseline,raw(self.scene));self.assertEqual(before,inventory())

    def test_lock_persistence_failure_restores_exact_raw_and_all_native_resources(self):
        from building_creator.operators.water_network import _drafts
        from building_creator.blender.road_runtime import raw
        self.realize();s=self.scene.bc_environment;s.water_mode='NODE';s.water_node_id=self.ids['A'];s.water_node_action='LOCK'
        bpy.ops.building_creator.water_network_edit(action='PREVIEW');q=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']);baseline=raw(self.scene);before=inventory();original=EnvironmentAdapter.persist
        def fail(adapter,*args,**kwargs):
            original(adapter,*args,**kwargs)
            raise RuntimeError('water lock injected publication failure')
        EnvironmentAdapter.persist=fail
        try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.water_network_edit(action='APPLY'))
        finally:EnvironmentAdapter.persist=original
        self.assertEqual(baseline,raw(self.scene));self.assertEqual(before,inventory());self.assertNotIn(self.scene.as_pointer(),_drafts);self.assertFalse(s.busy)


if __name__=='__main__':unittest.main()
