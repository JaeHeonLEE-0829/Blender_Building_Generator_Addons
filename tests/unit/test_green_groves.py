import math,unittest
from building_creator.generators.districts import green
from building_creator.generators.green import RECEIPT
from building_creator.core.vegetation import KEY,rows,plant_radius,PlacementProtection
from building_creator.generators.environment import EnvironmentGenerator


class GreenGrovesTests(unittest.TestCase):
    def test_actual_separate_groves_open_lawn_and_deterministic_existing_point_authority(self):
        a,b=green(seed=71),green(seed=71);gid=next(iter(a.data['grounds']));sa=a.data['vegetation'][gid];sb=next(iter(b.data['vegetation'].values()))
        self.assertNotEqual(a.building_id,b.building_id);self.assertEqual(sa['frozen_points'],sb['frozen_points']);self.assertEqual(sa['extensions'][KEY],sb['extensions'][KEY]);self.assertEqual(sa['extensions'][RECEIPT]['options'],sb['extensions'][RECEIPT]['options'])
        receipt=sa['extensions'][RECEIPT];meta=sa['extensions'][KEY]['entities'];self.assertEqual(set(range(4)),{meta[p[6]]['grove'] for p in sa['frozen_points']['TREE']});self.assertTrue(all(sa['frozen_points'][k] for k in ('TREE','SHRUB','GRASS','ROCK')))
        protection=PlacementProtection(a.data,gid)
        for kind,p in rows(sa):
            self.assertIsNone(protection.reason(*p[:2],plant_radius(kind,p[3])))
            if kind!='GRASS':self.assertGreaterEqual(math.hypot(*p[:2])-plant_radius(kind,p[3]),receipt['options']['open_radius'])
        raw=a.dumps();g=EnvironmentGenerator(_development_regions=('GREEN',));plan=g.generate(a);self.assertEqual(raw,a.dumps());self.assertTrue(any(e.component['semantic'].startswith('scatter:') for e in plan.components))
        self.assertNotEqual(sa['frozen_points'],next(iter(green(seed=72).data['vegetation'].values()))['frozen_points'])

    def test_explicit_recipe_controls_and_invalid_combinations_not_clamped(self):
        e=green(path_width=3.2,grove_radius=14.,tree_spacing=5.,open_radius=24.,facility_spacing=42.);s=next(iter(e.data['vegetation'].values()));self.assertEqual(3.2,next(iter(e.data['roads'].values()))['width']);self.assertEqual(24.,s['extensions'][RECEIPT]['options']['open_radius'])
        benches=[f for f in e.data['facilities'].values() if f['asset_kind']=='BENCH'];self.assertEqual(42.,abs(benches[0]['position'][0]-benches[1]['position'][0]));self.assertTrue(any(f['asset_kind']=='STREETLIGHT' for f in e.data['facilities'].values()))
        for kwargs in ({'tree_spacing':0},{'grove_radius':8.,'tree_spacing':12.},{'open_radius':100.},{'path_width':float('nan')},{'facility_spacing':200.},{'other':1}):
            with self.assertRaises(ValueError):green(**kwargs)

    def test_existing_brush_keeps_grove_variation_manual_locks_exclusions_and_creation_receipt(self):
        from building_creator.application.commands.vegetation import stroke
        from building_creator.core.city import CityDocument
        from building_creator.generators.environment import surface_sampler
        e=green();gid=next(iter(e.data['grounds']));s=e.data['vegetation'][gid];trees=s['frozen_points']['TREE'];locked,manual=trees[:2];receipt=s['extensions'][RECEIPT]
        e=e.edited(lambda d:[d['vegetation'][gid]['extensions'][KEY]['entities'][locked[6]].update(locked=True),d['vegetation'][gid]['extensions'][KEY]['entities'][manual[6]].update(user_modified=True,manual=True,future={'keep':False})]);raw=e.dumps();g=EnvironmentGenerator(_development_regions=('GREEN',));plan=g.generate(e);sample=surface_sampler(e.data['grounds'][gid],e.data['grounds'][gid]['bounds'],[],list(e.data['roads'].values()),e.data['strokes']);city=CityDocument().edited(lambda d:d.update(version='1.2.0'))
        q=stroke(e,city,gid,plan,[locked[:3]],'REMOVE',{'radius':14.},sample);after=q['environment'];settings=after.data['vegetation'][gid];actual={p[6]:p for _,p in rows(settings)}
        self.assertEqual(locked,actual[locked[6]]);self.assertEqual(manual,actual[manual[6]]);self.assertTrue(q['report']['removed']);self.assertIn(locked[6],q['report']['protected']);self.assertEqual(receipt,settings['extensions'][RECEIPT]);self.assertEqual(raw,e.dumps())
        add=stroke(after,city,gid,g.generate(after),[locked[:3]],'ADD',{'radius':4.},sample);self.assertFalse(add['report']['added']);self.assertTrue(add['report']['skipped']);self.assertEqual(settings['extensions'][KEY]['removed'],add['environment'].data['vegetation'][gid]['extensions'][KEY]['removed'])
