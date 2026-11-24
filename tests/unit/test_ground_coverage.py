"""Complete union coverage without splitting fragments by disjoint triangles."""
from pathlib import Path
import json,unittest,random
from unittest.mock import patch
from building_creator.core import ground_surface as surface


class GroundCoverageTests(unittest.TestCase):
    def test_disjoint_triangles_retain_fragments_and_all_real_overlap_is_subtracted(self):
        polygon=[[0,0],[1,0],[0,1]]
        triangles=[[[1.1+i*.004,.9],[.8,.8+i*.003],[1.2,.5+i*.002]] for i in range(40)]
        with patch.object(surface,'clip_halfplane',wraps=surface.clip_halfplane) as clipped:
            self.assertAlmostEqual(.5,surface.uncovered_area(polygon,triangles),places=11)
            self.assertAlmostEqual(0,surface.uncovered_area(polygon,[*triangles,polygon]),places=11)
            # Work must stay bounded by the input, not grow through fragments
            # created by triangles which have no finite intersection.
            self.assertLess(clipped.call_count,20*len(triangles))

    def test_native_recorded_real_crack_remains_blocked(self):
        root=Path(__file__).resolve().parents[2]
        record=root/'tests/fixtures/ground_coverage_native_crack_049bfe.json'
        value=json.loads(record.read_text(encoding='utf8'))
        missing=surface.uncovered_area(value['polygon'],value['triangles'])
        self.assertGreater(missing,1e-8);self.assertAlmostEqual(1.0052548715057216e-7,missing,delta=1e-9)

    def test_tiny_holes_overlap_order_and_outside_still_require_complete_support(self):
        half=.00025;v=[[-1,-1],[1,-1],[1,1],[-1,1],[-half,-half],[half,-half],[half,half],[-half,half]]
        triangles=[[v[i] for i in t] for a,b,c,d in ((0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)) for t in ((a,b,c),(a,c,d))]
        polygon=[[-.2,-.2],[.2,-.2],[.2,.2],[-.2,.2]]
        for seed in range(4):
            ordered=triangles*2;random.Random(seed).shuffle(ordered)
            self.assertAlmostEqual(half*half*4,surface.uncovered_area(polygon,ordered),delta=1e-12)
            self.assertLess(surface.uncovered_area(polygon,[*ordered,[v[4],v[5],v[6]],[v[4],v[6],v[7]]]),1e-12)
        self.assertAlmostEqual(.01,surface.uncovered_area([[2,2],[2.1,2],[2.1,2.1],[2,2.1]],triangles),places=12)
