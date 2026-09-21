"""Bounded declarative rule interpreter; data never executes Python code."""
from copy import deepcopy
from dataclasses import dataclass
import math
import re


class RuleError(ValueError):
    """Malformed rule or unavailable/incompatible input reference."""


@dataclass(frozen=True)
class RuleResult:
    values: dict
    applied_rules: tuple
    provenance: dict


def _valid_reference(reference):
    if not isinstance(reference, str) or not re.fullmatch(r'[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+', reference):
        raise RuleError(f'Invalid reference: {reference!r}')


def reference_value(context, reference):
    """Resolve a dotted reference; an exact flat key wins over nested mappings."""
    _valid_reference(reference)
    if reference in context:
        return context[reference]
    value = context
    for part in reference.split('.'):
        if not isinstance(value, dict) or part not in value:
            raise RuleError(f'Missing reference: {reference}')
        value = value[part]
    return value


def _operand(value, context):
    if isinstance(value, dict):
        if set(value) != {'ref'}:
            raise RuleError('Operands may contain only a ref')
        return reference_value(context, value['ref'])
    if isinstance(value, (list, tuple, set)):
        raise RuleError('Collection operands must be referenced')
    return value


def evaluate_condition(expression, context, *, max_depth=32, max_nodes=4096):
    """Evaluate schema operators with bounded depth/work and no eval.

    Every expression branch is validated, including branches skipped by boolean
    short circuiting. A missing evaluated reference is a configuration error.
    """
    pending, count = [(expression, 0)], 0
    binary = {'eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'in'}
    while pending:
        expr, depth = pending.pop()
        count += 1
        if count > max_nodes or depth > max_depth:
            raise RuleError('Rule expression exceeds evaluation budget')
        if not isinstance(expr, dict) or len(expr) != 1:
            raise RuleError('Expressions must have exactly one operator')
        op, args = next(iter(expr.items()))
        if op in ('all', 'any'):
            if not isinstance(args, list) or not args:
                raise RuleError(f'{op} requires a nonempty expression list')
            if len(args) + count > max_nodes:
                raise RuleError('Rule expression exceeds evaluation budget')
            pending.extend((arg, depth + 1) for arg in args)
        elif op == 'not':
            pending.append((args, depth + 1))
        elif op in binary or op == 'between':
            if not isinstance(args, list) or len(args) != (3 if op == 'between' else 2):
                raise RuleError(f'Invalid {op} arity')
            for operand in args:
                if isinstance(operand, dict):
                    if set(operand) != {'ref'}:
                        raise RuleError('Operands may contain only a ref')
                    _valid_reference(operand['ref'])
                if isinstance(operand, (list, tuple, set)):
                    raise RuleError('Collection operands must be referenced')
        elif op != 'literal':
            raise RuleError(f'Unknown condition operator: {op}')

    def evaluate(expr):
        op, args = next(iter(expr.items()))
        if op == 'literal':
            return bool(args)
        if op == 'all':
            return all(evaluate(arg) for arg in args)
        if op == 'any':
            return any(evaluate(arg) for arg in args)
        if op == 'not':
            return not evaluate(args)
        operands = [_operand(arg, context) for arg in args]
        a, b = operands[:2]
        try:
            if op == 'eq':
                return a == b
            if op == 'ne':
                return a != b
            if op == 'gt':
                return a > b
            if op == 'gte':
                return a >= b
            if op == 'lt':
                return a < b
            if op == 'lte':
                return a <= b
            if op == 'in':
                return a in b
            return b <= a <= operands[2]
        except (TypeError, ValueError) as error:
            raise RuleError(f'Incompatible operands for {op}') from error
    return bool(evaluate(expression))


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise RuleError('Arithmetic rule actions require finite numbers')
    return value


def apply_rules(rules, context, *, max_rules=4096, max_actions=16384):
    """Apply increasing-priority rules to copied context; IDs break ties.

    Later rules see prior actions. Returned flat overrides take precedence over
    nested context values, and provenance records assigning rule IDs per target.
    """
    rules = list(rules)
    if len(rules) > max_rules or sum(len(r.get('actions', ())) for r in rules) > max_actions:
        raise RuleError('Rule set exceeds evaluation budget')
    ids = [r['rule_id'] for r in rules]
    if len(ids) != len(set(ids)):
        raise RuleError('Duplicate rule ID')
    values, applied, provenance = deepcopy(context), [], {}
    for rule in sorted(rules, key=lambda r: (r.get('priority', 0), r['rule_id'])):
        if not rule.get('enabled', True) or not evaluate_condition(rule['condition'], values):
            continue
        for action in rule['actions']:
            op, target = action['op'], action['target']
            _valid_reference(target)
            if op not in ('ENABLE', 'DISABLE') and 'value' not in action:
                raise RuleError(f'{op} requires a value')
            value = deepcopy(action.get('value'))
            if op in ('SET', 'SELECT_VARIANT'):
                result = value
            elif op in ('ENABLE', 'DISABLE'):
                result = op == 'ENABLE'
            elif op in ('ADD', 'MULTIPLY', 'MIN', 'MAX'):
                current, number = _number(reference_value(values, target)), _number(value)
                result = {'ADD': lambda: current + number, 'MULTIPLY': lambda: current * number,
                          'MIN': lambda: min(current, number), 'MAX': lambda: max(current, number)}[op]()
                _number(result)
            elif op in ('ADD_TAG', 'REMOVE_TAG'):
                current = reference_value(values, target)
                if not isinstance(current, list) or not all(isinstance(v, str) for v in current) or not isinstance(value, str):
                    raise RuleError('Tag actions require a string value and a list of strings')
                result = sorted(set(current) | {value} if op == 'ADD_TAG' else set(current) - {value})
            else:
                raise RuleError(f'Unknown action operator: {op}')
            values[target] = result
            provenance.setdefault(target, []).append(rule['rule_id'])
        applied.append(rule['rule_id'])
    return RuleResult(values, tuple(applied), {k: tuple(v) for k, v in provenance.items()})
