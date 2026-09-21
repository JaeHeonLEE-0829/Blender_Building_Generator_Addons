"""Public extension ownership and code-free, confined Data Pack loading."""
from dataclasses import dataclass
import json
from pathlib import Path, PureWindowsPath
import re

from building_creator.assets import Asset, AssetRegistry
from building_creator.core.values import canonical_json, digest
from building_creator.validation.schema import validate


def version_key(version):
    match = re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?', version)
    if not match:
        raise ValueError('Invalid semantic version')
    major, minor, patch, pre = match.groups()
    prerelease = tuple((0, int(p)) if p.isdigit() else (1, p) for p in pre.split('.')) if pre else ()
    return (int(major), int(minor), int(patch), 0 if pre else 1, prerelease)


def compatible(version, requirement):
    """SemVer comparators, conjunction, ||, caret, tilde and *; fail closed."""
    current = version_key(version)
    for branch in requirement.split('||'):
        tokens = branch.replace(',', ' ').split()
        if not tokens:
            raise ValueError('Empty version requirement')
        matches = True
        for token in tokens:
            if token == '*':
                continue
            match = re.fullmatch(r'(>=|<=|>|<|==|=|\^|~)?(.+)', token)
            op, target = match.groups()
            wanted = version_key(target)
            if op in ('^', '~'):
                major, minor, patch = wanted[:3]
                if op == '~':
                    upper = version_key(f'{major}.{minor + 1}.0')
                elif major:
                    upper = version_key(f'{major + 1}.0.0')
                elif minor:
                    upper = version_key(f'0.{minor + 1}.0')
                else:
                    upper = version_key(f'0.0.{patch + 1}')
                result = wanted <= current < upper
            else:
                result = {'>=': current >= wanted, '<=': current <= wanted,
                          '>': current > wanted, '<': current < wanted,
                          None: current == wanted, '=': current == wanted,
                          '==': current == wanted}[op]
            matches = matches and result
        if matches:
            return True
    return False


class RegistrationContext:
    def __init__(self, registry, plugin_id, provides):
        self._registry, self.plugin_id, self._provides = registry, plugin_id, set(provides)

    def register(self, kind, name, implementation):
        if kind not in self._provides:
            raise ValueError('Extension kind is not declared by plugin manifest')
        if not name.startswith(self.plugin_id + '.') or not re.fullmatch(r'[A-Za-z0-9_.-]+', name):
            raise ValueError('Extension name must belong to plugin namespace')
        required_method = {'GENERATOR': 'generate', 'PROFILE_PROVIDER': 'profiles', 'RULE_PROVIDER': 'rules',
                           'ASSET_PROVIDER': 'assets', 'VALIDATOR': 'validate', 'EXPORT_ADAPTER': 'export'}[kind]
        if not callable(getattr(implementation, required_method, None)):
            raise ValueError('Extension must implement ' + required_method)
        key = (kind, name)
        if key in self._registry._entries:
            raise ValueError('Duplicate extension registration')
        self._registry._entries[key] = (self.plugin_id, implementation)


class PluginRegistry:
    """Only explicitly supplied code objects run; Data Packs never reach this path."""
    def __init__(self, *, addon_version='0.7.0', sdk_version='1.0.0', capabilities=()):
        self.addon_version, self.sdk_version = addon_version, sdk_version
        self.capabilities = frozenset(capabilities)
        self._entries, self._plugins = {}, {}

    def implementations(self,kind):
        """Public read-only provider enumeration for Application integration."""
        return tuple((name,value[1]) for (registered_kind,name),value in sorted(self._entries.items()) if registered_kind==kind)

    def register(self, manifest, plugin, *, granted_permissions=()):
        validate(manifest, 'bc-plugin')
        if not compatible(self.addon_version, manifest['requires']['building_creator']):
            raise ValueError('Incompatible Building Creator version')
        if not compatible(self.sdk_version, manifest['sdk_version']):
            raise ValueError('Incompatible SDK version')
        if not set(manifest['requires_capabilities']).issubset(self.capabilities):
            raise ValueError('Missing plugin capability')
        if not set(manifest['permissions']).issubset(granted_permissions):
            raise ValueError('Plugin permissions have not been granted')
        owner = manifest['id']
        if owner in self._plugins:
            raise ValueError('Plugin already registered')
        if not callable(getattr(plugin, 'register', None)) or not callable(getattr(plugin, 'unregister', None)):
            raise ValueError('Plugin requires register and unregister lifecycle methods')
        context = RegistrationContext(self, owner, manifest['provides'])
        try:
            plugin.register(context)
        except BaseException:
            self._remove_entries(owner)
            raise
        self._plugins[owner] = (canonical_json(manifest), plugin, context)

    def unregister(self, plugin_id):
        _, plugin, context = self._plugins[plugin_id]
        try:
            plugin.unregister(context)
        finally:
            self._remove_entries(plugin_id)
            del self._plugins[plugin_id]

    def _remove_entries(self, owner):
        for key in [key for key, value in self._entries.items() if value[0] == owner]:
            del self._entries[key]

    def get(self, kind, name):
        if (kind, name) not in self._entries:
            raise ValueError('Required extension unavailable; freeze affected generated content')
        return self._entries[(kind, name)][1]

    def available(self):
        return tuple(sorted(self._entries))

    def missing_extensions(self, blueprint):
        """Returns observational missing namespaces; never rewrites extension data."""
        return tuple(sorted(key for key in blueprint.get('extensions', {})
                            if not key.startswith('org.buildingcreator') and key not in self._plugins))


