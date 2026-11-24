"""Lossless, owner-independent transport for built-in architectural kit layout calls."""
import json
import math


VERSION = 1
MAX_BYTES = 2 * 1024 * 1024
TUPLE_KEY = '$building_creator.tuple'


def _pack(value):
    if isinstance(value, tuple):
        return {TUPLE_KEY: [_pack(item) for item in value]}
    if isinstance(value, list):
        return [_pack(item) for item in value]
    if isinstance(value, dict):
        if TUPLE_KEY in value or any(not isinstance(key, str) for key in value):
            raise ValueError('Unrepresentable kit recipe key')
        return {key: _pack(item) for key, item in value.items()}
    return value


def _unpack(value):
    if TUPLE_KEY in value:
        if len(value) != 1 or not isinstance(value[TUPLE_KEY], list):
            raise ValueError('Invalid kit tuple')
        return tuple(value[TUPLE_KEY])
    return value


def encode(token, recipe):
    record = [VERSION, token, _pack(recipe)]
    data = json.dumps(record, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf8')
    if len(data) > MAX_BYTES:
        raise ValueError('Oversize kit recipe')
    return data


def _finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def decode(token, data, limit):
    if len(data) > MAX_BYTES:
        raise ValueError('Oversize kit recipe')
    version, identity, recipe = json.loads(data, object_hook=_unpack)
    if type(version) is not int or version != VERSION or token != identity:
        raise ValueError('Kit recipe identity mismatch')
    calls, output = recipe
    if not isinstance(calls, list) or not 0 < len(calls) <= limit:
        raise ValueError('Invalid kit record count')
    slots = set()
    for slot, kind, semantic, stage, host, pos, angle, params in calls:
        if not all(isinstance(x, str) and x for x in (slot, kind, semantic, stage)):
            raise ValueError('Invalid kit identity')
        if slot in slots or (host is not None and host not in slots):
            raise ValueError('Broken kit parent link')
        if (not isinstance(pos, (tuple, list)) or len(pos) != 3 or not all(map(_finite, pos))
                or not _finite(angle) or (params is not None and not isinstance(params, dict))):
            raise ValueError('Invalid kit transform or parameters')
        slots.add(slot)
    if (not isinstance(output, dict) or set(output) != {'faces', 'levels', 'omitted', 'module_contract'}
            or not all(isinstance(output[k], list) for k in ('faces', 'levels', 'omitted'))
            or not isinstance(output['module_contract'], dict)
            or any(not isinstance(face, dict) or face.get('component_id') not in slots for face in output['faces'])):
        raise ValueError('Invalid kit output references')
    return calls, output
