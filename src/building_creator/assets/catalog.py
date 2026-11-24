"""Versioned asset metadata and deterministic, constraint-first resolution."""
from dataclasses import dataclass
from functools import cached_property
from copy import deepcopy
import hashlib
import json
import math

from building_creator.core.values import canonical_json, digest, Transform
from building_creator.validation.schema import validate


@dataclass(frozen=True)
class Asset:
    """Canonical payload is immutable; callers receive independent JSON values."""
    payload: str

    @classmethod
    def from_dict(cls, document):
        validate(document, 'asset')
        if document['asset_schema_version'] != '1.0.0':
            raise ValueError('Unsupported asset schema; retain original document read-only')
        if document.get('adapter_transform'):
            Transform.from_dict(document['adapter_transform'])
        for item in document['anchors'] + document['ports'] + document['clearance']:
            Transform.from_dict(item['transform'])
        for port in document['ports']:
            if sum(v * v for v in port['direction']) <= 0:
                raise ValueError('Port direction must be nonzero')
        for clearance in document['clearance']:
            if any(v <= 0 for v in clearance['dimensions']):
                raise ValueError('Clearance dimensions must be positive')
        for collection, key in (('anchors', 'anchor_id'), ('ports', 'port_id'), ('clearance', 'clearance_id')):
            ids = [v[key] for v in document[collection]]
            if len(ids) != len(set(ids)):
                raise ValueError('Duplicate ' + key)
        bounds = document['compatibility'].get('size_range', {})
        for key in ('min', 'max'):
            if bounds.get(key) and any(v < 0 for v in bounds[key]):
                raise ValueError('Asset size bounds must be nonnegative')
        if bounds.get('min') and bounds.get('max') and any(a > b for a, b in zip(bounds['min'], bounds['max'])):
            raise ValueError('Asset size bounds are reversed')
        return cls(canonical_json(document))

    def to_dict(self):
        return json.loads(self.payload)

    @cached_property
    def _document(self):return json.loads(self.payload)

    def project(self,*fields):
        return {key:deepcopy(self._document[key]) for key in fields}


class AssetRegistry:
    def __init__(self):
        self._assets = {}
        self._owners = {}

    def register(self, document, owner='builtin'):
        asset = Asset.from_dict(document.to_dict() if isinstance(document, Asset) else document)
        data = asset.project('asset_id','version')
        key = (data['asset_id'], data['version'])
        previous = self._assets.get(key)
        if previous is not None and (previous != asset or self._owners[key] != owner):
            raise ValueError('Asset version is immutable or owned by another provider')
        self._assets[key], self._owners[key] = asset, owner
        return asset

    def get(self, asset_id, version):
        try:
            return self._assets[(asset_id, version)]
        except KeyError as exc:
            raise ValueError('Required asset version is unavailable') from exc

    def all(self):
        return tuple(self._assets[key] for key in sorted(self._assets))

    def unregister_owner(self, owner):
        for key in [key for key, value in self._owners.items() if value == owner]:
            del self._assets[key]
            del self._owners[key]


@dataclass(frozen=True)
class Resolution:
    asset: Asset | None
    binding: dict | None
    reasons: tuple = ()

    @property
    def ok(self):
        return self.asset is not None


def incompatibilities(asset, request):
    data = asset.project('semantic','type','compatibility')
    reasons = []
    if request.get('semantic') and data['semantic'] != request['semantic']:
        reasons.append('semantic')
    if request.get('asset_type') and data['type'] != request['asset_type']:
        reasons.append('asset_type')
    compatibility = data['compatibility']
    for singular, plural in (('building_type', 'building_types'), ('architectural_style', 'architectural_styles'),
                             ('region', 'regions'), ('era', 'eras'), ('host', 'hosts'), ('render_style', 'render_styles')):
        allowed = compatibility[plural]
        if allowed and request.get(singular) not in allowed:
            reasons.append(singular)
    if not set(compatibility['required_capabilities']).issubset(request.get('capabilities', ())):
        reasons.append('required_capabilities')
    size = request.get('dimensions')
    if size is not None:
        if len(size) != 3 or any(not math.isfinite(v) or v <= 0 for v in size):
            raise ValueError('Requested dimensions must contain three positive numbers')
        bounds = compatibility.get('size_range', {})
        if bounds.get('min') and any(v < limit for v, limit in zip(size, bounds['min'])):
            reasons.append('minimum_size')
        if bounds.get('max') and any(v > limit for v, limit in zip(size, bounds['max'])):
            reasons.append('maximum_size')
    elif compatibility.get('size_range', {}).get('min') or compatibility.get('size_range', {}).get('max'):
        reasons.append('dimensions_required')
    # Spatial requirements are selection constraints, not a destructive data
    # migration. Older/incomplete records remain readable and explain why they
    # are excluded instead of becoming a silently selected replacement.
    from building_creator.assets.spatial import inspect,kind,KEY
    profile=request.get('spatial_contract') or kind(data['semantic'])
    if profile or KEY in asset._document.get('extensions',{}):reasons.extend(inspect(asset._document,profile)['reasons'])
    return tuple(reasons)


