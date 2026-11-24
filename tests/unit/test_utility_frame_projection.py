from copy import deepcopy
import math
import unittest

from building_creator.core.frames import point
from building_creator.core.utility_connections import project_ports


class UtilityFrameProjectionTests(unittest.TestCase):
    def test_distinct_rigid_frames_project_positions_and_directions_without_mutation(self):
        source={'origin':[12.0,-7.0,2.0],'yaw':math.pi/2,'scale':1}
        target={'origin':[-3.0,5.0,-1.0],'yaw':-math.pi/4,'scale':1}
        endpoint={'frame':source,'ports':[{'channel':'PHASE_A','port_id':'port_a',
                    'position':[2.0,1.0,4.0],'direction':[1.0,0.0,0.0],
                    'future_port_data':{'preserve':[1,2]}}],
                  'future_endpoint_data':{'preserve':True}}
        before=deepcopy(endpoint);target_before=deepcopy(target)
        projected=project_ports(endpoint,target)
        self.assertEqual(before,endpoint);self.assertEqual(target_before,target)
        self.assertEqual({'preserve':[1,2]},projected[0]['future_port_data'])
        expected_world=point(source,endpoint['ports'][0]['position'])
        for actual,expected in zip(point(target,projected[0]['position']),expected_world):
            self.assertAlmostEqual(expected,actual,places=12)
        self.assertAlmostEqual(-math.sqrt(.5),projected[0]['direction'][0],places=12)
        self.assertAlmostEqual(math.sqrt(.5),projected[0]['direction'][1],places=12)
        self.assertEqual(0.0,projected[0]['direction'][2])

    def test_same_frame_preserves_float_values_and_invalid_frame_is_rejected(self):
        frame={'origin':[17.0,-9.0,.25],'yaw':.4321,'scale':1}
        port={'channel':'TELECOM','port_id':'p','position':[.1,.2,.3],
              'direction':[.2,.4,.5],'extension':{'opaque':True}}
        endpoint={'frame':deepcopy(frame),'ports':[port]};before=deepcopy(endpoint)
        projected=project_ports(endpoint,frame)
        self.assertEqual([port],projected);self.assertIsNot(projected[0],port)
        self.assertEqual(before,endpoint)
        for invalid in ({'origin':[0,0,0],'yaw':0,'scale':2},
                        {'origin':[0,0,0],'yaw':float('nan'),'scale':1}):
            with self.subTest(frame=invalid),self.assertRaises(ValueError):
                project_ports(endpoint,invalid)
        self.assertEqual(before,endpoint)
