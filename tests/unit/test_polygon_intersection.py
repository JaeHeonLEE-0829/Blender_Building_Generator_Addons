import unittest,math
from building_creator.core.polygon_intersection import intersection
from building_creator.core.regions import area,overlap,validate_polygon

class PolygonIntersectionTests(unittest.TestCase):
    def check(self,a,b,expected):
        rings=intersection(a,b)
        self.assertAlmostEqual(expected,sum(abs(area(p)) for p in rings),places=7)
        for p in rings:
            validate_polygon(p);self.assertAlmostEqual(abs(area(p)),overlap(p,a),places=7);self.assertAlmostEqual(abs(area(p)),overlap(p,b),places=7)
        for i,p in enumerate(rings):
            for q in rings[i+1:]:self.assertLessEqual(overlap(p,q),1e-7)
        return rings

    def test_rectangle_trapezoid_clockwise_and_collinear_contact(self):
        a=[[0,0],[6,0],[6,4],[0,4]];b=[[2,-1],[4,-1],[5,5],[1,5]]
        rings=self.check(a,b,12);self.assertEqual(rings,intersection(a[::-1],b[::-1]))
        self.check(a,a,24);self.check(a,[[6,0],[8,0],[8,4],[6,4]],0)
        self.check(a,[[6,4],[7,4],[7,5],[6,5]],0)

    def test_concave_intersection_returns_two_real_islands_without_filling_notch(self):
        a=[[0,0],[6,0],[6,6],[4,6],[4,2],[2,2],[2,6],[0,6]]
        rings=self.check(a,[[-1,3],[7,3],[7,5],[-1,5]],8);self.assertEqual(2,len(rings))
        # Original boundary points must remain when in the actual intersection.
        rings=self.check(a,[[-1,2],[7,2],[7,6],[-1,6]],16)
        self.assertTrue(any([2,2] in p for p in rings))

    def test_rotation_fractional_coordinates_area_and_vertex_correspondence(self):
        a=[[0,0],[5.125,0],[5.125,4.375],[0,4.375]];b=[[1.375,-1],[3.625,-1],[3.625,6],[1.375,6]]
        def moved(poly):return [[13.37+x*math.cos(.37)-y*math.sin(.37),-4.19+x*math.sin(.37)+y*math.cos(.37)] for x,y in poly]
        self.check(moved(a),moved(b),2.25*4.375)
