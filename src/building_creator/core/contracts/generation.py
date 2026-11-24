"""Immutable transport contracts for logical plans and incremental mutations."""
from dataclasses import dataclass
from functools import cached_property
from typing import Protocol
from building_creator.core.values import canonical_json, digest
import json
import hashlib


def _object_field_spans(raw,start=0,geometry=None):
    """Read each value once, including opaque root fields from future writers."""
    if raw[start]!='{':raise ValueError('Expected canonical object')
    decoder=json.JSONDecoder();offset=start+1;fields=[]
    while raw[offset]!='}':
        key,stop=decoder.raw_decode(raw,offset)
        if raw[stop]!=':':raise ValueError('Invalid canonical field')
        value_start=stop+1
        if geometry is not None and key=='geometry':
            inner,stop=_object_field_spans(raw,value_start)
            geometry.extend(inner)
        else:_,stop=decoder.raw_decode(raw,value_start)
        fields.append((key,raw,value_start,stop))
        offset=stop+1 if raw[stop]==',' else stop
    return tuple(fields),offset+1


@dataclass(frozen=True)
class PlannedComponent:
    component_id: str
    payload_json: str

    @classmethod
    def create(cls, component, geometry):
        payload=canonical_json({'component': component, 'geometry': geometry})
        result=cls(component['component_id'],payload)
        # The factory already produced canonical bytes. Archived/noncanonical
        # constructor input still goes through the compatibility hash below.
        object.__setattr__(result,'hash',hashlib.sha256(payload.encode('utf8')).hexdigest())
        object.__setattr__(result,'canonical_payload',payload)
        return result

    @classmethod
    def from_canonical(cls,component_id,raw,expected_hash):
        """Verify canonical transport once, without normalizing its scalar tree.

        Legacy constructor inputs retain their compatibility canonicalization.
        A cache may use this path only for canonical payload bytes and a hash;
        malformed, noncanonical or identity-mismatched entries remain misses.
        """
        def noninteger_float(token):
            value=float(token)
            if value.is_integer():raise ValueError('Noncanonical integral float')
            return value
        decoded=json.loads(raw,parse_float=noninteger_float)
        encoded=json.dumps(decoded,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
        actual=hashlib.sha256(raw.encode('utf8')).hexdigest()
        if encoded!=raw or actual!=expected_hash or decoded['component']['component_id']!=component_id:
            raise ValueError('Invalid canonical component transport')
        result=cls(component_id,raw)
        object.__setattr__(result,'canonical_payload',raw);object.__setattr__(result,'hash',actual)
        return result

    @property
    def payload(self):
        return json.loads(self.payload_json)

    @property
    def component(self):
        # Canonical plans put the component header first. Identity/state checks
        # must not deserialize a distant tile's thousands of scatter points.
        prefix='{"component":'
        raw=self.canonical_payload
        if raw.startswith(prefix):
            return json.JSONDecoder().raw_decode(raw,len(prefix))[0]
        return self.payload['component']

    @cached_property
    def appearance_info(self):
        g=self.payload['geometry']
        return g.get('kind'),tuple(g.get('materials',())),canonical_json(g.get('appearance',{}))

    def with_appearance(self,updates):
        """Splice a canonical appearance map, preserving immutable geometry bytes."""
        decoder=json.JSONDecoder();prefix='{"component":'
        raw=self.canonical_payload
        if raw.startswith(prefix):
            _,end=decoder.raw_decode(raw,len(prefix))
            marker=',"geometry":{"appearance":'
            if raw.startswith(marker,end):
                start=end+len(marker);appearance,stop=decoder.raw_decode(raw,start)
                appearance.update(updates);encoded=canonical_json(appearance)
                payload=raw[:start]+encoded+raw[stop:]
                result=type(self)(self.component_id,payload)
                object.__setattr__(result,'hash',hashlib.sha256(payload.encode('utf8')).hexdigest())
                object.__setattr__(result,'canonical_payload',payload)
                kind,roles,_=self.appearance_info
                object.__setattr__(result,'appearance_info',(kind,roles,encoded))
                object.__setattr__(result,'appearance_source_hash',self.hash)
                object.__setattr__(result,'appearance_changed_keys',frozenset(updates))
                return result
        payload=self.payload;payload['geometry'].setdefault('appearance',{}).update(updates)
        return type(self).create(payload['component'],payload['geometry'])

    @cached_property
    def root_fields(self):
        """Canonical field spans; retain bytes, never mutable decoded geometry.

        A rigid frame edit must not normalize every vertex and scatter row again.
        Spans reference the original immutable string, so successive wrappers do
        not retain a chain of decoded meshes or duplicate each field's bytes.
        """
        geometry=[]
        fields,_=_object_field_spans(self.canonical_payload,geometry=geometry)
        if not any(key=='geometry' for key,_,_,_ in fields):raise ValueError('Missing canonical geometry')
        object.__setattr__(self,'geometry_fields',tuple(geometry))
        return fields

    @cached_property
    def geometry_fields(self):
        _=self.root_fields
        return self.__dict__['geometry_fields']

    def with_geometry_fields(self,component,updates=None,removed=()):
        """Replace small metadata fields while preserving all other wire bytes."""
        fields={key:(key,raw,start,stop) for key,raw,start,stop in self.geometry_fields if key not in removed}
        for key,value in (updates or {}).items():
            raw=canonical_json(value);fields[key]=(key,raw,0,len(raw))
        ordered=tuple(fields[key] for key in sorted(fields))
        geometry=','.join(canonical_json(key)+':'+raw[start:stop] for key,raw,start,stop in ordered)
        values={key:raw[start:stop] for key,raw,start,stop in self.root_fields if key not in ('component','geometry')}
        values.update(component=canonical_json(component),geometry='{'+geometry+'}')
        keys=sorted(values)
        payload='{'+','.join(canonical_json(key)+':'+values[key] for key in keys)+'}'
        result=type(self)(component['component_id'],payload)
        object.__setattr__(result,'hash',hashlib.sha256(payload.encode('utf8')).hexdigest())
        object.__setattr__(result,'canonical_payload',payload)
        object.__setattr__(result,'geometry_fields',ordered)
        offset=1;root=[]
        for key in keys:
            start=offset+len(canonical_json(key))+1;stop=start+len(values[key])
            root.append((key,payload,start,stop));offset=stop+1
        object.__setattr__(result,'root_fields',tuple(root))
        return result

    def geometry_value(self,key):
        for name,raw,start,stop in self.geometry_fields:
            if name==key:return json.loads(raw[start:stop])
        return None

    @cached_property
    def hash(self):
        return hashlib.sha256(self.canonical_payload.encode('utf8')).hexdigest()

    @cached_property
    def canonical_payload(self):
        return canonical_json(self.payload)


@dataclass(frozen=True)
class GenerationPlan:
    building_id: str
    input_hash: str
    components: tuple[PlannedComponent, ...]

    def __post_init__(self):
        ids = [c.component_id for c in self.components]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate planned identity')

    @property
    def by_id(self):
        return {c.component_id: c for c in self.components}

    @cached_property
    def hash(self):
        return digest({c.component_id: c.hash for c in self.components})

    def manifest(self):
        return {'building_id': self.building_id, 'input_hash': self.input_hash,
                'plan_hash': self.hash, 'count': len(self.components),
                'components': {c.component_id: c.hash for c in self.components}}


@dataclass(frozen=True)
class GenerationContext:
    blueprint: object
    profile_parameters: tuple = ()
    asset_geometry: tuple = ()  # (component_id, canonical JSON geometry), copied immutable inputs


class Generator(Protocol):
    def generate(self, context: GenerationContext) -> GenerationPlan: ...


@dataclass(frozen=True)
class Change:
    kind: str
    component_id: str
    before: PlannedComponent | None
    after: PlannedComponent | None


@dataclass(frozen=True)
class ChangeSet:
    building_id: str
    before_hash: str
    after_hash: str
    changes: tuple[Change, ...]


class PlanDiffService:
    def diff(self, previous, desired):
        before = previous.by_id if previous else {}
        after = desired.by_id
        changes = []
        for key in sorted(set(before) | set(after)):
            old, new = before.get(key), after.get(key)
            if old and old.component['state']['generation'] == 'DETACHED':
                if new != old:
                    raise ValueError('Detached component cannot be changed')
                continue
            if old and new and old.hash == new.hash:
                continue
            changes.append(Change('CREATE' if old is None else 'DELETE' if new is None else 'UPDATE', key, old, new))
        return ChangeSet(desired.building_id, previous.hash if previous else '', desired.hash, tuple(changes))
