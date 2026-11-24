"""Stable identity, canonical JSON and Blender-independent coordinates."""
from dataclasses import dataclass
import hashlib
import json
import math
import re
import uuid


def normalize(value):
    # Mesh observations overwhelmingly contain scalar leaves. Avoid testing
    # every number/string against both container types on every hash pass.
    # Keep the fallback below for subclasses and the exact canonical format.
    kind=type(value)
    if kind is float:
        if not math.isfinite(value):
            raise ValueError('Non-finite number')
        return int(value) if value.is_integer() else value
    if kind is int or kind is str or kind is bool or value is None:
        return value
    if isinstance(value, dict):
        if not all(isinstance(k, str) for k in value):
            raise ValueError('JSON keys must be strings')
        return {k: normalize(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [normalize(v) for v in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError('Non-finite number')
        return int(value) if value.is_integer() else value
    if value is None or isinstance(value, (str, int, bool)):
        return value
    raise TypeError(f'Not a JSON value: {type(value).__name__}')


def canonical_json(value):
    return json.dumps(normalize(value), ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical_json(value).encode('utf-8')).hexdigest()


def stable_id(prefix, *keys):
    return prefix + '_' + str(uuid.uuid5(uuid.NAMESPACE_URL, canonical_json(keys)))


def new_id(prefix):
    return prefix + '_' + str(uuid.uuid4())


def validate_id(value, prefix):
    if not isinstance(value, str) or not re.fullmatch(
            prefix + r'_[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', value):
        raise ValueError(f'Invalid {prefix} identifier')
    return value


def seed_for(seed, *path):
    return int(digest([seed, *path])[:16], 16)


@dataclass(frozen=True)
class Transform:
    position: tuple = (0, 0, 0)
    rotation_quaternion: tuple = (1, 0, 0, 0)
    scale: tuple = (1, 1, 1)
    space: str = 'BUILDING'

    def __post_init__(self):
        for value, size in ((self.position, 3), (self.rotation_quaternion, 4), (self.scale, 3)):
            if len(value) != size or not all(math.isfinite(v) for v in value):
                raise ValueError('Invalid transform vector')
        if abs(sum(v*v for v in self.rotation_quaternion) - 1) > 1e-5:
            raise ValueError('Quaternion must be normalized')
        if any(v == 0 for v in self.scale):
            raise ValueError('Singular scale')

    def to_dict(self):
        return dict(space=self.space, position=list(self.position),
                    rotation_quaternion=list(self.rotation_quaternion), scale=list(self.scale))

    @classmethod
    def from_dict(cls, value):
        return cls(tuple(value['position']), tuple(value['rotation_quaternion']),
                   tuple(value['scale']), value['space'])


def facade_point(origin, u, v, n, orientation=0):
    """Facade U right viewed from outside, V up, N outward; radians about Z."""
    c, s = math.cos(orientation), math.sin(orientation)
    return (origin[0] + u*c + n*s, origin[1] + u*s - n*c, origin[2] + v)
