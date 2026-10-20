"""Headless backing-behavior checks for authoring UI actions."""
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.property_groups.settings import synchronize
from building_creator.profiles.authoring import create_blueprint
from building_creator.operators.building import component_edit,selected_id,authoring_scene


class AuthoringUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def setUp(self):
        self.original_scene=bpy.context.window.scene
        self.scene=bpy.data.scenes.new('Authoring UI Test')
        bpy.context.window.scene=self.scene
        source=create_blueprint(parameters={'vegetation.count':0,'building.floor_count':1,'facade.bays':1,'balcony.enabled':False})
        with runtime.MutationGuard():
            self.blueprint,self.plan,_=runtime.service(self.scene).generate(source)
        synchronize(self.scene.bc_settings,self.blueprint)
        self.obj=next(obj for obj in self.scene.objects if obj.get('bc_semantic')=='LIGHT.FIXTURE')
        self.scene.view_layers[0].objects.active=self.obj
        self.obj.select_set(True)

    def tearDown(self):
        bid=self.blueprint.building_id
        bpy.context.window.scene=self.original_scene
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id')==bid or text.get('bc_inspector_kind'):
                bpy.data.texts.remove(text)

    def test_seed_lock_is_persisted_and_survives_global_seed_change(self):
        bid,cid=self.blueprint.building_id,self.obj['bc_component_id']
        seed=self.blueprint.to_dict()['components'][cid]['seed']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='SEED_LOCK'))
        saved=load_blueprint(bid)
        self.assertTrue(saved.to_dict()['components'][cid]['extensions']['org.buildingcreator.authoring']['seed_locked'])
        edited=saved.edited(lambda d:d['parameters'].update({'building.seed':77}))
        with runtime.MutationGuard():
            updated,_,_=runtime.service(self.scene).generate(edited,load_plan(bid))
        self.assertEqual(seed,updated.to_dict()['components'][cid]['seed'])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='SEED_LOCK'))
        self.assertNotEqual(seed,load_blueprint(bid).to_dict()['components'][cid]['seed'])

    def test_semantic_snap_moves_through_persistent_transaction(self):
        self.scene.bc_settings.snap_roles='OPENING.DOOR.MAIN'
        self.scene.bc_settings.snap_distance=100
        target=next(c for c in self.blueprint.to_dict()['components'].values() if c['semantic']=='OPENING.DOOR.MAIN')
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='SNAP'))
        saved=load_blueprint(self.blueprint.building_id)
        component=saved.to_dict()['components'][self.obj['bc_component_id']]
        self.assertEqual(target['transform']['position'],component['transform']['position'])
        self.assertEqual('OVERRIDDEN',component['state']['override'])
        self.assertEqual(target['component_id'],component['extensions']['org.buildingcreator.authoring']['snap_target']['component_id'])
        self.assertEqual([],runtime.service(self.scene).health(saved,load_plan(saved.building_id)))

    def test_bookmark_navigation_and_inspection_backing(self):
        self.scene.bc_settings.stage='ROOF'
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='BOOKMARK'))
        self.assertIn('ROOF',self.scene.bc_settings.bookmarks)
        self.scene.bc_settings.stage='SITE'
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='OPEN_BOOKMARK',target_stage='ROOF'))
        self.assertEqual('ROOF',self.scene.bc_settings.stage)
        for kind in ('COMPONENT','PROVENANCE','DEPENDENCIES','RULES'):
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.inspect(kind=kind))
            report=next(text for text in bpy.data.texts if text.get('bc_inspector_kind')==kind)
            self.assertIn(self.blueprint.building_id,report.as_string())

    def test_preview_scene_keeps_authoritative_building_context(self):
        from building_creator.blender.preview.sandbox import build_preview,clear_preview
        preview,_,_=build_preview(self.blueprint,runtime.diagnostics(),source_scene=self.scene)
        bpy.context.window.scene=preview
        candidate=next(obj for obj in preview.objects if obj.get('bc_component_id')==self.obj.get('bc_component_id'))
        preview.view_layers[0].objects.active=candidate; candidate.select_set(True)
        self.assertEqual(self.blueprint.building_id,selected_id(bpy.context))
        self.assertEqual(self.scene,authoring_scene(bpy.context,self.blueprint.building_id))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.inspect(kind='COMPONENT'))
        from building_creator.operators import jobs
        from types import SimpleNamespace
        import time
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='PREVIEW'))
        deadline=time.monotonic()+30
        op=next(iter(jobs._active))
        while jobs.generation_running():
            self.assertLess(time.monotonic(),deadline)
            op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
            time.sleep(.001)
        self.assertEqual('SUCCESS',runtime.monitor.recent()[0]['state'])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='RETURN_SOURCE'))
        self.assertEqual(self.scene,bpy.context.window.scene)
        clear_preview()

    def test_detached_seed_edit_rejected_without_changing_input(self):
        cid=self.obj['bc_component_id']
        detached=self.blueprint.edited(lambda d:d['components'][cid]['state'].update({'generation':'DETACHED'}))
        before=detached.hash
        with self.assertRaisesRegex(ValueError,'Detached'):
            component_edit(detached,cid,'SEED_LOCK')
        self.assertEqual(before,detached.hash)

    def test_controls_preserve_unedited_defaults_and_configured_roof_volumes(self):
        from building_creator.blender.property_groups.settings import parameter_values
        parameters=self.blueprint.to_dict()['parameters']
        self.assertEqual(parameters,{**parameters,**parameter_values(self.scene.bc_settings,parameters)})
        def legacy_parameters(document):
            document['parameters'].pop('material.roughness',None)
            for profile in document['extensions']['org.buildingcreator.profiles']['documents']:
                profile['parameters'].pop('material.roughness',None)
        legacy=self.blueprint.edited(legacy_parameters)
        synchronize(self.scene.bc_settings,legacy)
        parameters=legacy.to_dict()['parameters']
        self.assertNotIn('material.roughness',parameter_values(self.scene.bc_settings,parameters))
        edited=self.blueprint.edited(lambda d:d['parameters'].update({
            'massing.penthouse':{'width':3,'depth':2,'height':2}}))
        synchronize(self.scene.bc_settings,edited)
        self.assertTrue(self.scene.bc_settings.penthouse)
        baseline=edited.to_dict()['parameters']
        self.assertEqual(baseline['massing.penthouse'],parameter_values(self.scene.bc_settings,baseline)['massing.penthouse'])
        self.scene.bc_settings.penthouse=False
        self.assertIs(False,parameter_values(self.scene.bc_settings,baseline)['massing.penthouse'])
        synchronize(self.scene.bc_settings,self.blueprint)
        self.assertFalse(self.scene.bc_settings.penthouse)

    def test_rule_editor_commits_rules_and_realized_plan(self):
        import json
        from building_creator.core.values import stable_id
        rid=stable_id('rule','ui-edit')
        rules={rid:{'rule_id':rid,'version':'1.0.0','priority':1,'enabled':True,'condition':{'literal':True},
                    'actions':[{'op':'SET','target':'window.width','value':.4}]}}
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.edit_json(target='RULES',payload=json.dumps(rules)))
        saved=load_blueprint(self.blueprint.building_id)
        self.assertEqual(rules,saved.to_dict()['rules'])
        plan=load_plan(saved.building_id)
        windows=[c for c in plan.components if 'WINDOW' in c.payload['component']['semantic']]
        self.assertTrue(windows)
        self.assertTrue(all(c.payload['component']['parameters']['width_m']==.4 for c in windows))
        self.assertEqual([],runtime.service(self.scene).health(saved,plan))

    def test_manual_component_parameters_and_semantic_are_committed(self):
        import json
        bid,cid=self.blueprint.building_id,self.obj['bc_component_id']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.edit_json(target='PARAMETERS',payload='{"authoring.mode":"MANUAL"}'))
        parameters=load_blueprint(bid).to_dict()['components'][cid]['parameters']
        parameters['energy']=175
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.edit_json(target='COMPONENT',component_id=cid,
            payload=json.dumps({'semantic':'LIGHT.CUSTOM','parameters':parameters})))
        saved=load_blueprint(bid)
        component=saved.to_dict()['components'][cid]
        self.assertEqual('OVERRIDDEN',component['state']['override'])
        self.assertEqual('LIGHT.CUSTOM',component['semantic'])
        self.assertEqual(175,self.obj.data.energy)
        self.assertEqual([],runtime.service(self.scene).health(saved,load_plan(bid)))

    def test_finalize_records_finish_snapshot_and_preserves_editability(self):
        bid=self.blueprint.building_id
        before=load_plan(bid).hash
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='FINALIZE'))
        saved=load_blueprint(bid)
        self.assertFalse(saved.read_only)
        document=saved.to_dict()
        self.assertEqual('FINISH',document['snapshots'][-1]['reason'])
        manifest=document['extensions']['org.buildingcreator.finalization']
        self.assertEqual(document['snapshots'][-1]['snapshot_id'],manifest['snapshot_id'])
        self.assertEqual(before,manifest['plan_hash'])
        self.assertEqual(before,load_plan(bid).hash)
        self.assertTrue(manifest['editable'])
        edited=saved.edited(lambda d:d['parameters'].update({'lighting.energy':160}))
        with runtime.MutationGuard():
            reopened,plan,_=runtime.service(self.scene).generate(edited,load_plan(bid))
        self.assertEqual(160,reopened.to_dict()['parameters']['lighting.energy'])
        self.assertEqual([],runtime.service(self.scene).health(reopened,plan))

    def test_incident_view_uses_collector_root_and_consequences(self):
        import json
        collector=runtime.diagnostics()
        context=collector.operation(self.blueprint.building_id)
        root=collector.report('BC.ASSET.MISSING',context)
        child=collector.report('BC.GEN.POSTCONDITION_FAILED',context,cause=root)
        incident=next(item for item in collector.incidents if item['root_diagnostic_id']==root)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.inspect(kind='INCIDENT',incident_id=incident['incident_id']))
        report=json.loads(next(text for text in bpy.data.texts if text.get('bc_inspector_kind')=='INCIDENT').as_string())
        self.assertEqual(root,report['root_diagnostic']['diagnostic_id'])
        self.assertEqual(child,report['consequences'][0]['diagnostic_id'])


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AuthoringUITests))
    if not result.wasSuccessful():
        raise SystemExit(1)
