from copy import deepcopy
import unittest

from building_creator.blender.village_linked_ground import combine_meshes


def tile(normal):
    return {'vertices': [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
            'edges': [[0, 1], [1, 2], [2, 0]], 'faces': [[0, 1, 2]],
            'triangles': [[0, 1, 2]], 'face_materials': [0], 'smooth_faces': [True],
            'uv_maps': {}, 'attributes': [], 'uv_active': None, 'uv_render': None,
            'corner_normals': [[list(normal) for _ in range(3)]]}


class LinkedGroundNormals(unittest.TestCase):
    def test_tile_normals_keep_face_order_and_input_unchanged(self):
        first, second = tile((0, 0, 1)), tile((0, 1, 0))
        before = deepcopy((first, second))
        result, provenance = combine_meshes([(first, ['a'], 'one'), (second, ['b'], 'two')])
        self.assertEqual(result['corner_normals'], first['corner_normals'] + second['corner_normals'])
        self.assertEqual(result['faces'], [[0, 1, 2], [3, 4, 5]])
        self.assertEqual([p['component_id'] for p in provenance], ['one', 'two'])
        self.assertEqual((first, second), before)

    def test_mixed_normal_layout_is_not_filled_or_discarded(self):
        first, second = tile((0, 0, 1)), tile((0, 1, 0))
        del second['corner_normals']
        with self.assertRaisesRegex(ValueError, '법선'):
            combine_meshes([(first, ['a'], 'one'), (second, ['b'], 'two')])
