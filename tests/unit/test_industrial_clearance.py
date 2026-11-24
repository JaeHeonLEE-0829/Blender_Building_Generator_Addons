import math,unittest
from copy import deepcopy
from building_creator.assets.industrial_vehicle import resolve,KIND
from building_creator.core.industrial_clearance import zones,validate_yard,markings


class IndustrialClearanceTests(unittest.TestCase):
    def source(self):
        asset=resolve();yard={'yard_id':'yard_test','polygon':[[-20,-20],[20,-20],[20,20],[-20,20]],'surface':[[[-20,-20,0],[20,-20,0],[20,20,0]],[[-20,-20,0],[20,20,0],[-20,20,0]]]}
        value={'version':'1.0.0','vehicle_kind':KIND,'asset_binding':asset['binding'],'turn_center':[-5,0],'turn_radius':8.,'loading_center':[13,0],'loading_length':10.,'loading_width':4.,'loading_yaw':math.pi/2}
        return yard,value

    def test_vehicle_asset_anchors_ports_clearance_size_and_exact_binding(self):
        result=resolve();self.assertTrue(result['anchors']);self.assertEqual([1,0,0],result['ports'][0]['direction']);self.assertEqual([8.6,3.1,4.],result['clearance'][0]['dimensions']);self.assertEqual(result['size_range']['min'],result['size_range']['max'])
        self.assertEqual(result,resolve(KIND,result['binding']))
        with self.assertRaises(ValueError):resolve('NEAREST_SMALLER')
        bad=deepcopy(result['binding']);bad['asset_version']='9.0.0'
        with self.assertRaises(ValueError):resolve(KIND,bad)

    def test_continuous_outer_radius_bounds_all_rigid_vehicle_poses(self):
        yard,value=self.source();result=validate_yard(yard,value);clear=result['asset']['clearance'][0];cx=clear['transform']['position'][0];length,width=clear['dimensions'][:2];r=value['turn_radius'];outer=math.hypot(r+width/2,cx+length/2);self.assertEqual(outer,result['outer_radius'])
        for i in range(720):
            t=i*math.pi/360
            for x,y in ((cx-length/2,-width/2),(cx+length/2,-width/2),(cx+length/2,width/2),(cx-length/2,width/2)):
                point=[(r-y)*math.cos(t)-x*math.sin(t),(r-y)*math.sin(t)+x*math.cos(t)];self.assertLessEqual(math.hypot(*point),outer+1e-12)

    def test_insufficient_yard_concavity_overlap_or_invalid_vehicle_are_explicit_blocks(self):
        yard,value=self.source();before=deepcopy((yard,value))
        for fields in ({'turn_radius':7.9},{'turn_center':[0,15]},{'loading_center':[-5,0]},{'loading_width':2.5},{'loading_yaw':float('nan')},{'turn_center':'guess'}):
            with self.assertRaises(ValueError):validate_yard(yard,{**value,**fields})
        concave={**yard,'polygon':[[-20,-20],[20,-20],[20,20],[0,20],[0,5],[-20,5]]}
        with self.assertRaisesRegex(ValueError,'회전'):validate_yard(concave,value)
        self.assertEqual(before,(yard,value))

    def test_paint_preserves_exact_captured_support_and_never_drives_acceptance(self):
        from building_creator.core.ground_surface import mesh_height
        yard,value=self.source();yard=deepcopy(yard)
        for tri in yard['surface']:
            for p in tri:p[2]=.03*p[0]
        before=deepcopy(yard);mesh=markings(yard,value);self.assertTrue(mesh['faces']);self.assertEqual(before,yard)
        for p in mesh['vertices']:self.assertAlmostEqual(.03*p[0]+.028,p[2],places=10)
        # The actual disk uses its analytic radius even where a128-gon would
        # inscribe a chord and leave a small unsafe region between vertices.
        radius=mesh['outer_radius'];bad={**value,'turn_center':[-20+radius-.0001,0]}
        with self.assertRaisesRegex(ValueError,'회전'):validate_yard(yard,bad)
        for tri in yard['surface']:
            for p in tri:p[2]=.051*p[0]
        with self.assertRaisesRegex(ValueError,'5%'):validate_yard(yard,value)
