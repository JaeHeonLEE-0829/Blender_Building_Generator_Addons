from copy import deepcopy
import unittest
from building_creator.validation.plans import validate_geometry


def geometry():
    return {'kind':'MESH','vertices':[[0,0,0],[1,0,0],[0,1,0]],'faces':[[0,1,2]],'edges':[[0,1],[1,2],[2,0]],
            'materials':['user'],'face_materials':[0],'uv_maps':{'Authored':[[[.1,.2],[.3,.4],[.5,.6]]]},'uv_active':'Authored','uv_render':'Authored',
            'attributes':[{'name':'User weight','type':'FLOAT','domain':'CORNER','field':'value','values':[.1,.2,.3]}]}


class MeshLayerValues(unittest.TestCase):
    def test_copied_layers_are_pure_and_unchanged(self):
        value=geometry();before=deepcopy(value);self.assertEqual(3,validate_geometry(value));self.assertEqual(before,value)
    def test_missing_named_uv_selection_and_nonfinite_uv_are_blocked(self):
        value=geometry();value['uv_render']='Missing'
        with self.assertRaisesRegex(ValueError,'selection'):validate_geometry(value)
        value=geometry();value['uv_maps']['Authored'][0][0][0]=float('nan')
        with self.assertRaisesRegex(ValueError,'UV'):validate_geometry(value)
    def test_attribute_topology_type_and_identity_conflicts_are_blocked(self):
        for changes in ({'values':[1.]},{'field':'vector'},{'name':'bc_component_index'},{'type':'SCRIPT'}):
            value=geometry();value['attributes'][0].update(changes)
            with self.assertRaises(ValueError):validate_geometry(value)
    def test_integer_overflow_and_ambiguous_edge_layout_are_blocked(self):
        value=geometry();value['attributes'][0].update(type='INT8',values=[128,0,0])
        with self.assertRaisesRegex(ValueError,'integer'):validate_geometry(value)
        value=geometry();value['edges'].append([1,0])
        with self.assertRaisesRegex(ValueError,'Duplicate'):validate_geometry(value)
