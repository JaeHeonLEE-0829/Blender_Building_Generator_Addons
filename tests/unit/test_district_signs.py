import unittest
from building_creator.generators.districts import industrial,commercial
from building_creator.core.road_signs import validate
from building_creator.core.road_lanes import layout

class DistrictSignTests(unittest.TestCase):
 def test_new_industrial_KR_JP_signs_bound_to_actual_no_sidewalk_road(self):
  for rule in ('KR','JP'):
   e=industrial(infrastructure=rule,origin=[17.25,-21.5,2.25]);d=e.data;signs=[f for f in d['facilities'].values() if f['asset_kind']=='SIGN_SPEED'];self.assertEqual(2,len(signs));self.assertEqual('1.48.0',d['version'])
   self.assertEqual({'FORWARD','REVERSE'},{f['road_sign']['travel'] for f in signs})
   for f in signs:
    self.assertEqual('ROADSIDE',f['surface_binding']['mode']);self.assertEqual(0,d['roads'][f['surface_binding']['road_id']]['sidewalk']);self.assertEqual(rule,validate(d,f)['rule']);self.assertEqual('RIGHT' if rule=='KR' else 'LEFT',layout(d['roads'][f['surface_binding']['road_id']])['forward_side']);self.assertTrue(f['support']);self.assertAlmostEqual(.03,f['position'][2])
 def test_new_commercial_signs_keep_four_crossings_and_original_six_assets(self):
  for rule in ('KR','JP'):
   e=commercial(infrastructure=rule);d=e.data;signs=[f for f in d['facilities'].values() if f['asset_kind']=='SIGN_SPEED'];self.assertEqual(4,len(signs));self.assertEqual(6,sum(f['asset_kind']!='SIGN_SPEED' for f in d['facilities'].values()));self.assertEqual(4,len(next(iter(d['road_junctions'].values()))['crossings']))
   for f in signs:self.assertEqual('SIDEWALK',f['surface_binding']['mode']);self.assertEqual(rule,validate(d,f)['rule']);self.assertEqual('RIGHT' if rule=='KR' else 'LEFT',layout(d['roads'][f['surface_binding']['road_id']])['forward_side'])

if __name__=='__main__':unittest.main()
