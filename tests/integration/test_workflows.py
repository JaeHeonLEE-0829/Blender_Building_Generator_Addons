from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT/'src'))
import bpy
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.commands.destruction import build_simulation
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint
from building_creator.blender.preview.sandbox import build_preview,clear_preview
from building_creator.profiles.authoring import create_blueprint
from building_creator.blender.adapters.assets import capture_asset,registry


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.context.scene; self.diag=Diagnostics()
        self.service=BuildingService(BlenderExecutionAdapter(self.scene),self.diag)

    def tearDown(self):
        clear_preview()
        for obj in list(bpy.data.objects):
            if obj.get('bc_building_id'):
                bpy.data.objects.remove(obj,do_unlink=True)
        if self.scene.rigidbody_world:
            bpy.ops.rigidbody.world_remove()
        for text in list(bpy.data.texts):
            if text.get('bc_building_id') or text.get('bc_role')=='asset':
                bpy.data.texts.remove(text)

    def blueprint(self):
        return create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})

    def test_preview_is_separate_and_canonical_text_untouched(self):
        bp,plan,_=self.service.generate(self.blueprint())
        mesh=bpy.data.meshes.new('User reference mesh'); mesh.from_pydata([(-1,-1,0),(1,-1,0),(0,1,0)],[],[(0,1,2)])
        user=bpy.data.objects.new('User reference mesh',mesh); self.scene.collection.objects.link(user)
        original=load_blueprint(bp.building_id).hash; count=len(self.scene.objects)
        preview,preview_plan,_=build_preview(bp,self.diag,source_scene=self.scene)
        self.assertNotEqual(bp.building_id,preview_plan.building_id)
        self.assertTrue(preview['bc_preview']); self.assertEqual(bp.building_id,preview['bc_preview_source_id'])
        self.assertEqual(self.scene.name,preview['bc_preview_source_scene']); self.assertEqual(count,len(self.scene.objects))
        self.assertIn(user,preview.objects[:])
        self.assertEqual(original,load_blueprint(bp.building_id).hash)
        self.assertFalse(any(t.get('bc_building_id')==preview_plan.building_id for t in bpy.data.texts))
        clear_preview()
        self.assertIn(user,self.scene.objects[:]); self.assertIn(user,bpy.data.objects[:])
        self.assertEqual(original,load_blueprint(bp.building_id).hash)
        bpy.data.objects.remove(user,do_unlink=True)

    def test_explicit_fracture_rigidbody_keeps_blueprint_editable(self):
        bp,plan,_=self.service.generate(self.blueprint())
        cid=next(c.component_id for c in plan.components if c.payload['component']['component_type']=='FOOTPRINT')
        edited=build_simulation(bp,plan,cid)
        bp,new_plan,receipt=self.service.generate(edited,plan)
        fragments=[o for o in self.scene.objects if o.get('bc_semantic')=='DESTRUCTION.FRAGMENT']
        self.assertEqual(8,len(fragments)); self.assertTrue(all(o.rigid_body is not None for o in fragments))
        source=next(o for o in self.scene.objects if o.get('bc_component_id')==cid)
        self.assertTrue(source.hide_render); self.assertIn(cid,bp.to_dict()['components'])
        self.assertEqual([],self.service.health(bp,new_plan))

    def test_registered_source_exact_binding(self):
        bp,plan,_=self.service.generate(self.blueprint())
        cid=next(c.component_id for c in plan.components if c.payload['component']['component_type']=='FIXTURE')
        source=next(o for o in self.scene.objects if o.get('bc_component_id')==cid)
        asset=capture_asset(source,source['bc_semantic']).to_dict()
        edited=bp.edited(lambda d:d['asset_bindings'].update({cid:{'asset_id':asset['asset_id'],'asset_version':asset['version'],
                                                                'content_hash':asset['content_hash'],'binding_mode':'EXACT'}}))
        service=BuildingService(BlenderExecutionAdapter(self.scene),self.diag,assets=registry())
        updated,after,_=service.generate(edited,plan)
        self.assertEqual(asset['asset_id'],after.by_id[cid].payload['geometry']['asset_binding']['asset_id'])
        _,preview_plan,_=build_preview(updated,self.diag,assets=registry())
        self.assertEqual(asset['asset_id'],preview_plan.by_id[cid].payload['geometry']['asset_binding']['asset_id'])


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        raise SystemExit(1)
