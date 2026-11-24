"""Exact sampled curve frontage geometry; no IDs or document mutation."""
from copy import deepcopy
import math,unittest
from building_creator.core.curve_frontage import candidates,segment_profile
from building_creator.core.road_curves import edit
from building_creator.core.roads import promote,strip_polygons
from building_creator.core.regions import overlap,validate_polygon
from building_creator.core.environment import segment_distance

def road():
    r={'points':[[-30,0,0],[30,0,0]],'width':4.,'sidewalk':1.,'blend':3.,'extensions':{}}
    promote(r,'road_test','region_test');edit(r,r['segment_ids'][0],[-10,8,0],[10,8,0]);return r

class CurveFrontageGeometry(unittest.TestCase):
    def test_both_sides_follow_actual_sampled_road_without_mutating_input(self):
        r=road();original=deepcopy(r);points,_,stations=segment_profile(r,0)
        self.assertGreater(len(points),8)
        for side in ('LEFT','RIGHT'):
            rows=candidates(r,0,side,5,2,8,8,2,1,0)
            self.assertEqual(2,len(rows))
            for row in rows:
                self.assertFalse(row['reasons'],row['reasons']);validate_polygon(row['polygon'])
                self.assertLessEqual(max(overlap(row['polygon'],q) for q in strip_polygons(r,2)),1e-7)
                self.assertLessEqual(min(segment_distance(*row['entry']['front'],a,b)[0] for a,b in zip(row['polygon'],row['polygon'][1:]+row['polygon'][:1])),1e-7)
                edge=row['entry']['road_edge'];self.assertTrue(all(math.isfinite(x) for x in edge))
            self.assertLessEqual(overlap(rows[0]['polygon'],rows[1]['polygon']),1e-7)
        self.assertEqual(original,r)

    def test_overflow_and_invalid_parameters_are_explicit(self):
        r=road();length=segment_profile(r,0)[2][-1]
        row=candidates(r,0,'LEFT',length-1,1,4,8,2,0,0)[0]
        self.assertTrue(any('끝' in reason for reason in row['reasons']))
        for kwargs in ({'side':'GUESS'},{'width':float('nan')},{'entry_angle':81}):
            args={'side':'LEFT','offset':5,'count':1,'width':8,'depth':8,'setback':2,'gap':0,'entry_angle':0};args.update(kwargs)
            with self.assertRaises(ValueError):candidates(r,0,**args)

    def test_dense_boundary_is_not_silently_decimated(self):
        r=road();row=candidates(r,0,'RIGHT',0,1,segment_profile(r,0)[2][-1],5,1,0,0)[0]
        points,_,_=segment_profile(r,0)
        self.assertEqual(len(points)*2,len(row['polygon']))
        if len(row['polygon'])>128:self.assertTrue(row['reasons'])

if __name__=='__main__':unittest.main()
