import unittest
from unittest.mock import patch

from building_creator.core import facilities as fac
from building_creator.core.regions import overlap


def square(x, y=0):
    return [[x, y], [x+1, y], [x+1, y+1], [x, y+1]]


def record(x, ground='g', frame='f'):
    return dict(asset_kind='BIN', facility_schema_version=fac.VERSION,
                asset_binding=fac.resolve('BIN')['binding'], position=[x, 0., 0.],
                frame_id=frame, ground_id=ground, yaw=0.)


def document():
    return dict(facilities={'a': record(0), 'b': record(5)}, sites={}, roads={}, fences={},
                frames={'f': {'origin':[0, 0, 0], 'yaw':0.}},
                grounds={'g':{'kind':'TERRAIN'}, 'g2':{'kind':'TERRAIN'}})


class CollisionProjectionTests(unittest.TestCase):
    def test_exact_overlap_boundaries_and_degenerate_target(self):
        subject = square(0)
        for other in (square(2), square(1), square(1-5e-8), square(1-2e-7),
                      [[10, 10], [10, 10], [10, 10]],
                      [[0,0], [2,0], [2,1], [1,.3], [0,1]]):
            a, b = fac._Footprints([subject]), fac._Footprints([other])
            expected = overlap(subject, other) > 1e-7
            with self.subTest(other=other):
                self.assertEqual(expected, a.intersects(b))
                self.assertEqual(expected, a.intersects(b))

    def test_layout_and_each_world_projection_once_per_document(self):
        d = document()
        d['fences']['remote'] = dict(ground_id='g', frame_id='f')
        result = [{'footprint': square(50)}]
        with patch('building_creator.core.fences.layout', return_value=result) as layout:
            with patch.object(fac, 'world_areas', wraps=fac.world_areas) as world:
                inspect = fac._collision_check(d)
                for fid, v in d['facilities'].items():
                    inspect(fid, v)
                self.assertEqual(2, world.call_count)
                self.assertEqual(1, layout.call_count)
                # A fresh standalone call observes mutations even with the same IDs.
                d['frames']['moved'] = {'origin': [-50,0,0], 'yaw': 0.}
                d['fences']['remote']['frame_id'] = 'moved'
                with self.assertRaisesRegex(ValueError, 'a / remote'):
                    fac.check_collisions(d, 'a', d['facilities']['a'])
                self.assertEqual(2, layout.call_count)

    def test_prospective_record_height_and_ground_partition(self):
        d = document()
        d['sites']['off-layer'] = dict(ground_id='g2', frame_id='absent', polygon=square(0))
        d['frames']['other'] = {'origin': [5,0,0], 'yaw': 0.}
        proposed = record(0, 'g2', 'other')
        with self.assertRaisesRegex(ValueError, 'a / b'):
            fac.check_collisions(d, 'a', proposed)
        proposed['position'][2] = 10
        with self.assertRaisesRegex(KeyError, 'absent'):
            fac.check_collisions(d, 'a', proposed)
        fac.check_collisions(d, 'a', d['facilities']['a'])

    def test_first_failure_and_selected_road_precede_later_invalid_references(self):
        d = document()
        a = d['facilities']['a']
        d['sites']['broken'] = dict(ground_id='bad')
        d['facilities']['unrecognized'] = {}
        d['facilities']['b']['position'][0] = 0
        with self.assertRaisesRegex(ValueError, 'a / b'):
            fac.check_collisions(d, 'a', a)
        d['facilities']['b']['position'][0] = 5
        with self.assertRaisesRegex(ValueError, 'unrecognized'):
            fac.check_collisions(d, 'a', a)
        del d['facilities']['unrecognized']
        with self.assertRaisesRegex(KeyError, 'bad'):
            fac.check_collisions(d, 'a', a)
        d['sites'].clear()
        d['roads']['selected'] = dict(ground_id='bad')
        a['surface_binding'] = {'road_id':'selected'}
        fac.check_collisions(d, 'a', a)
