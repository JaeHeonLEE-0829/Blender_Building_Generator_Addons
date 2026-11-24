import unittest
from building_creator.generators.districts import industrial,industrial_buildings
from building_creator.generators.environment import EnvironmentGenerator


class IndustrialDevelopmentTests(unittest.TestCase):
    def test_plot_gap_rejects_overlap_and_missing_road_frontage(self):
        for gap in (0., -1., 47., float('nan')):
            with self.subTest(gap=gap), self.assertRaisesRegex(ValueError, '필지 간격'):
                industrial(size=192., plot_gap=gap)

    def test_plot_gap_carries_through_to_factories_and_occupied_sites(self):
        environment = industrial(size=192., plot_gap=24.)
        before = environment.dumps()
        realized, city, _ = industrial_buildings(environment)
        parcels = realized.data['parcels']
        extents = sorted((min(p[0] for p in parcel['polygon']),
                          max(p[0] for p in parcel['polygon'])) for parcel in parcels.values())
        self.assertAlmostEqual(extents[1][0] - extents[0][1], 24.)
        for placement in city.data['placements'].values():
            site = realized.data['sites'][placement['site_id']]
            polygon = parcels[site['parcel_id']]['polygon']
            center_x = sum(p[0] for p in polygon) / len(polygon)
            self.assertAlmostEqual(placement['position'][0], center_x)
        self.assertEqual(before, environment.dumps())

    def test_initial_frame_is_authored_before_power_endpoint_binding(self):
        from building_creator.core.utility_connections import layout
        e=industrial(origin=(17.25,-21.5,2.25),infrastructure='JP');raw=e.dumps()
        self.assertTrue(all(f['origin']==[17.25,-21.5,2.25] for f in e.data['frames'].values()))
        for span in e.data['utility_spans'].values():
            self.assertTrue(all(b['frame']['origin']==[17.25,-21.5,2.25] for b in span['endpoint_binding']));self.assertTrue(layout(e.data,span))
        self.assertEqual(raw,e.dumps())

    def test_existing_factory_loading_yards_gates_and_four_channel_power(self):
        e,c,items=industrial_buildings(industrial());raw=e.dumps();d=e.data
        self.assertEqual(2,len(c.data['placements']));self.assertTrue(all(i['blueprint'].to_dict()['parameters']['building.type']=='FACTORY' for i in items))
        self.assertEqual(2,len(d['fences']));self.assertTrue(all(f['gate']['kind']=='SLIDE' and f['gate']['width']==4 for f in d['fences'].values()))
        self.assertEqual(4,sum(len(p['yard']['patches']) for p in d['parcels'].values()))
        self.assertEqual(6,len(d['facilities']));self.assertEqual(4,sum(f['asset_kind'].startswith('POLE_') for f in d['facilities'].values()));self.assertEqual(2,sum(f['asset_kind']=='SIGN_SPEED' for f in d['facilities'].values()));self.assertEqual(3,len(d['utility_spans']));self.assertTrue(all(len(s['channels'])==4 for s in d['utility_spans'].values()))
        with self.assertRaisesRegex(ValueError,'최종 게이트'):EnvironmentGenerator().generate(e)
        plan=EnvironmentGenerator(_development_regions=('INDUSTRIAL',)).generate(e)
        for prefix in ('fence:','yard:','wire:'):self.assertTrue(any(x.component['semantic'].startswith(prefix) for x in plan.components),prefix)
        self.assertEqual(raw,e.dumps())


if __name__=='__main__':unittest.main()
