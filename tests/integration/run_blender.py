"""Run with Blender --background --factory-startup --python this_file."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan,object_facts
from building_creator.profiles.authoring import create_blueprint


class BlenderPipelineTests(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.data.scenes.new('Test')
        self.adapter=BlenderExecutionAdapter(self.scene)
        self.diagnostics=Diagnostics()
        self.service=BuildingService(self.adapter,self.diagnostics)

    def tearDown(self):
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id'):
                bpy.data.texts.remove(text)

    def test_profile_realization_and_idempotence(self):
        for name in ('APARTMENT','HOUSE','FACTORY'):
            with self.subTest(profile=name):
                blueprint=create_blueprint(name,seed=19,parameters={
                    'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
                result,plan,receipt=self.service.generate(blueprint)
                self.assertEqual('SUCCESS',receipt['outcome'])
                self.assertEqual(len(result.to_dict()['components']),len(self.adapter.bindings(result.building_id)))
                self.assertEqual(result.hash,load_blueprint(result.building_id).hash)
                self.assertEqual(plan.hash,load_plan(result.building_id).hash)
                _,_,receipt=self.service.generate(result,plan)
                self.assertEqual('NO_CHANGE',receipt['outcome'])

    def test_incremental_and_user_modifier(self):
        blueprint=create_blueprint(parameters={'vegetation.count':0,'balcony.enabled':False})
        blueprint,plan,_=self.service.generate(blueprint)
        oid=next(c.component_id for c in plan.components if c.payload['component']['component_type']=='LIGHT')
        obj=next(o for o in self.scene.objects if o.get('bc_component_id')==oid)
        pointer=obj.as_pointer()
        edited=blueprint.edited(lambda d:d['parameters'].update({'lighting.energy':120}))
        committed,next_plan,_=self.service.generate(edited,plan)
        self.assertEqual(pointer,obj.as_pointer())
        self.assertEqual([],self.service.health(committed,next_plan))
        self.assertEqual(committed.hash,load_blueprint(committed.building_id).hash)
        self.assertTrue(any(issue[0]=='BC.RECONCILIATION.SOURCE_MISMATCH' for issue in self.service.health(edited,next_plan)))

    def test_partial_apply_rolls_back_geometry_and_text(self):
        blueprint=create_blueprint(parameters={'vegetation.count':0,'balcony.enabled':False})
        blueprint,plan,_=self.service.generate(blueprint)
        before=self.adapter.snapshot_signature(blueprint.building_id)
        facts_before={o['bc_component_id']:object_facts(o) for o in self.adapter.objects(blueprint.building_id)}
        actual_apply=self.adapter.apply
        def omit(change,context):
            if change.after and change.after.payload['component']['component_type']=='LIGHT':
                return
            actual_apply(change,context)
        self.adapter.apply=omit
        edited=blueprint.edited(lambda d:d['parameters'].update({'lighting.energy':120}))
        with self.assertRaises(TransactionFailure):
            self.service.generate(edited,plan)
        for o in self.adapter.objects(blueprint.building_id):
            self.assertEqual(facts_before[o['bc_component_id']],object_facts(o))
        self.assertEqual(before,self.adapter.snapshot_signature(blueprint.building_id))
        self.assertEqual('ROLLED_BACK',self.diagnostics.last_outcome)
        failures=[record for record in self.diagnostics.records if record.get('record_type')=='DIAGNOSTIC']
        consequence=next(record for record in failures if record['code']=='BC.GEN.OPERATION_FAILED')
        self.assertTrue(consequence['cause_diagnostic_id'])
        incident=next(item for item in self.diagnostics.incidents if consequence['diagnostic_id'] in item['diagnostic_ids'])
        self.assertNotEqual(consequence['diagnostic_id'],incident['root_diagnostic_id'])

    def test_external_edit_detected(self):
        blueprint=create_blueprint(parameters={'vegetation.count':0,'balcony.enabled':False})
        blueprint,plan,_=self.service.generate(blueprint)
        obj=self.scene.objects[0]; obj.location.x+=1
        self.scene.view_layers[0].update()
        self.assertTrue(self.service.health(blueprint,plan))
        with self.assertRaises(ValueError):
            self.service.generate(blueprint,plan)

    def test_cancel_new_building(self):
        blueprint=create_blueprint()
        with self.assertRaises(TransactionFailure) as failure:
            self.service.generate(blueprint,cancelled=lambda:True)
        self.assertEqual('CANCELLED',failure.exception.receipt['outcome'])
        self.assertFalse(self.adapter.bindings(blueprint.building_id))


if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromName(sys.argv[-1],sys.modules[__name__]) if '--' in sys.argv else unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
