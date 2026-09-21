"""Optional bounded massing volumes with stable semantic authoring slots.

``massing.podium``, ``massing.mechanical`` and ``massing.penthouse`` accept false,
true (defaults), or a configuration object. ``massing.wings`` and
``massing.split_masses`` accept lists with stable, user-chosen ``id`` values and
explicit building-space polygons. These are structural/envelope proxies, not
generated interiors. Polygon coordinates are already oriented building XY;
``base_height_m`` is building Z. All configuration is validated before add runs.
"""
import math
import re

from building_creator.generators.site.footprint import validate_polygon


def _number(value, name, minimum, maximum):
    if type(value) not in (float, int) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(name + ' is outside its finite supported range')
    return value


def _integer(value, name, maximum=200):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(name + ' requires a bounded positive integer')
    return value


def _scaled(polygon, scale):
    center=[sum(p[i] for p in polygon)/len(polygon) for i in (0,1)]
    return [[center[i]+(p[i]-center[i])*scale for i in (0,1)] for p in polygon]


def add_massing_details(parameters, polygon, floor_count, floor_height, footprint_id, mass_id, add):
    """Validate and add opt-in volumes through the existing authoring closure.

    Common options: polygon, floor_count, floor_height_m, base_height_m,
    footprint_scale and enclosed. Named volumes also accept enabled; wings and
    split masses require id and polygon. Returns component IDs, semantic roles,
    local floor levels and structural proxy information for downstream use.
    """
    polygon=validate_polygon(polygon)
    _integer(floor_count,'floor_count')
    _number(floor_height,'floor_height',.1,100)
    specifications=[]
    allowed={'enabled','polygon','floor_count','floor_height_m','base_height_m','footprint_scale','enclosed'}
    rooftop=floor_count*floor_height

    def specification(config, name, default_floors, default_height, default_base, default_scale, identity=None):
        if not isinstance(config,dict) or set(config)-(allowed|({'id'} if identity is not None else set())):
            raise ValueError('Unknown or invalid '+name+' massing options')
        if type(config.get('enabled',True)) is not bool or type(config.get('enclosed',True)) is not bool:
            raise ValueError(name+' enabled/enclosed options must be booleans')
        levels=_integer(config.get('floor_count',default_floors),name+'.floor_count')
        height=_number(config.get('floor_height_m',default_height),name+'.floor_height_m',.1,100)
        base=_number(config.get('base_height_m',default_base),name+'.base_height_m',0,20000)
        scale=_number(config.get('footprint_scale',default_scale),name+'.footprint_scale',.05,4)
        if 'polygon' in config and 'footprint_scale' in config:
            raise ValueError(name+' must choose polygon or footprint_scale, not both')
        points=validate_polygon(config['polygon'] if 'polygon' in config else _scaled(polygon,scale))
        if any(abs(value)>100000 for point in points for value in point):
            raise ValueError(name+' polygon exceeds building coordinate budget')
        if not config.get('enabled',True):
            return None
        semantic='MASSING.'+name.upper()
        slot='massing.detail.'+name+('.'+identity if identity is not None else '')
        return {'slot':slot,'semantic':semantic,'position':(0,0,base),
                'params':{'polygon':points,'floor_count':levels,'floor_height_m':height,
                          'enclosed':config.get('enclosed',True),'structural_role':'LOAD_BEARING',
                          'massing_family':name.upper(),'detail_volume':True},
                'floor_levels':[base+i*height for i in range(levels+1)]}

    mechanical_height=0
    for name,levels,height,base,scale in (
            ('podium',1,floor_height,0,1.15),
            ('mechanical',1,max(2.,floor_height*.65),rooftop,.7),
            ('penthouse',1,floor_height,rooftop,.5)):
        raw=parameters.get('massing.'+name,False)
        if raw is False:
            continue
        config={} if raw is True else raw
        if name=='penthouse':
            base+=mechanical_height
        spec=specification(config,name,levels,height,base,scale)
        if spec:
            specifications.append(spec)
            if name=='mechanical':
                mechanical_height=max(0,spec['floor_levels'][-1]-rooftop)

    for key,name in (('massing.wings','wing'),('massing.split_masses','split')):
        configurations=parameters.get(key,[])
        if not isinstance(configurations,list) or len(configurations)>32:
            raise ValueError(key+' requires a list of at most 32 volumes')
        identities=set()
        for config in configurations:
            identity=config.get('id') if isinstance(config,dict) else None
            if not isinstance(identity,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',identity) or identity in identities:
                raise ValueError(key+' requires unique stable alphanumeric IDs')
            identities.add(identity)
            if 'polygon' not in config:
                raise ValueError(key+' requires an explicit polygon')
            spec=specification(config,name,floor_count,floor_height,0,1,identity)
            if spec:
                specifications.append(spec)
    if sum(spec['params']['floor_count'] for spec in specifications)>1000:
        raise ValueError('Additional massing floor budget exceeded')
    result=[]
    for spec in sorted(specifications,key=lambda value:value['slot']):
        host=mass_id if spec['semantic'] in ('MASSING.MECHANICAL','MASSING.PENTHOUSE') else footprint_id
        cid=add(spec['slot'],'MASSING',spec['semantic'],'MASSING',host,
                pos=spec['position'],params=spec['params'])
        result.append({'component_id':cid,'slot_key':spec['slot'],'semantic':spec['semantic'],
                       'host_id':host,'structural_role':'LOAD_BEARING',
                       'floor_levels':spec['floor_levels'],'interior_generation':False})
    return {'volumes':result,'count':len(result),
            'floor_count':sum(spec['params']['floor_count'] for spec in specifications)}
