import unittest
from building_creator.generators.districts import commercial,commercial_buildings,green
from building_creator.generators.environment import EnvironmentGenerator


class DistrictDevelopmentTests(unittest.TestCase):
    def test_commercial_spacing_realizes_requested_street_shops_and_fixture_distance(self):
        from building_creator.core.facilities import check_collisions
        from building_creator.core.road_frontage import KEY,resolve
        draft=commercial(street_width=8.,shop_spacing=72.,fixture_spacing=21.)
        raw=draft.dumps()
        env,city,_=commercial_buildings(draft)
        self.assertEqual(raw,draft.dumps())
        d=env.data
        x_positions=[]
        for p in city.data['placements'].values():
            parcel=d['parcels'][d['sites'][p['site_id']]['parcel_id']]
            front=parcel['extensions'][KEY]
            road=d['roads'][front['road_id']]
            resolve(road,front)
            self.assertEqual(8.,road['width'])
            if p['position'][1]>0:
                x_positions.append(p['position'][0])
        self.assertEqual(2,len(x_positions))
        self.assertAlmostEqual(72.,max(x_positions)-min(x_positions))
        fixtures={f['asset_kind']:f for f in d['facilities'].values()}
        self.assertAlmostEqual(21.,abs(fixtures['BENCH']['position'][0]-fixtures['VENDING_DRINK']['position'][0]))
        for fid,f in d['facilities'].items():
            check_collisions(d,fid,f)
        self.assertEqual(4,len(next(iter(d['road_junctions'].values()))['crossings']))

    def test_commercial_rejects_unsafe_dimensions_and_layouts(self):
        for values in ({'street_width':31.},{'shop_spacing':12.},{'fixture_spacing':.5},
                       {'fixture_spacing':float('nan')},{'shop_spacing':250.}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                commercial(**values)

    def test_commercial_has_real_connected_streets_shop_sites_plaza_and_bound_assets(self):
        e,c,items=commercial_buildings(commercial());d=e.data;raw=e.dumps()
        self.assertEqual(1,len(d['road_junctions']));self.assertEqual(4,len(next(iter(d['road_junctions'].values()))['crossings']))
        self.assertEqual(3,len(c.data['placements']));self.assertTrue(all(i['blueprint'].to_dict()['parameters']['architecture.ground_use']=='SHOP' for i in items))
        self.assertEqual(1,sum(bool(p.get('yard')) for p in d['parcels'].values()));self.assertEqual(10,len(d['facilities']));self.assertEqual(4,sum(f['asset_kind']=='SIGN_SPEED' for f in d['facilities'].values()))
        self.assertTrue(all(f.get('surface_binding') for f in d['facilities'].values()))
        with self.assertRaisesRegex(ValueError,'최종 게이트'):EnvironmentGenerator().generate(e)
        p=EnvironmentGenerator(_development_regions=('COMMERCIAL',)).generate(e)
        for prefix in ('junction:','crossing:','facility:','yard:'):self.assertTrue(any(x.component['semantic'].startswith(prefix) for x in p.components))
        self.assertEqual(raw,e.dumps())

    def test_green_actual_path_groves_rock_and_rest_assets(self):
        e=green();raw=e.dumps();self.assertTrue(e.data['strokes']);self.assertEqual(4,len(e.data['facilities']))
        g=EnvironmentGenerator(_development_regions=('GREEN',));p=g.generate(e)
        groups=next(iter(e.data['vegetation'].values()))['frozen_points'];self.assertTrue(all(groups[k] for k in ('TREE','SHRUB','GRASS','ROCK')))
        self.assertTrue(any(x.component['semantic'].startswith('road:') for x in p.components));self.assertEqual(raw,e.dumps())

    def test_infrastructure_is_independent_of_shop_style_and_new_ids(self):
        a,b=commercial(infrastructure='KR'),commercial(infrastructure='JP')
        xa=list(next(iter(a.data['road_junctions'].values()))['crossings'].values());xb=list(next(iter(b.data['road_junctions'].values()))['crossings'].values())
        self.assertTrue(all(x['infrastructure_rule']=='KR' for x in xa));self.assertTrue(all(x['infrastructure_rule']=='JP' for x in xb))
        ga,gb=green(seed=7),green(seed=7);self.assertNotEqual(ga.building_id,gb.building_id);self.assertEqual(next(iter(ga.data['vegetation'].values()))['frozen_points'],next(iter(gb.data['vegetation'].values()))['frozen_points'])


if __name__=='__main__':unittest.main()
