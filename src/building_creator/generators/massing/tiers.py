"""Orthogonal blockouts with semantic edges and exact exposed terrace regions."""
import math
from building_creator.generators.site.footprint import archetype, setback, validate_polygon


def number(p, key, default, low, high, integer=False):
    v = p.get(key, default)
    if type(v) not in (int, float) or not math.isfinite(v) or not low <= v <= high or (integer and int(v) != v):
        raise ValueError(f'{key}: supported range is {low}–{high}' + (' (integer)' if integer else ''))
    return int(v) if integer else v


def footprint(kind, width, depth, wing, bar):
    x, y = width / 2, depth / 2
    if kind == 'RECTANGLE':
        return archetype(kind, width, depth), ['front', 'right', 'back', 'left']
    if width-wing*(2 if kind=='U' else 1)<1.2 or bar>depth-1.2:
        raise ValueError('Wings must leave at least 1.2 m of open inner space.')
    if kind == 'L':
        return [[-x,-y],[x,-y],[x,-y+bar],[-x+wing,-y+bar],[-x+wing,y],[-x,y]], [
            'front','right','inner_back','inner_left','back_left','left']
    if kind == 'U':
        return [[-x,-y],[x,-y],[x,y],[x-wing,y],[x-wing,-y+bar],[-x+wing,-y+bar],[-x+wing,y],[-x,y]], [
            'front','right','back_right','inner_right','inner_back','inner_left','back_left','left']
    if kind == 'T':
        return archetype('T', width, depth), ['front','right','shoulder_right','stem_right',
                                             'back','stem_left','shoulder_left','left']
    raise ValueError('Kit footprints support Rectangle, L, U and legacy T; custom curves/courtyards are not supported.')


def contains(point, polygon):
    x, y = point
    inside = False
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        if (a[1] > y) != (b[1] > y) and x < (b[0]-a[0]) * (y-a[1]) / (b[1]-a[1]) + a[0]:
            inside = not inside
    return inside


def difference_tiles(lower, upper=()):
    """Nonoverlapping rectangles: lower minus upper. No AABB caps across notches."""
    xs = sorted({round(v[0],9) for v in [*lower, *upper]})
    ys = sorted({round(v[1],9) for v in [*lower, *upper]})
    result = []
    for a,b in zip(xs,xs[1:]):
        for c,d in zip(ys,ys[1:]):
            if b-a<1e-7 or d-c<1e-7:
                continue
            mid = ((a+b)/2, (c+d)/2)
            if contains(mid,lower) and (not upper or not contains(mid,upper)):
                result.append([[a,c],[b,c],[b,d],[a,d]])
    return result


def edges(polygon, names):
    for i, (a,b) in enumerate(zip(polygon, polygon[1:]+polygon[:1])):
        previous = polygon[i-1]; following = polygon[(i+2)%len(polygon)]
        cross = lambda u,v,w: (v[0]-u[0])*(w[1]-v[1])-(v[1]-u[1])*(w[0]-v[0])
        yield {'id':names[i], 'a':a, 'b':b, 'length':math.dist(a,b),
               'angle':math.atan2(b[1]-a[1], b[0]-a[0]),
               'concave_start':cross(previous,a,b)<0,
               'concave_end':cross(a,b,following)<0}


def projection_clear(polygon, centre, angle, width, depth):
    """Reserve half the opposing clearance so both faces can carry projections."""
    tangent=(math.cos(angle),math.sin(angle)); normal=(tangent[1],-tangent[0])
    cross=lambda a,b:a[0]*b[1]-a[1]*b[0]
    for u in (-width/2,0,width/2):
        point=[centre[i]+u*tangent[i] for i in (0,1)]
        for a,b in zip(polygon,polygon[1:]+polygon[:1]):
            direction=[b[i]-a[i] for i in (0,1)]
            denominator=cross(normal,direction)
            if abs(denominator)<1e-8: continue
            delta=[a[i]-point[i] for i in (0,1)]
            distance=cross(delta,direction)/denominator
            along=cross(delta,normal)/denominator
            if distance>1e-6 and -1e-8<=along<=1+1e-8 and distance<depth*2+.25:
                return False
    return True


def layout(p):
    width = number(p,'site.width',16,4,120)
    depth = number(p,'site.depth',13,4,120)
    floors = number(p,'building.floor_count',4,1,40,True)
    height = number(p,'building.floor_height',2.8,2.4,6)
    ground = number(p,'architecture.ground_height',3.4,2.6,7)
    wing = number(p,'architecture.wing_width',4.5,2,50)
    bar = number(p,'architecture.bar_depth',4.5,2,50)
    drop = number(p,'architecture.wing_drop',0,0,floors-1,True)
    step = number(p,'architecture.setback_floors',0,0,floors-1,True)
    inset = number(p,'architecture.setback',1,0,8)
    if step and inset < .8:
        raise ValueError('A setback terrace needs at least 0.8 m depth.')
    kind = p.get('building.archetype','RECTANGLE')
    if drop and kind not in ('L','U'):
        raise ValueError('Lower wing height is available on L and U footprints.')
    if 'site.polygon' in p:
        raise ValueError('Captured custom boundaries are not supported by these kits. Use a built-in footprint.')
    for key in ('massing.taper','massing.offset','massing.podium','massing.mechanical',
                'massing.penthouse','massing.wings','massing.split_masses'):
        if p.get(key):
            raise ValueError(key + ': use kit upper setback / lower wing; legacy proxy volumes are not finished kits.')
    if p.get('roof.slope',0):
        raise ValueError('Kit rooflines use flat/kanban caps. Arbitrary intersecting pitched roofs are not supported.')
    base,names = footprint(kind,width,depth,wing,bar)
    levels = []
    for floor in range(floors):
        poly,ids = base,names
        if drop and floor >= floors-drop:
            if kind == 'L':
                poly = [base[0],base[1],base[2],[-width/2,-depth/2+bar]]
                ids = ['front','right','inner_back','left']
            else:
                poly,ids = footprint('L',width,depth,wing,bar)
        margin = p.get('site.setback',0) + (inset if step and floor >= floors-step else 0)
        poly = setback(poly,margin)
        if any(e['length']<.6 for e in edges(poly,ids)):
            raise ValueError('A setback leaves a wall shorter than 0.6 m; widen wings or reduce the inset.')
        levels.append({'floor':floor+1,'z':0 if floor==0 else ground+(floor-1)*height,
                       'height':ground if floor==0 else height, 'polygon':poly, 'edge_ids':ids})
    return levels
