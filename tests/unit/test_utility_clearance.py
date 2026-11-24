from copy import deepcopy
import math,unittest
from building_creator.core.utility_clearance import segment_triangle_distance,point_triangle_distance,queries,line_height,clipped_points,outside_joints,closed_oriented,volume_contains
from building_creator.core.utility_connections import points

class UtilityClearanceTests(unittest.TestCase):
    def test_inside_closed_box_also_rejects_no_boundary_crossing_and_inverted_winding(self):
        from building_creator.generators.geometry import box
        g=box((4,4,4));faces=[[f[0],f[i],f[i+1]] for f in g['faces'] for i in range(1,len(f)-1)];triangles=[[g['vertices'][i] for i in f] for f in faces]
        self.assertTrue(closed_oriented(faces));self.assertFalse(closed_oriented(faces[:-1]));self.assertTrue(volume_contains([0,0,0],triangles));self.assertTrue(volume_contains([.7,.3,-.4],[list(reversed(t)) for t in triangles]));self.assertFalse(volume_contains([3,0,0],triangles))
    def test_joint_exemption_clips_axis_exactly_and_does_not_hide_host_shaft_away_from_port(self):
        pieces=list(outside_joints([0,0,0],[0,2,0],[[0,0,0]]));self.assertEqual(1,len(pieces));self.assertAlmostEqual(.12,pieces[0][0][1]);self.assertEqual([0,2,0],pieces[0][1])
        pieces=list(outside_joints([0,-1,0],[0,1,0],[[0,0,0]]));self.assertEqual(2,len(pieces));self.assertAlmostEqual(-.12,pieces[0][1][1]);self.assertAlmostEqual(.12,pieces[1][0][1])
        # Legacy telecom capY=.32: concrete atY=.14 is .18m away,
        # outside the supported terminal joint, so it must remain checked.
        pieces=list(outside_joints([0,-1,0],[0,.32,0],[[0,.32,0]]));self.assertTrue(any(a[1]<=.14<=b[1] for a,b in pieces))
    def test_triangle_interior_piercing_edge_parallel_and_degenerate_distances(self):
        a,b,c=[0,0,0],[10,0,0],[0,10,0]
        self.assertEqual(0,segment_triangle_distance([2,2,-3],[2,2,3],a,b,c));self.assertEqual(.4,segment_triangle_distance([2,2,.4],[3,2,.4],a,b,c));self.assertEqual(0,segment_triangle_distance([-1,0,0],[2,0,0],a,b,c));self.assertAlmostEqual(math.sqrt(2),point_triangle_distance([-1,-1,0],a,b,c));self.assertEqual(2,segment_triangle_distance([0,0,2],[1,0,2],[0,0,0],[0,0,0],[1,0,0]))

    def test_full_32_segments_joins_and_exact_small_ground_peak_between_samples(self):
        p=points([0,0,6],[6,0,6],.6);before=deepcopy(p);regions=queries(p,.009);self.assertEqual(65,len(regions));self.assertEqual(before,p)
        # Peak is inside the first segment, narrower than its .1875m spacing.
        tri=[[.072,-.008,0],[.088,-.008,0],[.08,.008,2]];hits=list(clipped_points(regions[0]['polygon'],[tri]));self.assertTrue(any(v[2]==2 for v in hits));self.assertLess(min(line_height(regions[0],v)-.009-v[2] for v in hits),4.5)
        for region in regions:self.assertTrue(all(math.isfinite(x) for p in region['polygon'] for x in p))

    def test_affine_surface_clearance_extrema_clipped_not_only_regular_points(self):
        p=points([0,0,8],[6,0,8],.6);regions=queries(p,.0125);flat=[[-1,-1,0],[8,-1,0],[-1,3,0]]
        gaps=[line_height(r,v)-.0125-v[2] for r in regions for v in clipped_points(r['polygon'],[flat])];self.assertGreaterEqual(min(gaps),7.3875-1e-12)
        self.assertEqual([],list(clipped_points([[20,20],[21,20],[21,21],[20,21]],[flat])))
