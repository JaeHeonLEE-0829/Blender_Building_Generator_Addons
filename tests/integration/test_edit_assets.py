"""External-edit resolution remains usable with registered exact-bound assets."""
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.adapters.assets import capture_asset,registry
from building_creator.blender.adapters.editing import resolve_edit
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
from building_creator.profiles.authoring import create_blueprint


class ExactAssetEditTests(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.context.scene
        self.diag=Diagnostics()
        self.service=BuildingService(BlenderExecutionAdapter(self.scene),self.diag)
        blueprint=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        self.blueprint,self.plan,_=self.service.generate(blueprint)
        self.fixture=next(o for o in self.scene.objects if o.get('bc_semantic')=='FIXTURE.AC')
        asset=capture_asset(self.fixture,self.fixture['bc_semantic']).to_dict()
        self.cid=self.fixture['bc_component_id']
        candidate=self.blueprint.edited(lambda d:d['asset_bindings'].update({self.cid:{
            'asset_id':asset['asset_id'],'asset_version':asset['version'],
            'content_hash':asset['content_hash'],'binding_mode':'EXACT'}}))
        self.service=BuildingService(BlenderExecutionAdapter(self.scene),self.diag,assets=registry())
        self.blueprint,self.plan,_=self.service.generate(candidate,self.plan)

    def tearDown(self):
        for obj in list(bpy.data.objects):
            if obj.get('bc_building_id'):
                bpy.data.objects.remove(obj,do_unlink=True)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id') or text.get('bc_role')=='asset':
                bpy.data.texts.remove(text)

    def assert_consistent(self):
        bid=self.blueprint.building_id
        persisted=load_blueprint(bid)
        saved=load_plan(bid)
        self.assertEqual(persisted.hash,saved.input_hash)
        self.assertEqual(self.blueprint.hash,persisted.hash)
        self.assertEqual(self.plan.hash,saved.hash)
        self.assertEqual([],self.service.health(persisted,saved))

    def resolve(self,obj,action):
        self.blueprint,self.plan=resolve_edit(self.scene,obj,self.blueprint,self.plan,action,self.diag)
        self.assert_consistent()

    def test_accept_restore_detach_bound_asset(self):
        original=list(self.fixture.location)
        self.fixture.location.x+=.2
        self.fixture.data.vertices[0].co.z+=.123
        accepted_vertices=[list(v.co) for v in self.fixture.data.vertices]
        self.scene.view_layers[0].update()
        self.resolve(self.fixture,'ACCEPT')
        self.assertEqual('OVERRIDDEN',self.blueprint.to_dict()['components'][self.cid]['state']['override'])
        self.assertAlmostEqual(original[0]+.2,self.fixture.location.x,places=5)
        self.assertEqual(accepted_vertices,self.plan.by_id[self.cid].payload['geometry']['vertices'],
                         'Accepted geometry must survive re-realization despite an exact asset binding')
        self.resolve(self.fixture,'RESTORE')
        self.assertEqual('NONE',self.blueprint.to_dict()['components'][self.cid]['state']['override'])
        self.assertAlmostEqual(original[0],self.fixture.location.x,places=5)
        self.resolve(self.fixture,'DETACH')
        self.assertTrue(self.fixture['bc_detached'])
        self.fixture.location.x+=3
        self.scene.view_layers[0].update()
        self.assert_consistent()

    def test_unrelated_light_can_be_resolved_in_asset_bound_building(self):
        light=next(o for o in self.scene.objects if o.get('bc_building_id')==self.blueprint.building_id and o.type=='LIGHT')
        light.data.energy+=17
        self.resolve(light,'ACCEPT')
        self.assertEqual(97,light.data.energy)
        self.resolve(light,'RESTORE')
        self.assertEqual(80,light.data.energy)
        self.assertIn(self.cid,self.blueprint.to_dict()['asset_bindings'])

    def test_guided_missing_repair_uses_saved_plan_preserving_survivors(self):
        bid=self.blueprint.building_id
        survivors={o['bc_component_id']:o.as_pointer() for o in self.scene.objects
                   if o.get('bc_building_id')==bid and o['bc_component_id']!=self.cid}
        bpy.data.objects.remove(self.fixture,do_unlink=True)
        self.fixture=None
        def unavailable(*args,**kwargs):
            raise AssertionError('Saved-plan repair must not require a generator or asset provider')
        self.service.prepare=unavailable
        receipt=self.service.restore_missing(self.blueprint,self.plan)
        self.assertEqual('SUCCESS',receipt['outcome'])
        self.assertEqual(1,receipt['changes']['requested'])
        current={o['bc_component_id']:o.as_pointer() for o in self.scene.objects if o.get('bc_building_id')==bid}
        self.assertIn(self.cid,current)
        self.assertEqual(survivors,{cid:pointer for cid,pointer in current.items() if cid!=self.cid})
        self.assert_consistent()
        receipt=self.service.restore_missing(self.blueprint,self.plan)
        self.assertEqual('NO_CHANGE',receipt['outcome'])
        self.assertEqual(0,receipt['changes']['requested'])

    def test_guided_missing_repair_rejects_existing_edit_conflict(self):
        bpy.data.objects.remove(self.fixture,do_unlink=True)
        self.fixture=None
        light=next(o for o in self.scene.objects if o.get('bc_building_id')==self.blueprint.building_id and o.type=='LIGHT')
        light.data.energy+=17
        before=len(self.scene.objects)
        with self.assertRaisesRegex(ValueError,'external edits'):
            self.service.restore_missing(self.blueprint,self.plan)
        self.assertEqual(before,len(self.scene.objects))
        self.assertFalse(any(o.get('bc_component_id')==self.cid for o in self.scene.objects))
        self.assertEqual(97,light.data.energy)
        self.assertEqual(self.blueprint.hash,load_blueprint(self.blueprint.building_id).hash)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        raise SystemExit(1)
