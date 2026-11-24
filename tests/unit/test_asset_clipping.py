"""Conservative clipping keeps originals and the supported surface layers."""
import unittest
from collections import Counter
from copy import deepcopy

from building_creator.generators.geometry import box
from building_creator.generators.asset_clipping import clip_convex


def fixture():
    g=box((2,2,2));g.pop('material');g.update(kind='MESH',materials=['body'],face_materials=[0]*6)
    g['uv_maps']={'UV':[[[float(i),float(j)] for j in range(len(f))] for i,f in enumerate(g['faces'])]}
    g['uv_active']='UV';g['uv_render']='UV';return g


class AssetClippingTests(unittest.TestCase):
    def test_closed_half_with_uv_and_source_unchanged(self):
        source=fixture();original=deepcopy(source);plane={'a':[0,-1],'b':[0,1],'sign':1}
        result=clip_convex(source,plane);self.assertEqual(original,source)
        self.assertTrue(all(v[0]<=1e-10 for v in result['vertices']))
        self.assertTrue(all(len(f)==len(uv) for f,uv in zip(result['faces'],result['uv_maps']['UV'])))
        counts=Counter(tuple(sorted((a,b))) for f in result['faces'] for a,b in zip(f,f[1:]+f[:1]))
        self.assertTrue(all(v==2 for v in counts.values()));self.assertEqual('UV',result['uv_active'])
        self.assertTrue(any(all(abs(result['vertices'][i][0])<1e-10 for i in f) for f in result['faces']))

    def test_unsupported_attribute_and_open_mesh_are_rejected(self):
        plane={'a':[0,-1],'b':[0,1],'sign':1};source=fixture();source['attributes']=[{'name':'weight','type':'FLOAT','domain':'CORNER','field':'value','values':[.5]*24}];before=deepcopy(source)
        with self.assertRaisesRegex(ValueError,'속성'):clip_convex(source,plane)
        self.assertEqual(before,source)
        source=fixture();source['faces'].pop();source['face_materials'].pop();source['uv_maps']['UV'].pop()
        with self.assertRaisesRegex(ValueError,'매니폴드'):clip_convex(source,plane)

    def test_interpolates_point_attributes_and_preserves_explicit_cap_material(self):
        source=fixture();source['materials'].append('trim');source['face_materials']=[0,1,0,1,0,1]
        source['attributes']=[{'name':'weight','type':'FLOAT','domain':'POINT','field':'value','values':[v[0] for v in source['vertices']]},
                              {'name':'class','type':'INT','domain':'FACE','field':'value','values':[3]*6}]
        source['corner_normals']=[[[0,0,1] for _ in f] for f in source['faces']];before=deepcopy(source)
        plane={'a':[0,-1],'b':[0,1],'sign':1}
        with self.assertRaisesRegex(ValueError,'명시적'):clip_convex(source,plane)
        result=clip_convex(source,plane,cap_material=1);self.assertEqual(before,source)
        self.assertEqual(1,result['face_materials'][-1]);self.assertEqual([3]*len(result['faces']),result['attributes'][1]['values'])
        for vertex,weight in zip(result['vertices'],result['attributes'][0]['values']):self.assertAlmostEqual(vertex[0],weight)
        self.assertEqual(len(result['faces'][-1]),len(result['corner_normals'][-1]))
        source['attributes'][0]={'name':'discrete','type':'INT','domain':'POINT','field':'value','values':list(range(8))}
        with self.assertRaisesRegex(ValueError,'보간하지'):clip_convex(source,plane,cap_material=1)
