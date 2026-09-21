"""Real Blender coverage for declarative packs and SDK export lifecycle."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint, load_plan, object_facts
from building_creator.blender.adapters.export import export_building
from building_creator.blender.property_groups.settings import synchronize
from building_creator.core.values import digest, stable_id
from building_creator.profiles.authoring import create_blueprint
from building_creator.sdk import runtime_packs, runtime_registry


PACK_ID = 'org.packintegration'
PLUGIN_ID = 'org.exportintegration'
EXPORT_NAME = PLUGIN_ID + '.manifest'
UNKNOWN = {'version': 17, 'future_payload': {'values': [False, None, {'label': '보존'}]}}


class PackIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def setUp(self):
        self.original = bpy.context.window.scene
        self.scene = bpy.data.scenes.new('Pack integration')
        bpy.context.window.scene = self.scene
        source = create_blueprint(parameters={'vegetation.count': 0, 'building.floor_count': 1,
                                             'facade.bays': 1, 'balcony.enabled': False})
        source = source.edited(lambda d: d['extensions'].update({'org.futureunknown': UNKNOWN}))
        with runtime.MutationGuard():
            self.blueprint, self.plan, _ = runtime.service(self.scene).generate(source)
        synchronize(self.scene.bc_settings, self.blueprint)
        self.folder = tempfile.TemporaryDirectory(prefix='bc-pack-integration-')
        self.directory = Path(self.folder.name)
        self.pack_loaded = False
        self.plugin_loaded = False

    def tearDown(self):
        if self.pack_loaded:
            runtime_packs.unregister(PACK_ID)
        if self.plugin_loaded:
            runtime_registry.unregister(PLUGIN_ID)
        bpy.context.window.scene = self.original
        for obj in list(self.scene.objects):
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data and data.users == 0:
                if isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                elif isinstance(data, bpy.types.Light):
                    bpy.data.lights.remove(data)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id') == self.blueprint.building_id:
                bpy.data.texts.remove(text)
        self.folder.cleanup()

    def facts(self):
        return {o['bc_component_id']: digest(object_facts(o)) for o in self.scene.objects
                if o.get('bc_building_id') == self.blueprint.building_id and o.get('bc_component_id')}

    def write_pack(self):
        profile = {'profile_id': stable_id('prof', PACK_ID, 'two-floors'), 'version': '1.0.0',
                   'kind': 'PROJECT', 'priority': 700, 'enabled': True, 'display_name': 'Pack test',
                   'capabilities': [], 'parameters': {'building.floor_count': 2, 'window.width': 1.25},
                   'extensions': {PACK_ID: UNKNOWN}}
        manifest = {'id': PACK_ID, 'name': 'Declarative test pack', 'version': '1.0.0',
                    'type': 'DATA_PACK', 'requires': {'building_creator': '^0.7.0'},
                    'provides': ['PROFILE'], 'paths': {'profiles': ['profile.json']},
                    'extensions': {PACK_ID: UNKNOWN}}
        for name, value in [('bc_pack.json', manifest), ('profile.json', profile)]:
            (self.directory / name).write_text(json.dumps(value), encoding='utf-8')
        return profile

    def test_pack_operator_load_apply_unload_preserves_authoring(self):
        profile = self.write_pack()
        settings = self.scene.bc_settings
        before = self.facts()
        settings.pack_directory = str(self.directory)
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.action(action='LOAD_PACK'))
        self.pack_loaded = True
        self.assertEqual(PACK_ID, settings.pack_id)
        self.assertEqual(profile['profile_id'], settings.pack_profile_id)
        self.assertEqual(before, self.facts())
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.action(action='APPLY_PROFILE'))
        saved = load_blueprint(self.blueprint.building_id)
        document = saved.to_dict()
        self.assertEqual(2, document['parameters']['building.floor_count'])
        self.assertEqual(1.25, document['parameters']['window.width'])
        self.assertIn(profile['profile_id'], [r['profile_id'] for r in document['profile_stack']])
        self.assertEqual(UNKNOWN, document['extensions']['org.futureunknown'])
        embedded = document['extensions']['org.buildingcreator.profiles']['documents']
        self.assertEqual(profile, next(p for p in embedded if p['profile_id'] == profile['profile_id']))
        self.assertNotEqual(self.plan.hash, load_plan(saved.building_id).hash)
        self.assertGreater(len(self.facts()), len(before))
        windows = [o for o in self.scene.objects if o.get('bc_semantic', '').startswith('OPENING.WINDOW')]
        self.assertTrue(windows)
        self.assertTrue(all(abs(o.dimensions.x - 1.25) < 0.001 or abs(o.dimensions.y - 1.25) < 0.001
                            for o in windows))
        self.assertEqual([], runtime.service(self.scene).health(saved, load_plan(saved.building_id)))
        after = self.facts()
        saved_plan = load_plan(saved.building_id)
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.action(action='UNLOAD_PACK'))
        self.pack_loaded = False
        self.assertEqual('', settings.pack_id)
        self.assertEqual((), runtime_packs.documents('profiles'))
        self.assertEqual(after, self.facts())
        self.assertEqual(saved.hash, load_blueprint(saved.building_id).hash)
        # The saved profile document keeps this authoring file editable after unload.
        with runtime.MutationGuard():
            regenerated, regenerated_plan, _ = runtime.service(self.scene).generate(saved, saved_plan)
        self.assertEqual(saved_plan.hash, regenerated_plan.hash)
        self.assertEqual([], runtime.service(self.scene).health(regenerated, regenerated_plan))
        self.assertEqual(after, self.facts())
        self.assertEqual(UNKNOWN, load_blueprint(saved.building_id).to_dict()['extensions']['org.futureunknown'])
        # Unchanged float32 UI controls must not rewrite exact authoritative decimals.
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.action(action='REGENERATE'))
        self.assertEqual(document['parameters'], load_blueprint(saved.building_id).to_dict()['parameters'])
        self.assertEqual(after, self.facts())

    def test_sdk_export_adapter_lifecycle_and_missing_provider_failure(self):
        seen = []

        class Provider:
            extension = '.json'

            def export(provider, scene, path):
                self.assertNotEqual(self.scene, scene)
                self.assertTrue(scene.get('bc_export_derivative'))
                values = sorted(o['bc_component_id'] for o in scene.objects)
                self.assertTrue(all(o.get('bc_export_derivative') for o in scene.objects))
                seen.append(values)
                Path(path).write_text(json.dumps({'components': values}), encoding='utf-8')
                return {'FINISHED'}

        class Plugin:
            def register(plugin, context):
                plugin.closed = False
                context.register('EXPORT_ADAPTER', EXPORT_NAME, Provider())

            def unregister(plugin, context):
                plugin.closed = True

        manifest = {'id': PLUGIN_ID, 'name': 'Integration exporter', 'version': '1.0.0',
                    'type': 'CODE_PLUGIN', 'sdk_version': '^1.0.0', 'entrypoint': 'integration:register',
                    'requires': {'building_creator': '^0.7.0'}, 'provides': ['EXPORT_ADAPTER'],
                    'requires_capabilities': [], 'permissions': [], 'extensions': {}}
        plugin = Plugin()
        runtime_registry.register(manifest, plugin)
        self.plugin_loaded = True
        before, blueprint_hash = self.facts(), load_blueprint(self.blueprint.building_id).hash
        resources = (len(bpy.data.scenes), len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.lights))
        destination = self.directory / 'building.json'
        result = export_building(self.scene, self.blueprint.building_id, destination, EXPORT_NAME, runtime.diagnostics())
        self.assertEqual(sorted(before), json.loads(destination.read_text())['components'])
        self.assertEqual([sorted(before)], seen)
        self.assertEqual(len(before), result['source_components'])
        self.assertEqual(EXPORT_NAME, result['format'])
        self.assertEqual(before, self.facts())
        self.assertEqual(blueprint_hash, load_blueprint(self.blueprint.building_id).hash)
        self.assertEqual(resources, (len(bpy.data.scenes), len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.lights)))
        runtime_registry.unregister(PLUGIN_ID)
        self.plugin_loaded = False
        self.assertTrue(plugin.closed)
        self.assertNotIn(('EXPORT_ADAPTER', EXPORT_NAME), runtime_registry.available())
        previous_output = destination.read_bytes()
        with self.assertRaisesRegex(ValueError, 'Unsupported export format'):
            export_building(self.scene, self.blueprint.building_id, destination, EXPORT_NAME, runtime.diagnostics())
        self.assertEqual(previous_output, destination.read_bytes())
        self.assertEqual(before, self.facts())
        self.assertEqual(resources, (len(bpy.data.scenes), len(bpy.data.objects), len(bpy.data.meshes), len(bpy.data.lights)))


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PackIntegrationTests))
    if not result.wasSuccessful():
        raise SystemExit(1)
