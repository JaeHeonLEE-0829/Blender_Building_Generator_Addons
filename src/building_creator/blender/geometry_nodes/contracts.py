"""Managed Geometry Nodes contracts and main-thread realization helpers.

Call modifier mutations inside the Application transaction/adapter boundary.
Registries retain contract values only, never Blender IDs across undo/load.
"""
from dataclasses import dataclass
import json
import re
import threading

from ...core.values import canonical_json, digest


OWNER = 'org.buildingcreator.geometry_nodes'
ATTRIBUTE_COMPONENT = 'bc_component_index'
ATTRIBUTE_SEMANTIC = 'bc_semantic_index'
CATEGORIES = frozenset({'REQUIRED', 'OPTIONAL', 'ADVANCED', 'INTERNAL', 'OUTPUT'})


class GNContractError(ValueError):
    """Managed interface, ownership, or version mismatch."""


@dataclass(frozen=True)
class SocketContract:
    key: str
    name: str
    socket_type: str
    category: str
    default: object = None

    @property
    def direction(self):
        return 'OUTPUT' if self.category == 'OUTPUT' else 'INPUT'


@dataclass(frozen=True)
class GeometryNodesContract:
    contract_id: str
    version: str
    generator_id: str
    generator_version: str
    sockets: tuple
    api_version: int = 1

    def __post_init__(self):
        if not re.fullmatch(r'[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+', self.contract_id):
            raise GNContractError('Contract ID must be namespaced')
        for version in (self.version, self.generator_version):
            if not re.fullmatch(r'\d+\.\d+\.\d+', version):
                raise GNContractError('Contract and generator versions require semver')
        if self.api_version != 1:
            raise GNContractError('Unsupported Geometry Nodes contract API version')
        keys = set()
        for socket in self.sockets:
            if not re.fullmatch(r'[a-z][a-z0-9_]*', socket.key) or socket.key in keys:
                raise GNContractError('Socket keys must be unique stable identifiers')
            if socket.category not in CATEGORIES or not socket.socket_type.startswith('NodeSocket'):
                raise GNContractError('Invalid socket category/type')
            keys.add(socket.key)
        if not any(s.category == 'OUTPUT' and s.socket_type == 'NodeSocketGeometry' for s in self.sockets):
            raise GNContractError('A geometry output is required')

    @property
    def fingerprint(self):
        return digest({'id': self.contract_id, 'version': self.version,
                       'generator': [self.generator_id, self.generator_version, self.api_version],
                       'sockets': [{'key': s.key, 'type': s.socket_type, 'category': s.category,
                                    'default': s.default} for s in self.sockets]})


SEMANTIC_CONTRACT = GeometryNodesContract(
    'org.buildingcreator.semantic_geometry', '1.0.0',
    'org.buildingcreator.semantic_geometry', '1.0.0', (
        SocketContract('geometry_in', 'Geometry', 'NodeSocketGeometry', 'REQUIRED'),
        SocketContract('scale', 'Scale', 'NodeSocketVector', 'OPTIONAL', (1.0, 1.0, 1.0)),
        SocketContract('translation', 'Translation', 'NodeSocketVector', 'ADVANCED', (0.0, 0.0, 0.0)),
        SocketContract('component_index', 'Component Index', 'NodeSocketInt', 'INTERNAL', 0),
        SocketContract('semantic_index', 'Semantic Index', 'NodeSocketInt', 'INTERNAL', 0),
        SocketContract('geometry_out', 'Geometry', 'NodeSocketGeometry', 'OUTPUT'),
    ))


class ContractRegistry:
    """Versioned value-only registry suitable for public SDK registration."""
    def __init__(self):
        self._contracts = {}

    def register(self, contract):
        key = contract.contract_id, contract.version
        if key in self._contracts and self._contracts[key] != contract:
            raise GNContractError('Conflicting contract version registration')
        self._contracts[key] = contract
        return contract

    def resolve(self, contract_id, version):
        try:
            return self._contracts[(contract_id, version)]
        except KeyError as error:
            raise GNContractError(f'Unknown Geometry Nodes contract: {contract_id}@{version}') from error

    def unregister(self, contract_id, version):
        return self._contracts.pop((contract_id, version), None)


def _main_thread():
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError('Geometry Nodes access requires the Blender main thread')


def _socket_map(group):
    try:
        mapping = json.loads(group.get('bc_socket_map', '{}'))
    except (ValueError, TypeError) as error:
        raise GNContractError('Invalid persisted socket mapping') from error
    if not isinstance(mapping, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in mapping.items()):
        raise GNContractError('Invalid persisted socket mapping')
    return mapping


