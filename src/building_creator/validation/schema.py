"""Offline validator for the closed JSON Schema vocabulary in the shipped catalog.

No network retrieval or code evaluation. Development tests cross-check jsonschema.
"""
from datetime import datetime
from functools import lru_cache
import json
import math
from pathlib import Path
import re


@lru_cache(maxsize=1)
def catalog():
    root = Path(__file__).resolve().parents[1] / 'resources' / 'schemas'
    return {d['$id']: d for p in root.glob('*.schema.json')
            for d in [json.loads(p.read_text(encoding='utf-8'))]}


def errors(value, schema, base=None, path='$'):
    if isinstance(schema, str):
        schema = catalog()['building-creator://schema/' + schema + '/1.0']
    base = schema.get('$id', base)
    if '$ref' in schema:
        uri, _, fragment = schema['$ref'].partition('#')
        document = catalog()[uri or base]
        target = document
        for part in fragment.strip('/').split('/') if fragment else []:
            target = target[part.replace('~1', '/').replace('~0', '~')]
        yield from errors(value, target, document['$id'], path)
        return
    for keyword in ('oneOf', 'anyOf'):
        if keyword in schema:
            matches = sum(not list(errors(value, s, base, path)) for s in schema[keyword])
            if matches != 1 if keyword == 'oneOf' else matches == 0:
                yield f'{path}: {keyword} mismatch'
            return
    checks = {'object': lambda v: isinstance(v, dict), 'array': lambda v: isinstance(v, list),
              'string': lambda v: isinstance(v, str), 'boolean': lambda v: isinstance(v, bool),
              'null': lambda v: v is None,
              'number': lambda v: type(v) in (int, float) and math.isfinite(v),
              'integer': lambda v: type(v) in (int, float) and math.isfinite(v) and int(v) == v}
    types = schema.get('type', [])
    if isinstance(types, str):
        types = [types]
    if types and not any(checks[t](value) for t in types):
        yield f'{path}: expected {types}'
        return
    if 'const' in schema and value != schema['const']:
        yield f'{path}: const mismatch'
    if 'enum' in schema and value not in schema['enum']:
        yield f'{path}: enum mismatch'
    if isinstance(value, dict):
        for key in schema.get('required', []):
            if key not in value:
                yield f'{path}: missing {key}'
        if len(value) < schema.get('minProperties', 0):
            yield f'{path}: too few properties'
        for key, item in value.items():
            if 'propertyNames' in schema:
                yield from errors(key, schema['propertyNames'], base, path + '.key')
            matched = []
            if key in schema.get('properties', {}):
                matched.append(schema['properties'][key])
            matched.extend(s for p, s in schema.get('patternProperties', {}).items() if re.search(p, key))
            if not matched:
                extra = schema.get('additionalProperties', True)
                if extra is False:
                    yield f'{path}: unknown property {key}'
                elif isinstance(extra, dict):
                    matched.append(extra)
            for definition in matched:
                yield from errors(item, definition, base, path + '.' + key)
    if isinstance(value, list):
        if len(value) < schema.get('minItems', 0) or len(value) > schema.get('maxItems', math.inf):
            yield f'{path}: array length'
        if schema.get('uniqueItems') and len({json.dumps(v, sort_keys=True) for v in value}) != len(value):
            yield f'{path}: duplicate array items'
        for i, item in enumerate(value):
            yield from errors(item, schema.get('items', {}), base, f'{path}[{i}]')
    if isinstance(value, str):
        if len(value) < schema.get('minLength', 0):
            yield f'{path}: string too short'
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            yield f'{path}: pattern mismatch'
        if schema.get('format') == 'date-time':
            try:
                if datetime.fromisoformat(value.replace('Z', '+00:00')).tzinfo is None:
                    yield f'{path}: timezone required'
            except ValueError:
                yield f'{path}: invalid timestamp'
    if type(value) in (int, float):
        if not math.isfinite(value) or value < schema.get('minimum', -math.inf) or value > schema.get('maximum', math.inf):
            yield f'{path}: numeric bounds'


def validate(value, schema):
    issues = list(errors(value, schema))
    if issues:
        raise ValueError('; '.join(issues[:20]))
    return value