@dataclass(frozen=True)
class DataPack:
    manifest_json: str
    documents_json: str
    content_hash: str
    source_root: str | None = None  # Runtime locator, excluded from canonical pack/asset documents.

    @property
    def manifest(self):
        return json.loads(self.manifest_json)

    @property
    def documents(self):
        return json.loads(self.documents_json)


def confined_path(root, relative):
    root = Path(root).resolve()
    if not isinstance(relative, str) or not relative or '\\' in relative:
        raise ValueError('Pack paths must use nonempty relative POSIX paths')
    path = Path(relative)
    if path.is_absolute() or PureWindowsPath(relative).drive or '..' in path.parts:
        raise ValueError('Pack path escapes its root')
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError('Pack path escapes its root through a link')
    return resolved


def load_data_pack(directory, *, addon_version='0.7.0', manifest_name='bc_pack.json'):
    root = Path(directory).resolve()
    manifest = json.loads(confined_path(root, manifest_name).read_text(encoding='utf-8'))
    validate(manifest, 'bc-pack')
    if not compatible(addon_version, manifest['requires']['building_creator']):
        raise ValueError('Incompatible Data Pack version')
    schema_names = {'profiles': 'profile', 'rules': 'rule', 'assets': 'asset', 'distributions': 'distribution'}
    kinds = {'profiles': 'PROFILE', 'rules': 'RULE', 'assets': 'ASSET', 'distributions': 'DISTRIBUTION',
             'localization': 'LOCALIZATION', 'help': 'HELP'}
    documents, hashes = {}, {}
    for category, paths in sorted(manifest.get('paths', {}).items()):
        if kinds[category] not in manifest['provides'] and not (category == 'assets' and set(manifest['provides']) & {'MATERIAL', 'GEOMETRY_NODES'}):
            raise ValueError('Pack path category is not declared in provides')
        documents[category] = []
        for relative in sorted(paths):
            path = confined_path(root, relative)
            if path.suffix.lower() != '.json':
                raise ValueError('Data Pack documents must be declarative JSON')
            raw = path.read_bytes()
            if len(raw) > 16 * 1024 * 1024:
                raise ValueError('Data Pack document exceeds size limit')
            document = json.loads(raw.decode('utf-8'))
            if category in schema_names:
                validate(document, schema_names[category])
            elif not isinstance(document, dict) or not all(isinstance(k, str) for k in document):
                raise ValueError('Localization/help document must be a JSON object')
            if category == 'assets':
                Asset.from_dict(document)
                source = document['source']
                if source['kind'] == 'EXTERNAL_BLEND':
                    source_path = confined_path(root, source['locator'])
                    if not source_path.is_file() or source_path.suffix.lower() != '.blend':
                        raise ValueError('External asset source must be a confined .blend file')
                for locator in document['lod'].values():
                    if ':' not in locator:
                        confined_path(root, locator)
            documents[category].append(document)
            hashes[relative] = digest(document)
    return DataPack(canonical_json(manifest), canonical_json(documents), digest([manifest, hashes]),str(root))


class DataPackRegistry:
    def __init__(self, asset_registry=None):
        self.assets = asset_registry if asset_registry is not None else AssetRegistry()
        self._packs = {}

    def register(self, pack):
        owner = pack.manifest['id']
        if owner in self._packs:
            raise ValueError('Unregister the prior pack before replacing it')
        try:
            for document in pack.documents.get('assets', []):
                self.assets.register(document, owner)
        except BaseException:
            self.assets.unregister_owner(owner)
            raise
        self._packs[owner] = pack

    def unregister(self, pack_id):
        self.assets.unregister_owner(pack_id)
        del self._packs[pack_id]

    def source_root_for(self,asset_id,version):
        roots={pack.source_root for pack in self._packs.values() for asset in pack.documents.get('assets',())
               if asset['asset_id']==asset_id and asset['version']==version}
        if len(roots)>1:
            raise ValueError('Ambiguous asset source owner')
        return next(iter(roots),None)

    def documents(self, category):
        """Stable priority order; downstream profile/rule resolvers retain authority."""
        def priority(pack):
            return (pack.manifest.get('extensions', {}).get('org.buildingcreator', {}).get('priority', 0), pack.manifest['id'])
        result, identities = [], {}
        id_keys = {'profiles': 'profile_id', 'rules': 'rule_id', 'distributions': 'distribution_id'}
        for pack in sorted(self._packs.values(), key=priority):
            for document in pack.documents.get(category, []):
                key = document.get(id_keys.get(category, ''))
                if key is not None:
                    identities[key] = document
                else:
                    result.append(document)
        return tuple(result + [identities[key] for key in sorted(identities)])
