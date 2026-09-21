"""Real shared vegetation meshes retain object identity and detect external edits."""
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.adapters.execution import BlenderExecutionAdapter, load_blueprint
from building_creator.core.semantic.spatial import clearance_bounds
from building_creator.profiles.authoring import create_blueprint


class VegetationIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.data.scenes.new('Vegetation test')
        self.adapter=BlenderExecutionAdapter(self.scene)
        self.service=BuildingService(self.adapter,Diagnostics())

    def tearDown(self):
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id'):
                bpy.data.texts.remove(text)

    def test_shared_mesh_identity_clearance_and_conflict_detection(self):
        blueprint=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,
            'vegetation.count':12,'site.orientation':37})
        blueprint,plan,_=self.service.generate(blueprint)
        plants=[o for o in self.scene.objects if o.get('bc_semantic')=='VEGETATION.TREE']
        self.assertEqual(12,len(plants))
        self.assertEqual(1,len({o.data.as_pointer() for o in plants}))
        self.assertEqual(12,len({o['bc_component_id'] for o in plants}))
        for obj in plants:
            self.assertEqual({'0':obj['bc_component_id']},json.loads(obj['bc_component_id_map']))
            self.assertEqual('OBJECT',obj.data['bc_identity_scope'])
            self.assertNotIn('bc_component_id_map',obj.data)
        document=blueprint.to_dict()
        bounds=[clearance_bounds(c,volume) for c in document['components'].values() for volume in c['clearances']]
        for obj in plants:
            point=list(obj.location)
            for low,high in bounds:
                self.assertFalse(low[0]-.55<=point[0]<=high[0]+.55 and
                                 low[1]-.55<=point[1]<=high[1]+.55 and low[2]-2.45<=point[2]<=high[2])
        self.assertEqual([],self.service.health(blueprint,plan))
        plants[0].data.vertices[0].co.x+=.25
        plants[0].data.update()
        self.scene.view_layers[0].update()
        issues=self.service.health(blueprint,plan)
        conflicts={cid for code,cid,_,_ in issues if code=='BC.EXTERNAL_EDIT.CONFLICT'}
        self.assertEqual({o['bc_component_id'] for o in plants},conflicts, [(o.get('bc_semantic'),o.get('bc_component_id')) for o in self.scene.objects if o.get('bc_component_id') in conflicts])
        with self.assertRaises(ValueError):
            self.service.generate(blueprint,plan)
        self.assertEqual(blueprint.hash,load_blueprint(blueprint.building_id).hash)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        raise SystemExit(1)
