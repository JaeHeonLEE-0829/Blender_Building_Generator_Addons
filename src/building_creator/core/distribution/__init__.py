"""Deterministic scalar distributions, curve handles, masks, and blending."""
from copy import deepcopy
import math

from ..rules import evaluate_condition, reference_value
from ..values import seed_for


class DistributionError(ValueError):
    """Invalid curve parameters, missing samples, or unresolved mask."""


def _finite(value, label='value'):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise DistributionError(f'{label} must be finite numeric data')
    return float(value)


def _unit_random(seed, *path):
    return seed_for(seed, *path) / 2**64


def _smooth(t):
    return t*t*(3 - 2*t)


def _sample_points(points, x, default_interpolation='LINEAR'):
    if not points or len(points) > 65536:
        raise DistributionError('Curve requires 1 to 65536 points')
    points = sorted(points, key=lambda point: _finite(point['x'], 'point x'))
    for i, point in enumerate(points):
        _finite(point['y'], 'point y')
        if i and points[i - 1]['x'] == point['x']:
            raise DistributionError('Curve point x coordinates must be unique')
    if x <= points[0]['x']:
        return float(points[0]['y'])
    if x >= points[-1]['x']:
        return float(points[-1]['y'])
    for left, right in zip(points, points[1:]):
        if left['x'] <= x < right['x']:
            mode = left.get('interpolation', default_interpolation)
            if mode == 'CONSTANT':
                return float(left['y'])
            t = (x - left['x']) / (right['x'] - left['x'])
            if mode == 'LINEAR':
                return left['y'] + t*(right['y'] - left['y'])
            if mode != 'BEZIER':
                raise DistributionError(f'Unknown point interpolation: {mode}')
            dx, dy = right['x'] - left['x'], right['y'] - left['y']
            a = left.get('handle_right') or [left['x'] + dx/3, left['y'] + dy/3]
            b = right.get('handle_left') or [right['x'] - dx/3, right['y'] - dy/3]
            if len(a) != 2 or len(b) != 2:
                raise DistributionError('Bezier handles require two coordinates')
            for value in (*a, *b):
                _finite(value, 'handle coordinate')
            if not left['x'] <= a[0] <= b[0] <= right['x']:
                raise DistributionError('Bezier handles must progress monotonically along x')

            def cubic(t, p0, p1, p2, p3):
                u = 1 - t
                return u*u*u*p0 + 3*u*u*t*p1 + 3*u*t*t*p2 + t*t*t*p3

            low, high = 0.0, 1.0
            for _ in range(48):
                t = (low + high)/2
                if cubic(t, left['x'], a[0], b[0], right['x']) < x:
                    low = t
                else:
                    high = t
            return cubic((low + high)/2, left['y'], a[1], b[1], right['y'])
    raise DistributionError('Could not locate curve segment')