def validate_group(group, contract=SEMANTIC_CONTRACT):
    """Validate persisted stable-key mapping, versions and actual interface."""
    _main_thread()
    if group.bl_idname != 'GeometryNodeTree' or group.get('bc_gn_owner') != OWNER:
        raise GNContractError('Node group is not owned by Building Creator')
    expected = {'bc_contract_id': contract.contract_id, 'bc_contract_version': contract.version,
                'bc_generator_id': contract.generator_id, 'bc_generator_version': contract.generator_version,
                'bc_generator_api': contract.api_version, 'bc_contract_hash': contract.fingerprint}
    for key, value in expected.items():
        if group.get(key) != value:
            raise GNContractError(f'Node group metadata mismatch: {key}')
    mapping = _socket_map(group)
    sockets = {s.identifier: s for s in group.interface.items_tree if s.item_type == 'SOCKET'}
    if set(mapping) != {s.key for s in contract.sockets} or len(set(mapping.values())) != len(mapping):
        raise GNContractError('Socket mapping has missing, extra or duplicate stable keys')
    for spec in contract.sockets:
        actual = sockets.get(mapping[spec.key])
        if actual is None or actual.socket_type != spec.socket_type or actual.in_out != spec.direction:
            raise GNContractError(f'Socket interface mismatch: {spec.key}')
    outputs = [node for node in group.nodes if node.bl_idname == 'NodeGroupOutput' and node.is_active_output]
    if len(outputs) != 1:
        raise GNContractError('Managed group requires one active output node')
    for spec in contract.sockets:
        if spec.category == 'OUTPUT':
            socket = next((s for s in outputs[0].inputs if s.identifier == mapping[spec.key]), None)
            if socket is None or not socket.is_linked:
                raise GNContractError(f'Unconnected managed output: {spec.key}')
    return mapping


def _node_socket(node, direction, identifier):
    return next(s for s in getattr(node, direction) if s.identifier == identifier)


def _build_semantic_graph(group, mapping):
    inputs = group.nodes.new('NodeGroupInput')
    outputs = group.nodes.new('NodeGroupOutput')
    transform = group.nodes.new('GeometryNodeTransform')
    group.links.new(_node_socket(inputs, 'outputs', mapping['geometry_in']), transform.inputs['Geometry'])
    group.links.new(_node_socket(inputs, 'outputs', mapping['translation']), transform.inputs['Translation'])
    group.links.new(_node_socket(inputs, 'outputs', mapping['scale']), transform.inputs['Scale'])
    geometry = transform.outputs['Geometry']
    for key, attribute in (('component_index', ATTRIBUTE_COMPONENT), ('semantic_index', ATTRIBUTE_SEMANTIC)):
        store = group.nodes.new('GeometryNodeStoreNamedAttribute')
        store.data_type = 'INT'
        store.domain = 'FACE'
        store.inputs['Name'].default_value = attribute
        group.links.new(geometry, store.inputs['Geometry'])
        group.links.new(_node_socket(inputs, 'outputs', mapping[key]), store.inputs['Value'])
        geometry = store.outputs['Geometry']
    group.links.new(geometry, _node_socket(outputs, 'inputs', mapping['geometry_out']))


def ensure_group(contract=SEMANTIC_CONTRACT, *, builder=None, cache=None):
    """Find by ownership/contract identity or build and validate a new group.

    Incompatible or damaged existing versions raise; user groups and older
    versions are preserved. Custom contracts supply a graph builder taking
    ``(group, stable_key_to_identifier)``.
    """
    _main_thread()
    cache_key = ('gn_group', contract.contract_id, contract.version, contract.fingerprint)
    if cache is not None and builder is None and cache_key in cache:
        return cache[cache_key]
    import bpy
    matches = [group for group in bpy.data.node_groups if group.get('bc_gn_owner') == OWNER
               and group.get('bc_contract_id') == contract.contract_id
               and group.get('bc_contract_version') == contract.version]
    if len(matches) > 1:
        raise GNContractError('Duplicate managed node-group contract identity')
    if matches:
        mapping = validate_group(matches[0], contract)
        if cache is not None and builder is None:
            cache[cache_key] = matches[0]
            cache[('gn_mapping', matches[0].as_pointer(), contract.fingerprint)] = mapping
        return matches[0]
    if builder is None:
        if contract != SEMANTIC_CONTRACT:
            raise GNContractError('A graph builder is required for custom contracts')
        builder = _build_semantic_graph
    from building_creator.blender.resource_ownership import created
    group = created('node_groups',bpy.data.node_groups.new('BC Semantic Geometry', 'GeometryNodeTree'))
    try:
        group.is_modifier = True
        mapping = {}
        for spec in contract.sockets:
            socket = group.interface.new_socket(name=spec.name, in_out=spec.direction, socket_type=spec.socket_type)
            if spec.default is not None:
                socket.default_value = spec.default
            socket.hide_in_modifier = spec.category == 'INTERNAL'
            socket.description = f'{spec.key} [{spec.category}]'
            mapping[spec.key] = socket.identifier
        group['bc_gn_owner'] = OWNER
        group['bc_contract_id'] = contract.contract_id
        group['bc_contract_version'] = contract.version
        group['bc_generator_id'] = contract.generator_id
        group['bc_generator_version'] = contract.generator_version
        group['bc_generator_api'] = contract.api_version
        group['bc_contract_hash'] = contract.fingerprint
        group['bc_socket_map'] = canonical_json(mapping)
        builder(group, mapping)
        mapping = validate_group(group, contract)
    except Exception:
        bpy.data.node_groups.remove(group)
        raise
    if cache is not None and builder is None:
        cache[cache_key] = group
        cache[('gn_mapping', group.as_pointer(), contract.fingerprint)] = mapping
    return group


