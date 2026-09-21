"""Contract tests for immutable assets and isolated extension lifecycles."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from building_creator.assets import AssetRegistry, AssetResolver, RegistrationDraft, content_hash, thumbnail_cache_key
from building_creator.core.values import stable_id, Transform
from building_creator.sdk import DataPackRegistry, PluginRegistry, compatible, load_data_pack


def asset_document(name='window'):
    return dict(asset_schema_version='1.0.0', asset_id=stable_id('ast', name), version='1.0.0',
                type='STATIC_ASSET', semantic='OPENING.WINDOW', display_name={'en': name, 'ko': '창문'},
                content_hash=content_hash({'mesh': name}), source={'kind': 'OBJECT', 'locator': 'source:' + name},
                adapter_transform=Transform().to_dict(), anchors=[], ports=[], clearance=[],
                compatibility=dict(building_types=[], architectural_styles=[], regions=[], eras=[], hosts=[],
                                   render_styles=[], required_capabilities=[]), lod={},
                thumbnail=dict(mode='AUTO_STUDIO', path='thumbnails/window.png', profile='WINDOW_FRONT', version=1),
                extensions={})


def plugin_manifest():
    return dict(id='org.example', name='Example', version='1.0.0', type='CODE_PLUGIN', sdk_version='^1.0.0',
                entrypoint='example:register', requires={'building_creator': '>=0.7.0 <0.8.0'},
                provides=['VALIDATOR'], requires_capabilities=[], permissions=[], extensions={})


class Validator:
    def validate(self, value):
        return bool(value)


class ExamplePlugin:
    def register(self, context):
        context.register('VALIDATOR', 'org.example.validator', Validator())

    def unregister(self, context):
        self.closed = True


class AssetTests(unittest.TestCase):
    def test_immutable_metadata_and_versions(self):
        registry = AssetRegistry()
        original = asset_document()
        asset = registry.register(original)
        original['display_name']['en'] = 'mutated'
        self.assertEqual('window', asset.to_dict()['display_name']['en'])
        with self.assertRaisesRegex(ValueError, 'immutable'):
            registry.register(original)
        original['version'] = '1.1.0'
        registry.register(original)
        self.assertEqual(2, len(registry.all()))

    def test_exact_never_substitutes_version_or_content(self):
        registry = AssetRegistry()
        document = asset_document()
        registry.register(document)
        resolver = AssetResolver(registry)
        binding = dict(asset_id=document['asset_id'], asset_version='2.0.0', binding_mode='EXACT')
        self.assertEqual(('exact_version_unavailable',), resolver.resolve({}, binding=binding).reasons)
        binding.update(asset_version='1.0.0', content_hash='0' * 64)
        self.assertEqual(('exact_content_hash_mismatch',), resolver.resolve({}, binding=binding).reasons)
        binding['content_hash'] = document['content_hash']
        self.assertTrue(resolver.resolve({}, binding=binding).ok)

    def test_hard_filter_precedes_preference_and_order_does_not_matter(self):
        a, b = asset_document('a'), asset_document('b')
        a['compatibility']['building_types'] = ['FACTORY']
        request = dict(building_type='HOUSE', semantic='OPENING.WINDOW', preferred_assets={a['asset_id']: 100})
        outputs = []
        for documents in ((a, b), (b, a)):
            registry = AssetRegistry()
            for document in documents:
                registry.register(document)
            outputs.append(AssetResolver(registry).resolve(request, seed=42).binding)
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(b['asset_id'], outputs[0]['asset_id'])

    def test_size_and_capability_constraints(self):
        document = asset_document()
        document['compatibility'].update(size_range={'min': [1, 1, 1], 'max': [2, 2, 2]}, required_capabilities=['WINDOW'])
        registry = AssetRegistry()
        registry.register(document)
        result = AssetResolver(registry).resolve({'dimensions': [3, 1, 1]})
        self.assertEqual({'maximum_size', 'required_capabilities'}, set(result.reasons))

    def test_draft_requires_revalidation_and_thumbnail_tracks_content(self):
        document = asset_document()
        draft = RegistrationDraft(document)
        registry = AssetRegistry()
        with self.assertRaises(ValueError):
            draft.register(registry)
        draft.validate()
        draft.update(display_name='Edited')
        with self.assertRaises(ValueError):
            draft.register(registry)
        draft.validate()
        draft.register(registry)
        before = thumbnail_cache_key(document)
        document['content_hash'] = content_hash(b'new geometry')
        self.assertNotEqual(before, thumbnail_cache_key(document))


class ExtensionTests(unittest.TestCase):
    def test_semver_ranges(self):
        self.assertTrue(compatible('1.2.4', '^1.0.0'))
        self.assertFalse(compatible('2.0.0', '^1.0.0'))
        self.assertFalse(compatible('0.8.0', '^0.7.0'))
        self.assertTrue(compatible('0.7.3', '>=0.7.0 <0.8.0'))
        self.assertTrue(compatible('1.2.3+local', '1.2.3'))
        self.assertTrue(compatible('1.2.3-rc.2', '>1.2.3-rc.1 <1.2.3'))
        with self.assertRaises(ValueError):
            compatible('1.0.0', 'anything')

    def test_plugin_lifecycle_and_missing_data_preserved(self):
        registry = PluginRegistry()
        plugin = ExamplePlugin()
        registry.register(plugin_manifest(), plugin)
        self.assertTrue(registry.get('VALIDATOR', 'org.example.validator').validate('x'))
        registry.unregister('org.example')
        self.assertTrue(plugin.closed)
        blueprint = {'extensions': {'org.example': {'private': [1, 2]}}}
        before = copy.deepcopy(blueprint)
        self.assertEqual(('org.example',), registry.missing_extensions(blueprint))
        self.assertEqual(before, blueprint)
        with self.assertRaisesRegex(ValueError, 'freeze'):
            registry.get('VALIDATOR', 'org.example.validator')

    def test_failed_registration_rolls_back_partial_entries(self):
        class Broken(ExamplePlugin):
            def register(self, context):
                super().register(context)
                context.register('VALIDATOR', 'org.other.stolen', Validator())
        registry = PluginRegistry()
        with self.assertRaisesRegex(ValueError, 'namespace'):
            registry.register(plugin_manifest(), Broken())
        self.assertEqual((), registry.available())
        registry.register(plugin_manifest(), ExamplePlugin())

    def test_permissions_and_capabilities_are_checked_before_code(self):
        manifest = plugin_manifest()
        manifest['permissions'] = ['network']
        with self.assertRaisesRegex(ValueError, 'permissions'):
            PluginRegistry().register(manifest, ExamplePlugin())
        manifest['permissions'] = []
        manifest['requires_capabilities'] = ['ROOF']
        with self.assertRaisesRegex(ValueError, 'capability'):
            PluginRegistry().register(manifest, ExamplePlugin())

    def make_pack(self, root, path='asset.json'):
        manifest = dict(id='org.pack', name='Pack', version='1.0.0', type='DATA_PACK',
                        requires={'building_creator': '^0.7.0'}, provides=['ASSET'], paths={'assets': [path]})
        (root / 'bc_pack.json').write_text(json.dumps(manifest), encoding='utf-8')
        (root / 'asset.json').write_text(json.dumps(asset_document()), encoding='utf-8')

    def test_pack_load_registration_unload_and_determinism(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.make_pack(root)
            pack = load_data_pack(root)
            self.assertEqual(pack.content_hash, load_data_pack(root).content_hash)
            registry = DataPackRegistry()
            registry.register(pack)
            self.assertEqual(1, len(registry.assets.all()))
            self.assertEqual(1, len(registry.documents('assets')))
            registry.unregister('org.pack')
            self.assertEqual((), registry.assets.all())

    def test_pack_rejects_traversal_and_code_without_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for path in ('../asset.json', 'C:/asset.json', '/asset.json', 'payload.py', '..\\asset.json'):
                self.make_pack(root, path)
                with self.subTest(path=path), self.assertRaises(ValueError):
                    load_data_pack(root)

    def test_asset_collision_rolls_back_pack_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.make_pack(root)
            registry = DataPackRegistry()
            registry.assets.register(asset_document(), owner='user')
            with self.assertRaises(ValueError):
                registry.register(load_data_pack(root))
            self.assertEqual(1, len(registry.assets.all()))


if __name__ == '__main__':
    unittest.main()
