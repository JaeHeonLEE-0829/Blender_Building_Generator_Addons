"""Real pipeline verification for network geometry and native source snapshots."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
import bpy
from building_creator.blender.runtime import service
from building_creator.blender.adapters.assets import capture_asset
from building_creator.blender.adapters.execution import object_facts
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.values import canonical_json,digest


class NetworkSourceTests(unittest.TestCase):
    def tearDown(self):
        for obj in list(bpy.data.objects):
            if obj.get('bc_building_id') or obj.get('source_test'):
                bpy.data.objects.remove(obj,do_unlink=True)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id') or text.get('bc_role')=='asset':
                bpy.data.texts.remove(text)

    def blueprint(self,**parameters):
        return create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,**parameters})

    def test_network_reconciles_and_keeps_real_branch_graph(self):
        bp,plan,_=service().generate(self.blueprint(**{'mep.pins':[],
            'mep.junctions':[{'id':'service','position':[20,-20,10]}],
            'mep.branches':[{'id':'branch','junction_id':'service','end':[22,-20,10]}]}))
        route=next(c for c in plan.components if c.payload['component']['component_type']=='MEP_ROUTE')
        graph=route.payload['geometry']['evidence']['route_graph']
        self.assertTrue(graph['junctions']); self.assertTrue(graph['branches']['branch'])
        self.assertEqual([],service().health(bp,plan))

    def test_native_object_and_material_assets_reach_actual_adapter(self):
        bp,plan,_=service().generate(self.blueprint())
        cid=next(c.component_id for c in plan.components if c.payload['component']['component_type']=='FIXTURE')
        semantic=plan.by_id[cid].payload['component']['semantic']
        bpy.ops.mesh.primitive_cube_add(size=.4)
        source=bpy.context.object; source['source_test']=True
        before=digest(object_facts(source))
        asset=capture_asset(source,semantic).to_dict()
        asset['source']={'kind':'OBJECT','locator':source.name}
        asset['extensions'].pop('org.buildingcreator.geometry')
        text=next(t for t in bpy.data.texts if t.get('bc_asset_id')==asset['asset_id'])
        text.clear(); text.write(canonical_json(asset))
        def bind(document,asset):
            document['asset_bindings'][cid]={'asset_id':asset['asset_id'],'asset_version':asset['version'],
                'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        bp,plan,_=service().generate(bp.edited(lambda d:bind(d,asset)),plan)
        self.assertEqual(8,len(plan.by_id[cid].payload['geometry']['vertices']))
        self.assertEqual(before,digest(object_facts(source)))
        material=bpy.data.materials.new('Native PBR'); material.use_nodes=True
        shader=material.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value=(.8,.1,.2,1)
        shader.inputs['Roughness'].default_value=.42
        material_asset=capture_asset(source,semantic).to_dict()
        material_asset['type']='MATERIAL_ASSET'
        material_asset['source']={'kind':'MATERIAL','locator':material.name}
        material_asset['extensions'].pop('org.buildingcreator.geometry')
        text=next(t for t in bpy.data.texts if t.get('bc_asset_id')==material_asset['asset_id'])
        text.clear(); text.write(canonical_json(material_asset))
        bp,plan,_=service().generate(bp.edited(lambda d:bind(d,material_asset)),plan)
        obj=next(o for o in bpy.context.scene.objects if o.get('bc_component_id')==cid)
        realized=obj.data.materials[0].node_tree.nodes.get('Principled BSDF')
        self.assertAlmostEqual(.42,realized.inputs['Roughness'].default_value)
        self.assertAlmostEqual(.8,realized.inputs['Base Color'].default_value[0])
        self.assertGreater(len(obj.data.vertices),8)
        self.assertEqual([],service().health(bp,plan))


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        raise SystemExit(1)