def semantic_id_map(stable_ids):
    """Collision-free integer attribute map; full IDs remain in sidecar data."""
    ids = sorted(set(stable_ids))
    if len(ids) > 2**31 - 1 or not all(isinstance(value, str) and value for value in ids):
        raise GNContractError('Invalid semantic identifier collection')
    return {str(index): value for index, value in enumerate(ids)}


def _input_values(contract, mapping, values):
    specs = {spec.key: spec for spec in contract.sockets}
    converted = {}
    for key, value in values.items():
        spec = specs.get(key)
        if spec is None or spec.category == 'OUTPUT' or spec.socket_type == 'NodeSocketGeometry':
            raise GNContractError(f'Not a writable scalar input key: {key}')
        if spec.socket_type == 'NodeSocketInt' and (type(value) is not int or not -(2**31) <= value < 2**31):
            raise GNContractError(f'Expected signed 32-bit integer: {key}')
        if spec.socket_type == 'NodeSocketVector' and (not isinstance(value, (tuple, list)) or len(value) != 3
                                                       or not all(type(v) in (int, float) for v in value)):
            raise GNContractError(f'Expected numeric vector: {key}')
        canonical_json(value)
        converted[mapping[key]] = value
    return converted


def read_input(modifier, identifier):
    """Read a mapped socket value using Blender 5.2 or earlier API."""
    _main_thread()
    interface = getattr(modifier, 'properties', None)
    if interface is not None:
        value = getattr(interface.inputs, identifier).value
    else:
        value = modifier[identifier]
    return list(value) if not isinstance(value, (str, int, float, bool)) and hasattr(value, '__iter__') else value


def _write_input(modifier, identifier, value):
    interface = getattr(modifier, 'properties', None)
    if interface is not None:
        getattr(interface.inputs, identifier).value = value
    else:
        modifier[identifier] = value


def _field_settings(modifier, identifier):
    interface = getattr(modifier, 'properties', None)
    if interface is not None:
        socket = getattr(interface.inputs, identifier)
        return {key: getattr(socket, key) for key in ('type', 'attribute_name') if hasattr(socket, key)}
    return {key: modifier.get(identifier + suffix) for key, suffix in
            (('use_attribute', '_use_attribute'), ('attribute_name', '_attribute_name'))
            if modifier.get(identifier + suffix) is not None}


def _write_field_settings(modifier, identifier, settings):
    interface = getattr(modifier, 'properties', None)
    for key, value in settings.items():
        if interface is not None:
            socket = getattr(interface.inputs, identifier)
            if hasattr(socket, key):
                setattr(socket, key, value)
        else:
            modifier[identifier + '_' + key] = value


def _owners(obj):
    try:
        result = json.loads(obj.get('bc_gn_modifiers', '{}'))
    except (TypeError, ValueError) as error:
        raise GNContractError('Invalid modifier ownership sidecar') from error
    if not isinstance(result, dict) or not all(isinstance(v, dict) and type(v.get('uid')) is int for v in result.values()):
        raise GNContractError('Invalid modifier ownership sidecar')
    return result


def _owned_entry(modifier):
    owners = _owners(modifier.id_data)
    entries = [(key, entry) for key, entry in owners.items() if entry['uid'] == modifier.persistent_uid]
    if len(entries) != 1:
        raise GNContractError('Modifier does not have unique managed ownership')
    return entries[0]