class AssetResolver:
    def __init__(self, registry):
        self.registry = registry

    def resolve(self, request, *, binding=None, seed=0):
        if binding is not None:
            validate(binding, {'$ref': 'building-creator://schema/common/1.0#/$defs/assetBinding'})
        if binding and binding['binding_mode'] == 'EXACT':
            try:
                asset = self.registry.get(binding['asset_id'], binding['asset_version'])
            except ValueError:
                return Resolution(None, None, ('exact_version_unavailable',))
            data = asset.project('asset_id','version','content_hash')
            if binding.get('content_hash') and binding['content_hash'].lower() != data['content_hash'].lower():
                return Resolution(None, None, ('exact_content_hash_mismatch',))
            reasons = incompatibilities(asset, request)
            if reasons:
                return Resolution(None, None, reasons)
            return Resolution(asset, self._binding(data, 'EXACT', 100))
        candidates = []
        rejected = set()
        preferences = request.get('preferred_assets', {})
        for asset in self.registry.all():
            reasons = incompatibilities(asset, request)
            if reasons:
                rejected.update(reasons)
                continue
            data = asset.project('asset_id','version','content_hash')
            score = preferences.get(data['asset_id'], 0)
            if not isinstance(score, (int, float)) or not math.isfinite(score):
                raise ValueError('Asset preference score must be finite')
            score = max(0, min(100, score))
            tie = digest([seed, data['asset_id'], data['version'], data['content_hash']])
            candidates.append((-score, tie, asset))
        if not candidates:
            return Resolution(None, None, tuple(sorted(rejected)) or ('no_assets_registered',))
        negative_score, _, asset = min(candidates, key=lambda item: item[:2])
        return Resolution(asset, self._binding(asset.project('asset_id','version','content_hash'), 'AUTO', -negative_score))

    @staticmethod
    def _binding(data, mode, score):
        return dict(asset_id=data['asset_id'], asset_version=data['version'],
                    content_hash=data['content_hash'], binding_mode=mode, resolver_score=score)


def content_hash(payload):
    """Hash source bytes or a stable copied-data manifest; never mutate the source."""
    return hashlib.sha256(payload).hexdigest() if isinstance(payload, bytes) else digest(payload)


def thumbnail_cache_key(asset, render_settings=None):
    data = asset.to_dict() if isinstance(asset, Asset) else Asset.from_dict(asset).to_dict()
    thumbnail = data['thumbnail']
    return digest(dict(asset_id=data['asset_id'], version=data['version'], content_hash=data['content_hash'],
                       adapter_transform=data.get('adapter_transform'), mode=thumbnail['mode'],
                       profile=thumbnail['profile'], thumbnail_version=thumbnail['version'],
                       settings=render_settings or {}))


class RegistrationDraft:
    """UI-independent staged registration; validation is mandatory before commit."""
    steps = ('SOURCE', 'TYPE', 'SEMANTIC', 'TRANSFORM', 'ANCHORS', 'PORTS', 'CLEARANCE', 'COMPATIBILITY', 'LOD', 'VALIDATE', 'REGISTER')

    def __init__(self, metadata):
        self._document = json.loads(canonical_json(metadata))
        self._validated = None

    def update(self, **fields):
        allowed = {'source', 'type', 'semantic', 'adapter_transform', 'anchors', 'ports', 'clearance',
                   'compatibility', 'lod', 'thumbnail', 'display_name', 'description', 'content_hash', 'version', 'extensions'}
        if set(fields) - allowed:
            raise ValueError('Unknown or immutable registration field')
        self._document.update(json.loads(canonical_json(fields)))
        self._validated = None

    def validate(self):
        self._validated = Asset.from_dict(self._document)
        return self._validated

    def register(self, registry, owner='user'):
        if self._validated is None:
            raise ValueError('Validate the current draft before registration')
        return registry.register(self._validated, owner)
