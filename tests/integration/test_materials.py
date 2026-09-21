"""Material paths, mapping and observational edit detection on actual node trees."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
import bpy
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,material_facts
from building_creator.core.values import digest


class MaterialTests(unittest.TestCase):
    def test_modes_mapping_glow_and_ramp_edits(self):
        adapter=BlenderExecutionAdapter(bpy.context.scene)
        for mode in ('NPR','HYBRID','PBR'):
            material=adapter.material('wall',{'material.mode':mode,'material.mapping':'UV','aging.strength':.6})
            nodes=material.node_tree.nodes
            ramp=next(n for n in nodes if n.type=='VALTORGB')
            self.assertEqual('CONSTANT' if mode=='NPR' else 'LINEAR',ramp.color_ramp.interpolation)
            self.assertEqual(mode!='NPR',any(n.type=='BUMP' for n in nodes))
            self.assertTrue(any(link.from_socket.name=='UV' for link in material.node_tree.links))
            before=digest(material_facts(material))
            ramp.color_ramp.elements[0].color=(1,0,0,1)
            self.assertNotEqual(before,digest(material_facts(material)))
        glass=adapter.material('glass',{'material.mode':'PBR','lighting.window_glow':2})
        shader=glass.node_tree.nodes.get('Principled BSDF')
        self.assertAlmostEqual(.9,shader.inputs['Transmission Weight'].default_value)
        self.assertEqual(2,shader.inputs['Emission Strength'].default_value)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        raise SystemExit(1)
