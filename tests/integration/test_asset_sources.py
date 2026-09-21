"""Native asset source snapshots preserve source data and remove temporary IDs."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import bpy
from building_creator.blender.adapters.asset_sources import geometry_from_source, _ids


def document(kind, name, **fields):
    return {'source': {'kind': kind, 'locator': name, **fields}}


class AssetSourceTests(unittest.TestCase):
    def setUp(self):
        self.before = _ids()
        self.collection = bpy.data.collections.new('Asset source test collection')
        bpy.context.scene.collection.children.link(self.collection)
        mesh = bpy.data.meshes.new('Asset source test mesh')
        mesh.from_pydata([(0,0,0), (1,0,0), (1,1,0), (0,1,0)], [], [(0,1,2,3)])
        self.obj = bpy.data.objects.new('Asset source test object', mesh)
        self.collection.objects.link(self.obj)
        self.obj.location = (5, 3, 2)
        bpy.context.view_layer.update()

    def tearDown(self):
        bpy.data.batch_remove([value for pointer,value in _ids().items() if pointer not in self.before])

    def snapshot(self, source, **kwargs):
        before = set(_ids())
        scene = bpy.context.scene
        selected = list(bpy.context.selected_objects)
        active = bpy.context.view_layer.objects.active
        result = geometry_from_source(source, **kwargs)
        self.assertEqual(before, set(_ids()), 'Temporary Blender data leaked')
        self.assertEqual(scene, bpy.context.scene)
        self.assertEqual(selected, list(bpy.context.selected_objects))
        self.assertEqual(active, bpy.context.view_layer.objects.active)
        json.dumps(result, allow_nan=False)
        return result

    def test_object_copies_evaluated_local_mesh_and_material_roles(self):
        material = bpy.data.materials.new('Asset source material')
        material['bc_material_role'] = 'metal'
        self.obj.data.materials.append(material)
        modifier = self.obj.modifiers.new('User solidify', 'SOLIDIFY')
        modifier.thickness = .5
        original = [list(v.co) for v in self.obj.data.vertices]
        matrix = self.obj.matrix_world.copy()
        result = self.snapshot(document('OBJECT', 'object://' + self.obj.name))
        self.assertEqual(8, len(result['vertices']))
        self.assertAlmostEqual(0, min(v[0] for v in result['vertices']))
        self.assertEqual(['metal'], result['materials'])
        self.assertEqual(original, [list(v.co) for v in self.obj.data.vertices])
        self.assertEqual(matrix, self.obj.matrix_world)
        self.assertEqual(1, len(self.obj.modifiers))
        result['vertices'][0][0] = 900
        self.assertEqual(original, [list(v.co) for v in self.obj.data.vertices])

    def test_collection_combines_transforms_and_instance_offset(self):
        second = self.obj.copy()
        self.collection.objects.link(second)
        second.location = (-2, 0, 0)
        second.scale = (-1, 1, 1)
        self.collection.instance_offset = (1, 0, 0)
        bpy.context.view_layer.update()
        result = self.snapshot(document('COLLECTION', self.collection.name))
        self.assertEqual(8, len(result['vertices']))
        self.assertEqual(2, len(result['faces']))
        self.assertAlmostEqual(-4, min(v[0] for v in result['vertices']))
        self.assertAlmostEqual(5, max(v[0] for v in result['vertices']))

    def test_geometry_nodes_evaluates_generated_geometry(self):
        group = bpy.data.node_groups.new('Asset source GN', 'GeometryNodeTree')
        group.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
        group.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
        cube = group.nodes.new('GeometryNodeMeshCube')
        cube.inputs['Size'].default_value = (2, 3, 4)
        output = group.nodes.new('NodeGroupOutput')
        group.links.new(cube.outputs['Mesh'], output.inputs['Geometry'])
        modifier = self.obj.modifiers.new('Source GN', 'NODES')
        modifier.node_group = group
        result = self.snapshot(document('GEOMETRY_NODES', 'unused', datablock_name=self.obj.name))
        self.assertEqual(8, len(result['vertices']))
        self.assertAlmostEqual(4, max(v[2] for v in result['vertices'])-min(v[2] for v in result['vertices']))
        self.assertEqual(4, len(self.obj.data.vertices))
        instances = group.nodes.new('GeometryNodeGeometryToInstance')
        group.links.new(cube.outputs['Mesh'], instances.inputs['Geometry'])
        group.links.new(instances.outputs['Instances'], output.inputs['Geometry'])
        result = self.snapshot(document('GEOMETRY_NODES', self.obj.name))
        self.assertEqual(8, len(result['vertices']))
        self.assertEqual(6, len(result['faces']))
        self.assertEqual(1, len(self.obj.modifiers))
        self.assertEqual(group, self.obj.modifiers[0].node_group)
        collection_result = self.snapshot(document('COLLECTION', self.collection.name))
        self.assertEqual(8, len(collection_result['vertices']))
        self.assertAlmostEqual(4, min(v[0] for v in collection_result['vertices']))

    def test_collection_instances_are_realized_once(self):
        outer = bpy.data.collections.new('Asset source instance wrapper')
        instance = bpy.data.objects.new('Asset source collection instance', None)
        outer.objects.link(instance)
        instance.instance_type = 'COLLECTION'
        instance.instance_collection = self.collection
        instance.location = (10, 0, 0)
        result = self.snapshot(document('COLLECTION', outer.name))
        self.assertEqual(4, len(result['vertices']))
        self.assertEqual(1, len(result['faces']))
        self.assertAlmostEqual(15, min(v[0] for v in result['vertices']))

    def test_external_blend_object_collection_and_cleanup(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'source.blend'
            bpy.data.libraries.write(str(path), {self.collection}, fake_user=True)
            object_name, collection_name = self.obj.name, self.collection.name
            for name, face_count in ((object_name, 1), (collection_name, 1)):
                result = self.snapshot(document('EXTERNAL_BLEND', path.name, datablock_name=name), root=temporary)
                self.assertEqual(face_count, len(result['faces']))
            before = set(_ids())
            with self.assertRaisesRegex(ValueError, 'missing'):
                geometry_from_source(document('EXTERNAL_BLEND', path.name, datablock_name='not present'), root=temporary)
            self.assertEqual(before, set(_ids()))
            with self.assertRaisesRegex(ValueError, 'relative'):
                geometry_from_source(document('EXTERNAL_BLEND', str(path), datablock_name=object_name), root=temporary)
            with self.assertRaisesRegex(ValueError, 'root'):
                geometry_from_source(document('EXTERNAL_BLEND', path.name, datablock_name=object_name))
            confined = Path(temporary) / 'pack'
            confined.mkdir()
            with self.assertRaisesRegex(ValueError, 'escapes'):
                geometry_from_source(document('EXTERNAL_BLEND', '../source.blend', datablock_name=object_name), root=confined)

    def test_external_material_failure_cleans_loaded_shader_dependencies(self):
        material = bpy.data.materials.new('External asset source shader')
        material.use_nodes = True
        shader = next(n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        shader.inputs['Roughness'].default_value = .17
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'shader.blend'
            bpy.data.libraries.write(str(path), {material})
            source = document('EXTERNAL_BLEND', path.name, datablock_name=material.name)
            result = self.snapshot(source, root=temporary)
            self.assertAlmostEqual(.17, result['appearance']['material.roughness'], places=6)
            texture = material.node_tree.nodes.new('ShaderNodeTexNoise')
            material.node_tree.links.new(texture.outputs['Color'], shader.inputs['Base Color'])
            bpy.data.libraries.write(str(path), {material})
            before = set(_ids())
            with self.assertRaisesRegex(ValueError, 'untextured'):
                geometry_from_source(source, root=temporary)
            self.assertEqual(before, set(_ids()))
            self.assertEqual(1, len(shader.inputs['Base Color'].links))

    def test_material_constant_principled_snapshot_rejects_lossy_shaders(self):
        material = bpy.data.materials.new('Asset source PBR')
        material.use_nodes = True
        shader = next(n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        shader.inputs['Base Color'].default_value = (.2, .3, .4, 1)
        shader.inputs['Roughness'].default_value = .27
        shader.inputs['Metallic'].default_value = .8
        shader.inputs['Transmission Weight'].default_value = .4
        result = self.snapshot(document('MATERIAL', material.name))
        self.assertEqual('MATERIAL', result['kind'])
        self.assertAlmostEqual(.27, result['appearance']['material.roughness'], places=6)
        self.assertAlmostEqual(.8, result['appearance']['material.metallic'], places=6)
        shader.inputs['Coat Weight'].default_value = .2
        before = set(_ids())
        with self.assertRaisesRegex(ValueError, 'nondefault'):
            geometry_from_source(document('MATERIAL', material.name))
        self.assertEqual(before, set(_ids()))
        shader.inputs['Coat Weight'].default_value = 0
        texture = material.node_tree.nodes.new('ShaderNodeTexNoise')
        material.node_tree.links.new(texture.outputs['Color'], shader.inputs['Base Color'])
        with self.assertRaisesRegex(ValueError, 'untextured'):
            geometry_from_source(document('MATERIAL', material.name))
        self.assertEqual(1, len(shader.inputs['Base Color'].links))

    def test_missing_source_and_scripted_driver_fail_without_mutation(self):
        with self.assertRaisesRegex(ValueError, 'missing'):
            geometry_from_source(document('OBJECT', 'does not exist'))
        curve = self.obj.driver_add('location', 0)
        curve.driver.expression = '1 + 1'
        before = set(_ids())
        with self.assertRaisesRegex(ValueError, 'scripted drivers'):
            geometry_from_source(document('OBJECT', self.obj.name))
        self.assertEqual(before, set(_ids()))
        self.assertEqual('1 + 1', curve.driver.expression)


if __name__ == '__main__':
    unittest.main(argv=[__file__])
