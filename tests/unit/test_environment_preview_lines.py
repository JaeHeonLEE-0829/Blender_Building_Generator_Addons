from copy import deepcopy
import unittest,math
from building_creator.blender.environment_preview import lines
from building_creator.core.frames import point
class EnvironmentPreviewLines(unittest.TestCase):
    def test_native_wire_frame_points_exact_and_input_unchanged(self):
        g={'kind':'ENV_CURVE','points':[[i,0,8-i/100] for i in range(33)],'frame':{'owner_id':'owner','origin':[100,20,3],'yaw':math.pi/2}};before=deepcopy(g)
        expected=[point(g['frame'],q) for a,b in zip(g['points'],g['points'][1:]) for q in (a,b)]
        self.assertEqual(expected,lines(g));self.assertEqual(64,len(lines(g)));self.assertEqual(before,g)
    def test_existing_mesh_external_and_unknown_type_are_explicit(self):
        mesh={'kind':'ENV_MESH','vertices':[[0,0,0],[1,0,0],[0,1,0]],'faces':[[0,1,2]]};self.assertEqual(6,len(lines(mesh)))
        self.assertEqual(8,len(lines({'kind':'ENV_EXTERNAL','bounds':[0,0,10,10]})))
        self.assertEqual(8,len(lines({'kind':'ENV_LIGHT','position':[1,2,7],'size':.45,'yaw':.3})))
        with self.assertRaisesRegex(ValueError,'FUTURE'):lines({'kind':'FUTURE','points':[]})
