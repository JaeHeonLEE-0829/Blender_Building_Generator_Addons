import unittest
from building_creator.core.environment import EnvironmentDocument, ground_choice, SpatialIndex, conflicts
from building_creator.core.city import CityDocument, placement
from building_creator.core.values import new_id
from building_creator.generators.environment import hillside, EnvironmentGenerator, constrained_height
from building_creator.application.commands.environment import connect_placement, height_stroke, road_edit, EnvironmentConflict


class EnvironmentTests(unittest.TestCase):
    def test_reserved_unimplemented_graphs_are_not_silently_omitted(self):
        env=hillside(size=32)
        water=env.edited(lambda d:d['water_nodes'].__setitem__('node',{'height':0}))
        with self.assertRaisesRegex(ValueError,'water_nodes'):EnvironmentGenerator().generate(water)
        mountain=env.edited(lambda d:next(iter(d['regions'].values())).update(kind='MOUNTAIN'))
        with self.assertRaisesRegex(ValueError,'게이트'):EnvironmentGenerator(_development_regions=frozenset()).generate(mountain)
        self.assertTrue(EnvironmentGenerator().generate(mountain).components)
    def test_cached_scatter_preserves_historical_random_stream(self):
        import random,math
        from building_creator.core.values import seed_for
        from building_creator.generators.environment import scatter_candidate
        for seed in (0,42,123456):
            for ix,iy in ((-40,50),(0,0),(12,-28)):
                rng=random.Random(seed_for(seed,ix,iy))
                expected=tuple(rng.random() for _ in range(4))+(rng.uniform(.8,1.2),rng.random()*math.tau)
                self.assertEqual(expected,scatter_candidate(seed,ix,iy))

    def test_seeded_plan_reuses_unedited_roads_and_sites(self):
        env,city=self.linked();gen=EnvironmentGenerator();before=gen.generate(env)
        reopened=EnvironmentGenerator();reopened.seed(env,before)
        after=reopened.generate(env)
        self.assertEqual(before.hash,after.hash)
        self.assertEqual(0,reopened.metrics['site_generated'])
        self.assertEqual(0,reopened.metrics['road_generated'])
        self.assertEqual(0,reopened.metrics['components_hashed'])
        self.assertEqual(0,reopened.metrics['tile_dependency_queries'])

    def test_local_edit_queries_only_changed_tile_dependencies(self):
        env,city=self.linked();planner=EnvironmentGenerator();planner.generate(env)
        changed=height_stroke(env,self.gid,(0,25,0),10,.1)
        actual=planner.generate(changed)
        self.assertGreater(planner.metrics['terrain_reused'],0)
        self.assertEqual(planner.metrics['terrain_generated'],planner.metrics['tile_dependency_queries'])
        self.assertEqual(EnvironmentGenerator().generate(changed).hash,actual.hash)

    def setUp(self):
        self.env = hillside()
        self.gid = next(iter(self.env.data['grounds']))
        self.city = CityDocument()
        self.bid = new_id('bldg')
        self.p = placement(self.bid, (0, 14, 1.))
        def populate(d):
            d['designs'][self.bid] = {'design_id': self.bid, 'name': 'House'}
            d['placements'][self.p['placement_id']] = self.p
        self.city = self.city.edited(populate)
        self.shape = {'width': 10, 'depth': 8}

    def linked(self):
        return connect_placement(self.env, self.city, self.p['placement_id'], self.shape, self.gid)

    def test_ground_selection_does_not_infer_missing_document(self):
        footprint = [(0, 0), (4, 0), (4, 4), (0, 4)]
        self.assertEqual('CREATE', ground_choice(footprint, [])['action'])
        candidates = [{'object_id': 'a', 'bounds': [-5, -5, 5, 5]}]
        self.assertEqual('CONNECT', ground_choice(footprint, candidates)['action'])
        self.assertEqual('USE', ground_choice(footprint, candidates, 'a')['action'])
        self.assertEqual('RECONNECT', ground_choice(footprint, candidates, 'missing')['action'])
        self.assertEqual('OUTSIDE', ground_choice(footprint, [{'object_id':'a','bounds':[-5,-5,2,2]}])['action'])

    def test_city_migrates_only_at_explicit_connection(self):
        self.assertEqual('1.0.0', CityDocument.loads(self.city.dumps()).data['version'])
        env, city = self.linked()
        self.assertEqual('1.1.0', city.data['version'])
        sid = city.data['placements'][self.p['placement_id']]['site_id']
        self.assertIn(sid, env.data['sites'])
        self.assertEqual('1.0.0', self.city.data['version'])

    def test_brush_preserves_road_and_plot_heights(self):
        env, city = self.linked()
        updated = height_stroke(env, self.gid, (0, 5), 20, 7)
        g = updated.data['grounds'][self.gid]
        sites, roads = list(updated.data['sites'].values()), list(updated.data['roads'].values())
        self.assertEqual(1., constrained_height(g, 0, 14, sites, roads, updated.data['strokes']))
        self.assertAlmostEqual(-.62, constrained_height(g, 0, -8, sites, roads, updated.data['strokes']))
        self.assertEqual(env.data['sites'], updated.data['sites'])

    def test_road_conflict_blocks_without_moving_building(self):
        env, city = self.linked()
        original = city.dumps()
        rid = next(iter(env.data['roads']))
        with self.assertRaises(EnvironmentConflict):
            road_edit(env, rid, points=[[-50, 14, 1], [50, 14, 1]])
        self.assertEqual(original, city.dumps())

    def test_determinism_and_remote_tile_reuse(self):
        gen = EnvironmentGenerator()
        first = gen.generate(self.env)
        self.assertEqual(first.hash, gen.generate(EnvironmentDocument.loads(self.env.dumps())).hash)
        self.assertEqual(0, gen.metrics['terrain_generated'])
        changed = height_stroke(self.env, self.gid, (25, 25), 4, 1)
        after = gen.generate(changed)
        self.assertLess(gen.metrics['terrain_generated'], 5)
        self.assertGreater(gen.metrics['terrain_reused'], 40)
        unchanged = [c for c in first.components if c.component_id in after.by_id and c.hash == after.by_id[c.component_id].hash]
        self.assertGreater(len(unchanged), 40)

    def test_building_move_never_generates_remote_tiles_or_recompiles_designs(self):
        from unittest.mock import patch
        from building_creator.generators import environment as generation
        env,city=self.linked();planner=EnvironmentGenerator();before=planner.generate(env)
        moved=city.edited(lambda d:d['placements'][self.p['placement_id']]['position'].__setitem__(0,2.))
        changed,_=connect_placement(env,moved,self.p['placement_id'],self.shape,self.gid)
        remote={prefix+self.gid+':'+str(cell) for cell,bounds in generation.tile_layout(env.data['grounds'][self.gid])
                if bounds[2]<-20 or bounds[0]>20 for prefix in ('terrain:','scatter:')}
        with patch.object(generation,'tile_mesh',wraps=generation.tile_mesh) as terrain,\
             patch.object(generation,'scatter_points',wraps=generation.scatter_points) as scatter:
            after=planner.generate(changed)
        for call in terrain.call_args_list+scatter.call_args_list:
            bounds=call.args[1]
            self.assertFalse(bounds[2]<-20 or bounds[0]>20,'Remote factory invocation')
        previous={c.component['semantic']:c for c in before.components}
        current={c.component['semantic']:c for c in after.components}
        self.assertGreater(len(remote),20)
        for key in remote:self.assertIs(previous[key],current[key])
        self.assertEqual(0,planner.metrics['shared_buildings_compiled'])
        self.assertEqual(EnvironmentGenerator().generate(changed).hash,after.hash)

    def test_future_extension_and_locked_site_preserved(self):
        env, city = self.linked()
        sid = next(iter(env.data['sites']))
        env = env.edited(lambda d: d['sites'][sid].update(locked=True, extensions={'third.party': {'opaque':[1,2,3]}}))
        moved = city.edited(lambda d: d['placements'][self.p['placement_id']]['position'].__setitem__(0, 10))
        with self.assertRaisesRegex(ValueError, '보호된'):
            connect_placement(env, moved, self.p['placement_id'], self.shape, self.gid)
        self.assertEqual(env.dumps(), EnvironmentDocument.loads(env.dumps()).dumps())

    def test_spatial_index_removal_and_boundary(self):
        idx = SpatialIndex()
        idx.insert('a', (0, 0, 20, 20)); idx.insert('b', (400, 400, 450, 450))
        self.assertEqual(['a'], idx.query((19, 19, 21, 21)))
        idx.remove('a')
        self.assertEqual([], idx.query((0, 0, 40, 40)))

    def test_new_scatter_layout_is_seed_based_not_document_uuid(self):
        a,b=hillside(seed=42),hillside(seed=42)
        def points(doc):
            return [c.payload['geometry']['groups'] for c in EnvironmentGenerator().generate(doc).components
                    if c.payload['geometry']['kind']=='ENV_SCATTER']
        self.assertEqual(points(a),points(b))

    def test_road_section_has_no_open_edges_or_coplanar_curb_caps(self):
        from building_creator.generators.environment import road_mesh
        from collections import Counter
        geometry=road_mesh(next(iter(self.env.data['roads'].values())))
        # The thin paint strip intentionally sits above the road; the road body
        # itself must be a closed, manifold section including sidewalk ends.
        faces=[f for f,m in zip(geometry['faces'],geometry['face_materials']) if geometry['materials'][m]!='marking']
        edges=Counter(tuple(sorted((a,b))) for f in faces for a,b in zip(f,f[1:]+f[:1]))
        self.assertTrue(edges)
        self.assertEqual({2},set(edges.values()))
        self.assertEqual(len(faces),len({tuple(sorted(f)) for f in faces}))


if __name__ == '__main__':
    unittest.main()
