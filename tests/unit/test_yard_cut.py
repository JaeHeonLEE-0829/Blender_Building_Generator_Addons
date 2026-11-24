import unittest
from copy import deepcopy
from test_yard_topology import YardTopologyTests
from building_creator.application.commands.parcels import edit
from building_creator.core.yards import patches,capture
from building_creator.core.regions import area
from building_creator.core.values import digest
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.environment import EnvironmentGenerator

class YardCutTests(unittest.TestCase):
    def fixture(self):
        e,c,r,p=YardTopologyTests().fixture()
        def clean(d):
            y=d['parcels'][p]['yard'];y.pop('future');y['extensions']={}
            # A real piecewise planar captured surface, not a new flat floor.
            source=[[[-24,-20,0],[0,-20,0],[0,6,.3]],[[-24,-20,0],[0,6,.3],[-24,6,.3]],[[-24,6,.3],[0,6,.3],[0,10,0]],[[-24,6,.3],[0,10,0],[-24,10,0]]]
            y['surface']=capture(y['polygon'],source);y['surface_hash']=digest(y['surface'])
        return e.edited(clean),c,r,p

    def test_cut_keeps_coverage_height_breakpoints_material_and_explicit_point_mapping(self):
        e,c,r,p=self.fixture();raw=e.dumps();y=deepcopy(e.data['parcels'][p]['yard'])
        d,_,report=edit(e,c,r,p,'SPLIT',cut=[[-24,6],[0,6]])
        values=[v for item in d.data['parcels'].values() for v in patches(item.get('yard'))];self.assertEqual(2,len(values))
        self.assertEqual(1,sum(v['yard_id']==y['yard_id'] for v in values))
        self.assertAlmostEqual(abs(area(y['polygon'])),sum(abs(area(v['polygon'])) for v in values),places=7)
        self.assertEqual(set(y['point_ids']),set(y['point_ids'])&{k for v in values for k in v['point_ids']})
        self.assertEqual(sum(len(v['point_ids']) for v in values),len({k for v in values for k in v['point_ids']}))
        for v in values:
            self.assertEqual(y['material'],v['material']);self.assertTrue(any(abs(p[2]-.3)<1e-12 for t in v['surface'] for p in t))
            self.assertTrue(all(0<=p[2]<=.3+1e-12 for t in v['surface'] for p in t))
        changes=report[0]['yard_changes'];self.assertEqual(2,len(changes));self.assertTrue(all(v['clipped_captured_surface'] for v in changes));self.assertEqual([],changes[0]['retired_point_ids'])
        self.assertEqual(raw,e.dumps());self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
        self.assertEqual(2,sum(v.component['semantic'].startswith('yard:') for v in EnvironmentGenerator().generate(d).components))

    def test_unknown_attachment_and_locked_cut_do_not_clone_or_discard_data(self):
        e,c,r,p=YardTopologyTests().fixture();raw=e.dumps()
        with self.assertRaisesRegex(ValueError,'미지'):edit(e,c,r,p,'SPLIT',cut=[[-24,6],[0,6]])
        self.assertEqual(raw,e.dumps())
        e,c,r,p=self.fixture()
        for flag in ('locked','detached','overrides','user_modified'):
            d=e.edited(lambda v:v['parcels'][p]['yard'].update({flag:True}))
            with self.assertRaises(ValueError):edit(d,c,r,p,'SPLIT',cut=[[-24,6],[0,6]])

    def test_concave_patch_cut_assigns_two_islands_to_one_child_without_joining_them(self):
        from test_parcels import fixture,create
        from test_yards import SUPPORT
        from building_creator.application.commands.yards import propose
        e,c,r,_,_=fixture();e,c,p=create(e,c,r,[[-24,-20],[0,-20],[0,10],[-24,10]],'POLYGON')
        poly=[[-22,-10],[-2,-10],[-2,8],[-8,8],[-8,-4],[-16,-4],[-16,8],[-22,8]]
        e=propose(e,c,p,'CREATE',points=poly,surface_triangles=SUPPORT)['environment'];source=deepcopy(e.data['parcels'][p]['yard']);raw=e.dumps()
        d,_,report=edit(e,c,r,p,'SPLIT',cut=[[-24,0],[0,0]])
        values=[v for item in d.data['parcels'].values() for v in patches(item.get('yard'))]
        self.assertEqual(3,len(values));self.assertEqual([1,2],sorted(len(patches(item.get('yard'))) for item in d.data['parcels'].values()))
        self.assertEqual('1.25.0',d.data['version']);self.assertAlmostEqual(264,sum(abs(area(v['polygon'])) for v in values),places=7)
        self.assertTrue(set(source['point_ids']).issubset(k for v in values for k in v['point_ids']))
        self.assertEqual(3,len(report[0]['yard_changes']));self.assertEqual(raw,e.dumps());self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