def evaluate_curve(curve, x, *, seed=0):
    """Evaluate the fourteen frozen curve kinds without touching global RNG.

    Input domain defaults to [0,1], clamped by default. Parameters can specify
    domain_min/domain_max, clamp, output_min/output_max. Kind-specific parameters
    are documented in docs/development/parameter_resolution.md.
    """
    x = _finite(x, 'curve input')
    p, kind = curve.get('parameters', {}), curve['type']
    start, end = _finite(p.get('domain_min', 0)), _finite(p.get('domain_max', 1))
    if end <= start:
        raise DistributionError('Curve domain must have positive length')
    t = (x - start)/(end - start)
    if p.get('clamp', True):
        t = min(1.0, max(0.0, t))
    if kind == 'CONSTANT':
        value = _finite(p.get('value', 1))
    elif kind == 'LINEAR':
        value = t
    elif kind == 'INVERSE_LINEAR':
        value = 1 - t
    elif kind in ('EASE_IN', 'EASE_OUT'):
        exponent = _finite(p.get('exponent', 2))
        if exponent <= 0:
            raise DistributionError('Ease exponent must be positive')
        base = t if kind == 'EASE_IN' else 1 - t
        if base < 0 and not exponent.is_integer():
            raise DistributionError('Fractional ease requires a nonnegative input')
        value = base**exponent
        if kind == 'EASE_OUT':
            value = 1 - value
    elif kind == 'S_CURVE':
        value = _smooth(t)
    elif kind == 'BELL':
        center, width = _finite(p.get('center', .5)), _finite(p.get('width', .2))
        if width <= 0:
            raise DistributionError('Bell width must be positive')
        value = math.exp(-.5*((t - center)/width)**2)
    elif kind == 'U_CURVE':
        value = (2*t - 1)**2
    elif kind == 'STEP':
        value = _finite(p.get('low', 0) if t < _finite(p.get('threshold', .5)) else p.get('high', 1))
    elif kind == 'PERIODIC':
        frequency, phase = _finite(p.get('frequency', 1)), _finite(p.get('phase', 0))
        value = .5 + .5*math.sin(2*math.pi*(t*frequency + phase))
    elif kind == 'NOISE':
        octaves = p.get('octaves', 1)
        frequency, persistence = _finite(p.get('frequency', 8)), _finite(p.get('persistence', .5))
        if type(octaves) is not int or not 1 <= octaves <= 16 or frequency <= 0 or not 0 <= persistence <= 1:
            raise DistributionError('Invalid noise frequency, octaves, or persistence')
        total, weight_sum, weight = 0.0, 0.0, 1.0
        for octave in range(octaves):
            position = t*frequency*2**octave
            cell = math.floor(position)
            fraction = _smooth(position - cell)
            left, right = _unit_random(seed, 'noise', octave, cell), _unit_random(seed, 'noise', octave, cell + 1)
            total += weight*(left + fraction*(right - left))
            weight_sum += weight
            weight *= persistence
        value = total/weight_sum
    elif kind == 'CLUSTER':
        count, radius = p.get('count', 3), _finite(p.get('radius', .15))
        if type(count) is not int or not 1 <= count <= 1024 or radius <= 0:
            raise DistributionError('Cluster count/radius outside supported bounds')
        centers = p.get('centers')
        if centers is None:
            centers = [_unit_random(seed, 'cluster', index) for index in range(count)]
        if not centers or len(centers) > 1024:
            raise DistributionError('Cluster requires 1 to 1024 centers')
        value = max(math.exp(-.5*((t - _finite(center))/radius)**2) for center in centers)
    elif kind == 'CUSTOM_BEZIER':
        value = _sample_points(curve.get('points', ()), t, 'BEZIER')
    elif kind == 'PAINTED_MASK':
        points = curve.get('points')
        if not points:
            samples = p.get('samples', ())
            if not samples or len(samples) > 65536:
                raise DistributionError('Painted masks require 1 to 65536 samples')
            points = [{'x': i/max(1, len(samples) - 1), 'y': sample} for i, sample in enumerate(samples)]
        value = _sample_points(points, t)
    else:
        raise DistributionError(f'Unknown curve type: {kind}')
    low, high = _finite(p.get('output_min', 0)), _finite(p.get('output_max', 1))
    return _finite(low + value*(high - low), 'curve result')


def evaluate_distribution(distribution, context, *, seed=0, mask_rules=None):
    """Return the blended output value; a disabled/false mask preserves base.

    Strength weights the delta from the original value to the selected blend
    operation's result, so zero strength is identity for every mode.
    """
    base = _finite(reference_value(context, distribution['output_ref']), 'distribution base')
    mask_id = distribution.get('mask_rule_id')
    if mask_id is not None:
        if mask_rules is None or mask_id not in mask_rules:
            raise DistributionError(f'Unresolved distribution mask: {mask_id}')
        mask = mask_rules[mask_id]
        if not mask.get('enabled', True) or not evaluate_condition(mask['condition'], context):
            return base
    x = reference_value(context, distribution['input_ref'])
    sample = evaluate_curve(distribution['curve'], x, seed=seed_for(seed, distribution['distribution_id']))
    mode = distribution['blend_mode']
    if mode == 'ADD':
        blended = base + sample
    elif mode == 'MULTIPLY':
        blended = base*sample
    elif mode == 'MIN':
        blended = min(base, sample)
    elif mode == 'MAX':
        blended = max(base, sample)
    elif mode == 'REPLACE':
        blended = sample
    else:
        raise DistributionError(f'Unknown blend mode: {mode}')
    strength = _finite(distribution.get('strength', 1), 'distribution strength')
    return _finite(base + strength*(blended - base), 'distribution result')


def apply_distributions(distributions, context, *, seed=0, mask_rules=None):
    """Apply the explicit distribution sequence to a copy of the input context."""
    distributions = list(distributions)
    if len(distributions) > 4096:
        raise DistributionError('Distribution set exceeds evaluation budget')
    ids = [item['distribution_id'] for item in distributions]
    if len(ids) != len(set(ids)):
        raise DistributionError('Duplicate distribution ID')
    result = deepcopy(context)
    for distribution in distributions:
        result[distribution['output_ref']] = evaluate_distribution(distribution, result, seed=seed, mask_rules=mask_rules)
    return result
