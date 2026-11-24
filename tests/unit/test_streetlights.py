import unittest
from copy import deepcopy
from test_facilities import fixture,FLAT
from building_creator.application.commands.facilities import propose
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.environment import EnvironmentGenerator

class StreetlightTests(unittest.TestCase):
 def test_same_facility_derives_native_light_and_mesh_and_keeps_unknown_values(self):
    e,c,v,r=fixture();q=propose(e,c,r,'CREATE',kind='STREETLIGHT',position=[20,30],surface_triangles=FLAT);self.assertFalse(q['blocked'],q['report']['reasons']);fid=q['report']['facility_id'];e=q['environment'];a=EnvironmentGenerator().generate(e);body=next(x for x in a.components if x.component['semantic']=='facility:'+fid);lamp=next(x for x in a.components if x.component['semantic']=='facility-light:'+fid);self.assertEqual('ENV_LIGHT',lamp.geometry_value('kind'));self.assertEqual([20,29.33,4.95],lamp.geometry_value('position'));self.assertEqual(150,lamp.geometry_value('energy'))
    e=e.edited(lambda d:d['facilities'][fid]['lighting'].update(future={'kept':[3]}));q=propose(e,c,r,'MOVE',facility_id=fid,position=[20,30],surface_triangles=FLAT,lighting={'enabled':True,'energy':225,'color':[.8,.9,1.]});self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual({'kept':[3]},q['report']['after']['lighting']['future']);b=EnvironmentGenerator().generate(q['environment']);self.assertEqual(body.hash,b.by_id[body.component_id].hash);self.assertNotEqual(lamp.hash,b.by_id[lamp.component_id].hash);self.assertEqual(set(a.by_id),set(b.by_id));self.assertEqual(c.dumps(),q['city'].dumps());self.assertEqual(b.hash,EnvironmentGenerator().generate(q['environment']).hash)
    off=propose(q['environment'],c,r,'MOVE',facility_id=fid,position=[20,30],surface_triangles=FLAT,lighting={'enabled':False,'energy':225,'color':[.8,.9,1.]});plan=EnvironmentGenerator().generate(off['environment']);self.assertEqual(0,plan.by_id[lamp.component_id].geometry_value('energy'));self.assertIn('facility_lamp_off',plan.by_id[body.component_id].geometry_value('materials'))
 def test_future_light_is_read_only_invalid_power_blocked_nonlight_unknown_not_deleted(self):
    e,c,v,r=fixture();q=propose(e,c,r,'CREATE',kind='STREETLIGHT',position=[20,30],surface_triangles=FLAT);e=q['environment'];fid=q['report']['facility_id'];d=e.to_dict();d['facilities'][fid]['lighting']['version']='99.0.0';future=EnvironmentDocument(d);self.assertTrue(future.read_only);self.assertEqual(d,future.to_dict());blocked=propose(e,c,r,'MOVE',facility_id=fid,position=[20,30],surface_triangles=FLAT,lighting={'enabled':True,'energy':-1,'color':[1,1,1]});self.assertTrue(blocked['blocked']);self.assertEqual(e.dumps(),blocked['environment'].dumps())
    q=propose(e,c,r,'CREATE',kind='BIN',position=[-20,30],surface_triangles=FLAT);bin_id=q['report']['facility_id'];e=q['environment'].edited(lambda d:d['facilities'][bin_id].update(lighting={'future_nonlamp_payload':'keep'}))
    with self.assertRaisesRegex(ValueError,'미지'):propose(e,c,r,'REMOVE',facility_id=bin_id)

 def test_previous_published_prop_geometry_bytes_are_unchanged(self):
    from building_creator.generators.living import geometry
    from building_creator.assets.living import resolve
    from building_creator.core.values import digest,stable_id
    # Golden outputs from immutable published0.8.29 ZIP099864d5, including1.0.0 and1.0.1 drink assets.
    golden={'VENDING_DRINK:1.0.0': 'c9004e5f7cd7aee1bad4845a413db6c2e042c45351f4448cfbe89b8dd8d1a5ad', 'VENDING_CUP:1.0.0': 'ab3731c5a2a247d1d49ff24c69b667c1a799734300915fdfa34b7477d3ef603b', 'BENCH:1.0.0': 'f90276944bd42859b0df8bc41db1b28c8ec9baedd62032cb16237e9261be5016', 'BIN:1.0.0': '11c9298a7d8d79bc699c9fc5d26bac2274f379398bb707c4025067eb34312a89', 'VENDING_DRINK:1.0.1': '32ec0314daf925bec5fe1c58231a8a2a1acad22ae42a01e283b639194becf632'}
    for key,expected in golden.items():
      kind,version=key.split(':');binding=resolve(kind,{'asset_id':stable_id('ast','living-prop-v1',kind),'asset_version':version,'binding_mode':'EXACT'})['binding'];self.assertEqual(expected,digest(geometry(kind,binding)),key)

 def test_unknown_nested_light_payload_is_not_silently_deleted(self):
    e,c,v,r=fixture();q=propose(e,c,r,'CREATE',kind='STREETLIGHT',position=[20,30],surface_triangles=FLAT);fid=q['report']['facility_id'];e=q['environment'].edited(lambda d:d['facilities'][fid]['lighting'].update(future_control={'unchanged':[7,8]}));before=e.dumps()
    with self.assertRaisesRegex(ValueError,'미지'):propose(e,c,r,'REMOVE',facility_id=fid)
    self.assertEqual(before,e.dumps())
