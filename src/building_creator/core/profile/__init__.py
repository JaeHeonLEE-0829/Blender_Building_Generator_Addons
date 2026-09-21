"""Pure composable profile and parameter resolution.

Inputs are schema-shaped JSON mappings. No resolver mutates its inputs. Profile
layers follow the architectural chain; numeric priority orders peers and stable
profile IDs break ties. Explicit Blueprint and committed overrides always win.
"""
from copy import deepcopy
from dataclasses import dataclass
import math

from ..values import canonical_json, validate_id


KINDS = ('UNIVERSAL', 'BUILDING_TYPE', 'REGION', 'ERA',
         'ARCHITECTURAL_STYLE', 'PROJECT', 'CUSTOM', 'USER')


@dataclass(frozen=True)
class ParameterSource:
    source: str
    value: object


@dataclass(frozen=True)
class ResolvedParameters:
    values: dict
    provenance: dict
    metadata: dict


@dataclass(frozen=True)
class ResolvedProfile:
    parameters: dict
    provenance: dict
    capabilities: tuple
    stage_configuration: tuple
    rule_refs: tuple
    distribution_refs: tuple
    asset_preferences: dict
    profile_ids: tuple
    metadata: dict


def validate_parameter(definition, value):
    """Validate a resolved value against parameter metadata; never coerce it."""
    key, kind = definition['key'], definition['type']
    numeric = lambda v: type(v) in (int, float) and math.isfinite(v)
    valid = {
        'BOOLEAN': lambda: type(value) is bool,
        'INTEGER': lambda: type(value) is int,
        'FLOAT': lambda: numeric(value),
        'STRING': lambda: isinstance(value, str),
        'ENUM': lambda: value in definition.get('enum_values', ()),
        'VECTOR3': lambda: isinstance(value, (list, tuple)) and len(value) == 3
        and all(numeric(v) for v in value),
        'COLOR': lambda: isinstance(value, (list, tuple)) and len(value) in (3, 4)
        and all(numeric(v) and 0 <= v <= 1 for v in value),
        'ASSET_REF': lambda: isinstance(value, str),
        'PROFILE_REF': lambda: isinstance(value, str),
        'JSON': lambda: True,
    }
    if kind not in valid or not valid[kind]():
        raise ValueError(f'{key}: invalid {kind} value')
    if kind in ('ASSET_REF', 'PROFILE_REF'):
        validate_id(value, 'ast' if kind == 'ASSET_REF' else 'prof')
    canonical_json(value)
    if numeric(value):
        lower, upper = definition.get('minimum'), definition.get('maximum')
        if lower is not None and value < lower:
            raise ValueError(f'{key}: value below minimum {lower}')
        if upper is not None and value > upper:
            raise ValueError(f'{key}: value above maximum {upper}')
    return deepcopy(value)


def resolve_parameters(definitions=(), layers=()):
    """Resolve ordered ``(source_id, flat_parameters)`` layers with provenance.

    Metadata defaults are the first layer. Every assignment, including shadowed
    values, is retained for inspection. Unknown keys are preserved for extensions.
    """
    metadata, values, provenance = {}, {}, {}
    for definition in definitions:
        key = definition['key']
        if key in metadata:
            raise ValueError(f'Duplicate parameter definition: {key}')
        metadata[key] = deepcopy(definition)
        value = validate_parameter(definition, definition['default'])
        values[key] = value
        provenance[key] = [ParameterSource('DEFAULT', deepcopy(value))]
    for source, parameters in layers:
        canonical_json(parameters)
        for key, value in parameters.items():
            if key in metadata:
                value = validate_parameter(metadata[key], value)
            values[key] = deepcopy(value)
            provenance.setdefault(key, []).append(ParameterSource(source, deepcopy(value)))
    return ResolvedParameters(values, {k: tuple(v) for k, v in provenance.items()}, metadata)


def resolve_profiles(profiles, *, stack=None, parameters=None,
                     component_overrides=None, property_overrides=None, definitions=()):
    """Compose selected profile versions and explicit authoring overrides.

    ``profiles`` is an iterable (or mapping) of full profile documents. ``stack``
    optionally selects exact versions using Blueprint profile_stack entries.
    Capabilities compose by union; stage enabled flags compose by stage type.
    Stage order is a display hint only and never establishes DAG dependencies.
    """
    profiles = list(profiles.values() if isinstance(profiles, dict) else profiles)
    registry = {}
    for profile in profiles:
        key = (profile['profile_id'], profile['version'])
        if key in registry:
            raise ValueError(f'Duplicate profile version: {key}')
        if profile['kind'] not in KINDS:
            raise ValueError(f'Unknown profile kind: {profile["kind"]}')
        canonical_json(profile)
        registry[key] = profile
    selected = []
    if stack is None:
        seen = set()
        for profile in profiles:
            if not profile.get('enabled', True):
                continue
            if profile['profile_id'] in seen:
                raise ValueError('Multiple profile versions require an explicit stack')
            seen.add(profile['profile_id'])
            selected.append((profile, profile['priority']))
    else:
        seen = set()
        for entry in stack:
            if not entry.get('enabled', True):
                continue
            key = (entry['profile_id'], entry['version'])
            if key not in registry:
                raise ValueError(f'Unavailable profile version: {key}')
            if key[0] in seen:
                raise ValueError(f'Duplicate profile in stack: {key[0]}')
            seen.add(key[0])
            profile = registry[key]
            if profile.get('enabled', True):
                selected.append((profile, entry.get('priority', profile['priority'])))
    selected.sort(key=lambda item: (KINDS.index(item[0]['kind']), item[1], item[0]['profile_id']))
    layers, capabilities, stages, rules, distributions, preferences, ids = [], set(), {}, [], [], {}, []
    for profile, _ in selected:
        profile_id = profile['profile_id']
        ids.append(profile_id)
        layers.append((profile_id, profile['parameters']))
        capabilities.update(profile['capabilities'])
        for stage in profile.get('stage_configuration', ()):
            stages.setdefault(stage['stage_type'], {}).update(deepcopy(stage))
        for field, destination in (('rule_refs', rules), ('distribution_refs', distributions)):
            for ref in profile.get(field, ()):
                if ref not in destination:
                    destination.append(ref)
        preferences.update(deepcopy(profile.get('asset_preferences', {})))
    for label, values in (('BLUEPRINT', parameters), ('COMPONENT_OVERRIDE', component_overrides),
                          ('PROPERTY_OVERRIDE', property_overrides)):
        if values is not None:
            layers.append((label, values))
    resolved = resolve_parameters(definitions, layers)
    return ResolvedProfile(resolved.values, resolved.provenance, tuple(sorted(capabilities)),
                           tuple(sorted(stages.values(), key=lambda s: (s.get('order', 0), s['stage_type']))),
                           tuple(rules), tuple(distributions), preferences, tuple(ids), resolved.metadata)
