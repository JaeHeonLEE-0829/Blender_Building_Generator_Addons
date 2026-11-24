import unittest
from collections import Counter
from building_creator.generators.environment import strip_mesh
from building_creator.generators.access import connected
from building_creator.core.regions import overlap,area

class AccessConnection(unittest.TestCase):
 def test_short_lateral_landings_are_closed_nonoverlapping_and_keep_old_ramp(self):
    old=[[-9,3,.15],[-9,8,0],[-8.7,10.5,0],[-8.7,13.5,0]];base=strip_mesh(old,-.9,.9,.02,'sidewalk')
    for offset in (.17,.4,.73,1.3,2.37,-.23):
      connector=strip_mesh([[-9+offset,3,.15],old[0]],-.9,.9,.02,'sidewalk');m=connected(base,connector,.36)
      self.assertTrue({tuple(v) for v in base['vertices']}<={tuple(v) for v in m['vertices']})
      edge=Counter(tuple(sorted((a,b))) for f in m['faces'] for a,b in zip(f,f[1:]+f[:1]));self.assertTrue(edge);self.assertTrue(all(n==2 for n in edge.values()),(offset,edge))
      top=[f for f in m['faces'] if area([m['vertices'][i] for i in f])>1e-8]
      for i,f in enumerate(top):
        a=[m['vertices'][v][:2] for v in f]
        self.assertGreater(area(a),0)
        for g in top[i+1:]:self.assertLess(overlap(a,[m['vertices'][v][:2] for v in g]),1e-7,offset)
      self.assertLessEqual(max(v[1] for v in m['vertices']),max(v[1] for v in base['vertices'])+1e-8)
if __name__=='__main__':unittest.main()
