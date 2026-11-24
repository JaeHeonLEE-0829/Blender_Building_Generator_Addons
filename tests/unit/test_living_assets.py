import math,sys,unittest
from building_creator.assets.living import registry,resolve,PROFILES
from building_creator.generators.living import geometry
from building_creator.core.values import digest

class LivingAssetTests(unittest.TestCase):
 def test_asset_contract_and_independent_architecture(self):
    # Immutable legacy revisions coexist with the later pole revisions. Count
    # semantic coverage rather than freezing a historical revision count.
    self.assertEqual(set(PROFILES),{a.to_dict()['semantic'].removeprefix('LIVING.') for a in registry().all()})
    for kind in PROFILES:
      a=resolve(kind);self.assertTrue(a['anchors']);self.assertTrue(a['ports']);self.assertTrue(a['clearance']);self.assertEqual(PROFILES[kind]['dimensions'],a['size_range']['min']);self.assertEqual(a['size_range']['min'],a['size_range']['max'])
      self.assertEqual([0,1,0] if kind.startswith('POLE_') else [0,-1,0],a['ports'][0]['direction']);self.assertEqual('EXACT',a['binding']['binding_mode'])
 def test_detailed_bounded_deterministic_real_meshes(self):
    for kind in PROFILES:
      g=geometry(kind);self.assertEqual(digest(g),digest(geometry(kind)));self.assertGreater(len(g['faces']),70);self.assertEqual(len(g['faces']),len(g['face_materials']))
      self.assertTrue(all(len(face)>=3 and all(0<=i<len(g['vertices']) for i in face) for face in g['faces']))
      w,d,h=PROFILES[kind]['dimensions']
      for x,y,z in g['vertices']:
        self.assertTrue(all(math.isfinite(v) for v in (x,y,z)));self.assertLessEqual(abs(x),w/2+1e-9);self.assertLessEqual(abs(y),d/2+1e-9);self.assertGreaterEqual(z,-1e-9);self.assertLessEqual(z,h+1e-9)
      self.assertIn('facility_dark',g['materials']);self.assertNotIn('bpy',sys.modules)
 def test_unknown_asset_not_substituted(self):
    with self.assertRaises(ValueError):geometry('CUSTOM_UNKNOWN')

 def test_immutable_legacy_binding_and_new_control_collection_recess(self):
    from building_creator.core.values import stable_id
    old=resolve('VENDING_DRINK',{'asset_id':stable_id('ast','living-prop-v1','VENDING_DRINK'),'asset_version':'1.0.0','binding_mode':'EXACT'})
    new=resolve('VENDING_DRINK');self.assertEqual('1.0.1',new['binding']['asset_version']);self.assertNotEqual(old['binding']['content_hash'],new['binding']['content_hash']);self.assertEqual(old['binding']['asset_id'],new['binding']['asset_id'])
    legacy=geometry('VENDING_DRINK',old['binding']);current=geometry('VENDING_DRINK');self.assertGreater(len(current['faces']),len(legacy['faces']))
    # Exact old bytes are also checked against the previously saved native plan.
    self.assertEqual(old['binding'],legacy['living_asset']['binding'])
    for surface in ((.34,-.39,1.36),(-.2,-.39,.32)):
      opaque=[]
      for face,mi in zip(current['faces'],current['face_materials']):
        if current['materials'][mi]!='facility_red':continue
        vs=[current['vertices'][i] for i in face]
        if all(abs(v[1]+.39)<1e-9 for v in vs) and min(v[0] for v in vs)<surface[0]<max(v[0] for v in vs) and min(v[2] for v in vs)<surface[2]<max(v[2] for v in vs):opaque.append(face)
      self.assertFalse(opaque,'Control/collection opening is covered by cabinet front')

 def test_streetlight_asset_declares_emitter_anchor_and_power_port(self):
    a=resolve('STREETLIGHT');self.assertEqual('AREA',a['light']['type']);self.assertEqual([0,0,-1],a['light']['direction']);self.assertTrue(any(v['role']=='LIGHT.EMITTER' for v in a['anchors']));self.assertTrue(any(v['type']=='UTILITY.POWER' for v in a['ports']))
