"""Immutable transport contracts for logical plans and incremental mutations."""
from dataclasses import dataclass
from functools import cached_property
from typing import Protocol
from building_creator.core.values import canonical_json, digest
import json


@dataclass(frozen=True)
class PlannedComponent:
    component_id: str
    payload_json: str

    @classmethod
    def create(cls, component, geometry):
        return cls(component['component_id'], canonical_json({'component': component, 'geometry': geometry}))

    @property
    def payload(self):
        return json.loads(self.payload_json)

    @cached_property
    def hash(self):
        return digest(self.payload)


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
            if old and old.payload['component']['state']['generation'] == 'DETACHED':
                if new != old:
                    raise ValueError('Detached component cannot be changed')
                continue
            if old and new and old.hash == new.hash:
                continue
            changes.append(Change('CREATE' if old is None else 'DELETE' if new is None else 'UPDATE', key, old, new))
        return ChangeSet(desired.building_id, previous.hash if previous else '', desired.hash, tuple(changes))
