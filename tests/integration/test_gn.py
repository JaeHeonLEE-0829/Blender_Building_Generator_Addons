"""Run with Blender --background --factory-startup --python this_file."""
from dataclasses import replace
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
import bpy
from building_creator.blender.geometry_nodes.contracts import (
    SEMANTIC_CONTRACT, OWNER, ATTRIBUTE_COMPONENT, ATTRIBUTE_SEMANTIC,
    ContractRegistry, GNContractError, ensure_group, ensure_modifier,
    migrate_modifier, read_input, semantic_id_map, validate_group, _build_semantic_graph)


class GeometryNodesTests(unittest.TestCase):
    def setUp(self):
        self.objects = []

    def tearDown(self):
        for obj in self.objects:
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data.users == 0:
                bpy.data.meshes.remove(data)
        for group in list(bpy.data.node_groups):
            if group.get('bc_gn_owner') == OWNER and group.users == 0:
                bpy.data.node_groups.remove(group)

    def mesh(self):
        mesh = bpy.data.meshes.new('Test semantic mesh')
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
        mesh.update()
        obj = bpy.data.objects.new('Test semantic object', mesh)
        bpy.context.scene.collection.objects.link(obj)
        self.objects.append(obj)
        return obj

    def test_real_graph_transform_semantic_attributes_and_user_modifier(self):
        obj = self.mesh()
        unrelated = obj.modifiers.new('Artist mirror', 'MIRROR')
        unrelated.show_viewport = False
        group = ensure_group()
        modifier = ensure_modifier(obj, 'component:stage', group=group,
                                   values={'component_index': 17, 'semantic_index': 4,
                                           'translation': (2.0, 0.0, 0.0)})
        self.assertIsNotNone(obj.modifiers.get(unrelated.name))
        self.assertEqual(2, len(obj.modifiers))
        self.assertEqual(modifier, ensure_modifier(obj, 'component:stage', values={'component_index': 17}))
        bpy.context.view_layer.update()
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            self.assertEqual(3, len(mesh.vertices))
            self.assertAlmostEqual(2.0, min(v.co.x for v in mesh.vertices), places=5)
            self.assertEqual(17, mesh.attributes[ATTRIBUTE_COMPONENT].data[0].value)
            self.assertEqual(4, mesh.attributes[ATTRIBUTE_SEMANTIC].data[0].value)
        finally:
            evaluated.to_mesh_clear()
        self.assertEqual({'0': 'cmp_a', '1': 'cmp_b'}, semantic_id_map(['cmp_b', 'cmp_a', 'cmp_b']))

    def test_keys_survive_display_name_change_and_missing_socket_is_detected(self):
        group = ensure_group()
        mapping = validate_group(group)
        socket = next(s for s in group.interface.items_tree if s.identifier == mapping['translation'])
        socket.name = '이동 / Artist label'
        self.assertEqual(mapping, validate_group(group))
        group.interface.remove(socket)
        with self.assertRaisesRegex(GNContractError, 'Socket interface mismatch'):
            validate_group(group)
        with self.assertRaises(GNContractError):
            ensure_group()

    def test_compatible_migration_preserves_values_and_old_group(self):
        obj = self.mesh()
        modifier = ensure_modifier(obj, 'component:stage', values={'component_index': 42, 'translation': (1, 2, 3)})
        old = modifier.node_group
        new_contract = replace(SEMANTIC_CONTRACT, version='1.1.0')
        new = ensure_group(new_contract, builder=_build_semantic_graph)
        migrate_modifier(modifier, SEMANTIC_CONTRACT, new_contract, new_group=new)
        mapping = validate_group(new, new_contract)
        self.assertEqual(42, read_input(modifier, mapping['component_index']))
        self.assertEqual([1, 2, 3], read_input(modifier, mapping['translation']))
        self.assertIn(old.name, bpy.data.node_groups)
        self.assertEqual(new, modifier.node_group)

    def test_registration_ownership_detach_and_thread_guards(self):
        registry = ContractRegistry()
        registry.register(SEMANTIC_CONTRACT)
        self.assertEqual(SEMANTIC_CONTRACT, registry.resolve(SEMANTIC_CONTRACT.contract_id, '1.0.0'))
        with self.assertRaises(GNContractError):
            registry.register(replace(SEMANTIC_CONTRACT, generator_version='2.0.0'))
        obj = self.mesh()
        obj['bc_detached'] = True
        with self.assertRaises(GNContractError):
            ensure_modifier(obj, 'component:stage')
        errors = []
        def worker():
            try:
                ensure_group()
            except RuntimeError as error:
                errors.append(str(error))
        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()
        self.assertEqual(['Geometry Nodes access requires the Blender main thread'], errors)


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(GeometryNodesTests)
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    if not outcome.wasSuccessful():
        raise SystemExit(1)
