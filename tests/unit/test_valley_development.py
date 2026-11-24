"""Inactive C recipe: real authoritative topology/shape, not an enablement gate."""
import unittest
from copy import deepcopy

from building_creator.generators.valley import valley
from building_creator.generators.environment import EnvironmentGenerator,raw_height
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.water_network import report


class ValleyDevelopmentTests(unittest.TestCase):
    def test_connected_actual_recipe_and_roundtrip(self):
        document=valley();raw=document.dumps();data=document.to_dict()
        self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        self.assertEqual(2,len([n for n in data['water_nodes'].values() if n['role']=='SOURCE']))
        self.assertEqual(1,len(report(data)['drop_edge_ids']))
        self.assertEqual([],report(data)['incomplete_node_ids'])
        with self.assertRaisesRegex(ValueError,'최종 게이트'):EnvironmentGenerator(_development_regions=frozenset()).generate(document)
        plan=EnvironmentGenerator().generate(document)
        water=[c for c in plan.components if c.geometry_value('water_identity')]
        self.assertGreaterEqual(len(water),6)
        roles={role for c in water for role in c.geometry_value('materials')}
        self.assertTrue({'river_water','river_bed','river_bank','river_wet','river_flow','river_foam'}<=roles)
        self.assertEqual(raw,document.dumps())
        gid=next(iter(data['grounds']));ground=data['grounds'][gid]
        self.assertGreater(raw_height(ground,0,40,data['strokes']),raw_height(ground,0,0,data['strokes'])+5)
        for node in data['water_nodes'].values():
            if node['position'][1]==0:
                x,y,z=node['position']
                self.assertLess(raw_height(ground,x,y,data['strokes'])-z,1.5)

    def test_layout_and_shape_choices_exclude_new_document_ids(self):
        a,b=valley(seed=81).to_dict(),valley(seed=81).to_dict()
        self.assertNotEqual(a['environment_id'],b['environment_id'])
        for data in (a,b):
            data['shape']=[[s['center'],s['radius'],s['amount']] for s in data['strokes']]
        self.assertEqual(a['shape'],b['shape'])
        self.assertEqual(next(iter(a['vegetation'].values()))['frozen_points'],next(iter(b['vegetation'].values()))['frozen_points'])
        self.assertNotEqual(a['shape'],[[s['center'],s['radius'],s['amount']] for s in valley(seed=82).data['strokes']])
        realistic=valley(seed=81,expression='REALISTIC').data
        self.assertNotEqual(a['shape'],[[s['center'],s['radius'],s['amount']] for s in realistic['strokes']])

    def test_plain_values_and_invalid_inputs_do_not_create_fallback(self):
        for options in ({'size':95},{'size':float('nan')},{'seed':True},{'expression':'UNKNOWN'}):
            with self.assertRaises(ValueError):valley(**options)
        doc=valley();before=deepcopy(doc.to_dict())
        EnvironmentGenerator(_development_regions=('VALLEY',)).generate(doc)
        self.assertEqual(before,doc.to_dict())


if __name__=='__main__':unittest.main()