def ensure_modifier(obj, owner_key, *, values=None, contract=SEMANTIC_CONTRACT, group=None, cache=None):
    """Create/update only the explicitly owned modifier; preserve all others.

    Caller provides stable component/stage ownership and a transaction. A
    contract version change requires explicit ``migrate_modifier`` instead.
    """
    _main_thread()
    if not isinstance(owner_key, str) or not owner_key or obj.get('bc_detached'):
        raise GNContractError('A stable owner key and attached object are required')
    group = group if group is not None else ensure_group(contract, cache=cache)
    map_key = ('gn_mapping', group.as_pointer(), contract.fingerprint)
    if cache is not None and map_key in cache:
        mapping = cache[map_key]
    else:
        mapping = validate_group(group, contract)
        if cache is not None:
            cache[map_key] = mapping
    converted = _input_values(contract, mapping, values or {})
    owners = _owners(obj)
    entry = owners.get(owner_key)
    matches = [m for m in obj.modifiers if m.type == 'NODES' and entry is not None
               and m.persistent_uid == entry['uid']]
    if len(matches) > 1:
        raise GNContractError('Duplicate managed modifier owner key')
    if matches:
        modifier = matches[0]
        if modifier.node_group != group:
            raise GNContractError('Explicit migration required before replacing a managed group')
    else:
        if entry is not None:
            raise GNContractError('Managed modifier binding is missing; reconcile before recreation')
        modifier = obj.modifiers.new('BC Semantic Geometry', 'NODES')
        modifier.node_group = group
    previous = {identifier: read_input(modifier, identifier) for identifier in converted}
    try:
        for identifier, value in converted.items():
            _write_input(modifier, identifier, value)
    except Exception:
        if not matches:
            obj.modifiers.remove(modifier)
        else:
            for identifier, value in previous.items():
                _write_input(modifier, identifier, value)
        raise
    owners[owner_key] = {'uid': modifier.persistent_uid, 'contract_id': contract.contract_id,
                         'contract_version': contract.version}
    obj['bc_gn_modifiers'] = canonical_json(owners)
    obj.update_tag()
    return modifier


def migrate_modifier(modifier, old_contract, new_contract, *, new_group, key_aliases=None):
    """Migrate compatible stable input keys atomically, preserving old groups.

    Removed inputs require explicit aliases. Type changes are rejected rather
    than silently coercing artist values. Future major versions require a
    separately registered migration, outside this compatible migration helper.
    """
    _main_thread()
    if modifier.type != 'NODES':
        raise GNContractError('Cannot migrate an unrelated modifier')
    owner_key, _ = _owned_entry(modifier)
    if modifier.id_data.get('bc_detached'):
        raise GNContractError('Detached content cannot be migrated')
    if old_contract.contract_id != new_contract.contract_id or old_contract.version.split('.')[0] != new_contract.version.split('.')[0]:
        raise GNContractError('Incompatible contract migration requires an explicit adapter')
    old_group = modifier.node_group
    old_mapping, new_mapping = validate_group(old_group, old_contract), validate_group(new_group, new_contract)
    aliases, new_specs, transfer, field_settings = key_aliases or {}, {s.key: s for s in new_contract.sockets}, {}, {}
    for spec in old_contract.sockets:
        if spec.category == 'OUTPUT' or spec.socket_type == 'NodeSocketGeometry':
            continue
        key = aliases.get(spec.key, spec.key)
        target = new_specs.get(key)
        if target is None or target.socket_type != spec.socket_type or target.category == 'OUTPUT':
            raise GNContractError(f'Incompatible input migration: {spec.key}')
        if new_mapping[key] in transfer:
            raise GNContractError('Migration aliases would merge distinct input values')
        value = read_input(modifier, old_mapping[spec.key])
        transfer[new_mapping[key]] = value
        field_settings[new_mapping[key]] = _field_settings(modifier, old_mapping[spec.key])
    saved_properties = {old_mapping[s.key]: read_input(modifier, old_mapping[s.key]) for s in old_contract.sockets
                        if s.category != 'OUTPUT' and s.socket_type != 'NodeSocketGeometry'}
    saved_fields = {identifier: _field_settings(modifier, identifier) for identifier in saved_properties}
    try:
        modifier.node_group = new_group
        for identifier, value in transfer.items():
            if value is not None:
                _write_input(modifier, identifier, value)
            _write_field_settings(modifier, identifier, field_settings[identifier])
    except Exception:
        modifier.node_group = old_group
        for key, value in saved_properties.items():
            _write_input(modifier, key, value)
            _write_field_settings(modifier, key, saved_fields[key])
        raise
    owners = _owners(modifier.id_data)
    owners[owner_key]['contract_version'] = new_contract.version
    modifier.id_data['bc_gn_modifiers'] = canonical_json(owners)
    modifier.id_data.update_tag()
    return modifier
