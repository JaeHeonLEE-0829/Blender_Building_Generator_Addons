import unittest
from building_creator.generators.vegetation.environment_pack import geometry
from building_creator.generators.environment import hillside,EnvironmentGenerator,tile_mesh,surface_sampler,scatter_points


class EnvironmentResourceTests(unittest.TestCase):
    def test_kits_are_different_geometry_and_deterministic(self):
        for kind in ('TREE','SHRUB','GRASS','ROCK'):
            a=geometry(kind,'ANIME');b=geometry(kind,'REALISTIC')
            self.assertNotEqual(a['vertices'],b['vertices'])
            self.assertEqual(b,geometry(kind,'REALISTIC'))
            for mesh in (a,b):
                self.assertTrue(mesh['faces'])
                self.assertTrue(all(0<=i<len(mesh['vertices']) for f in mesh['faces'] for i in f))
                self.assertLess(min(v[2] for v in mesh['vertices']),.1)

    def test_grass_samples_rendered_triangle_not_continuous_brush(self):
        doc=hillside(size=32,road=False);g=next(iter(doc.data['grounds'].values()))
        bounds=[0,0,16,16];strokes=[{'center':[8.5,8.3],'radius':3.2,'amount':4.}]
        mesh=tile_mesh(g,bounds,[],[],strokes);sample=surface_sampler(g,bounds,[],[],strokes)
        for f in mesh['faces']:
            points=[mesh['vertices'][i] for i in f]
            center=[sum(v[k] for v in points)/3 for k in range(3)]
            self.assertAlmostEqual(center[2],sample(*center[:2]))
        groups=scatter_points(g,bounds,{'density':.25,'resource_version':2,'mix':[0,0,1,0]},[],[],strokes,42)
        for x,y,z,*_ in groups['GRASS']:self.assertAlmostEqual(sample(x,y),z)

    def test_resource_upgrade_is_explicit_and_invalidates_relevant_plan(self):
        doc=hillside();old=doc.edited(lambda d:d.update(resource_version=1))
        gen=EnvironmentGenerator();before=gen.generate(old);after=gen.generate(doc)
        self.assertGreater(gen.metrics['terrain_generated'],0)
        self.assertNotEqual(before.hash,after.hash)
        self.assertEqual(old.dumps(),type(old).loads(old.dumps()).dumps())

    def test_old_lighting_revision_is_never_upgraded_on_load(self):
        from building_creator.core.environment import EnvironmentDocument
        doc=hillside();self.assertEqual(4,doc.data['resource_version'])
        old=doc.edited(lambda d:(d.update(resource_version=3),[v.update(resource_version=3) for v in d['vegetation'].values()]))
        restored=EnvironmentDocument.loads(old.dumps())
        self.assertEqual(old.dumps(),restored.dumps());self.assertEqual(3,restored.data['resource_version'])
        future=old.to_dict();future['resource_version']=999
        restored=EnvironmentDocument(future);self.assertTrue(restored.read_only)
        self.assertEqual(future,restored.to_dict())


if __name__=='__main__':unittest.main()
