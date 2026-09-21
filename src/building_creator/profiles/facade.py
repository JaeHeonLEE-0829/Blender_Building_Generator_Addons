"""Pure facade parameter resolution; all authored values stay in parameter maps.

Public parameter keys:
* facade.linked (bool, default True): use common controls for every facade.
* facade.regions[name]: when unlinked, overrides bays, window_width,
  window_height, door_width, door_height, frame, mullions, or default_cell.
* Common values: facade.bays, window.width, window.height, door.width,
  door.height, window.frame, window.mullions, facade.default_cell.
* facade.cells['<name>.<floor1>.<bay1>']: explicit CELL_CLASSES entry.
* facade.reserved_regions: at most 256 inclusive rectangular cell masks, each
  {facade: name or '*', floor_start: 1, floor_end: 200,
   bay_start: 1, bay_end: 100, class: 'RESERVED'} (range/class values optional).

Indices are one-based. Reservation masks override explicit population cells;
overlapping masks resolve EXCLUSION > RESERVED > BLIND > SERVICE independent of
list order. These classes never allow automatic windows. A region default class
is a default only; an explicit cell can override it unless a mask excludes it.
The helpers return values, never modify Blueprint inputs or generate geometry.
"""
import math
import re


CELL_CLASSES=frozenset(('BLIND','SERVICE','RESERVED','EXCLUSION','WINDOW','VENT','LOUVER',
                        'DOOR_MAIN','DOOR_SERVICE','DOOR_EMERGENCY','GARAGE','CUSTOM'))
MASK_CLASSES=('SERVICE','BLIND','RESERVED','EXCLUSION')
_NAME=re.compile(r'^[a-z][a-z0-9_]*$')
_REGION_KEYS=frozenset(('bays','window_width','window_height','door_width','door_height',
                        'frame','mullions','default_cell'))


def _index(value,name,maximum):
    if type(value) is not int or not 1<=value<=maximum:
        raise ValueError(f'{name} must be an integer from 1 to {maximum}')
    return value


def _dimension(value,name,minimum=.001,maximum=50):
    if type(value) not in (int,float) or not math.isfinite(value) or not minimum<=value<=maximum:
        raise ValueError(f'{name} must be finite and within {minimum}..{maximum} meters')
    return value


def _class(value):
    if not isinstance(value,str) or value not in CELL_CLASSES:
        raise ValueError('Unknown facade cell class: '+str(value))
    return value


def facade_settings(parameters,name,default_bays):
    """Resolve common controls or an unlinked facade's validated override values.

    Return a fresh dict with bays/window_width/window_height/door_width/
    door_height/frame/mullions/default_cell. Inactive overrides remain untouched.
    """
    if not isinstance(parameters,dict) or not isinstance(name,str) or not _NAME.fullmatch(name):
        raise ValueError('Facade settings require a parameter mapping and lowercase facade name')
    _index(default_bays,'default_bays',100)
    linked=parameters.get('facade.linked',True)
    if type(linked) is not bool:
        raise ValueError('facade.linked must be a boolean')
    result={'bays':parameters.get('facade.bays',default_bays),
            'window_width':parameters.get('window.width',1.8),'window_height':parameters.get('window.height',1.5),
            'door_width':parameters.get('door.width',1.8),'door_height':parameters.get('door.height',2.2),
            'frame':parameters.get('window.frame',.07),'mullions':parameters.get('window.mullions',1),
            'default_cell':parameters.get('facade.default_cell','WINDOW')}
    regions=parameters.get('facade.regions',{})
    if not isinstance(regions,dict):
        raise ValueError('facade.regions must be a mapping')
    if not linked:
        override=regions.get(name,{})
        if not isinstance(override,dict) or set(override)-_REGION_KEYS:
            raise ValueError('Facade region has unsupported configuration fields')
        result.update(override)
    _index(result['bays'],'facade bays',100)
    for field in ('window_width','window_height','door_width','door_height'):
        _dimension(result[field],field)
    _dimension(result['frame'],'frame',maximum=5)
    if any(result[field]<=2*result['frame'] for field in ('window_width','window_height','door_width','door_height')):
        raise ValueError('Opening dimensions must exceed twice the frame thickness')
    if type(result['mullions']) is not int or not 0<=result['mullions']<=32:
        raise ValueError('Mullions must be an integer from 0 to 32')
    _class(result['default_cell'])
    return result


def resolve_cell(parameters,name,floor1,bay1,default='WINDOW',*,settings=None):
    """Return the final semantic class for one logical facade cell.

    Pass facade_settings() output when looping over cells. ``default`` can mark a
    profile's main entrance; otherwise the facade's default_cell is used. Explicit
    cells and then reservation masks take precedence over either default.
    """
    floor1=_index(floor1,'floor',200); bay1=_index(bay1,'bay',100)
    _class(default)
    configuration=settings if settings is not None else facade_settings(parameters,name,parameters.get('facade.bays',bay1))
    if not isinstance(name,str) or not _NAME.fullmatch(name):
        raise ValueError('Invalid facade name')
    if bay1>configuration['bays']:
        raise ValueError('Cell bay exceeds resolved facade bay count')
    cells=parameters.get('facade.cells',{})
    if not isinstance(cells,dict) or len(cells)>100000:
        raise ValueError('facade.cells must be a mapping of at most 100000 entries')
    value=cells.get(f'{name}.{floor1}.{bay1}',configuration['default_cell'] if default=='WINDOW' else default)
    value=_class(value)
    regions=parameters.get('facade.reserved_regions',[])
    if not isinstance(regions,list) or len(regions)>256:
        raise ValueError('facade.reserved_regions must contain at most 256 masks')
    matching=[]
    allowed={'facade','floor_start','floor_end','bay_start','bay_end','class'}
    for mask in regions:
        if not isinstance(mask,dict) or set(mask)-allowed or 'facade' not in mask:
            raise ValueError('Invalid facade reservation mask')
        target=mask['facade']
        if not isinstance(target,str) or (target!='*' and not _NAME.fullmatch(target)):
            raise ValueError('Reservation facade must be a lowercase name or *')
        low_floor=_index(mask.get('floor_start',1),'mask floor_start',200)
        high_floor=_index(mask.get('floor_end',200),'mask floor_end',200)
        low_bay=_index(mask.get('bay_start',1),'mask bay_start',100)
        high_bay=_index(mask.get('bay_end',100),'mask bay_end',100)
        if low_floor>high_floor or low_bay>high_bay:
            raise ValueError('Reservation mask ranges must not be reversed')
        classification=mask.get('class','RESERVED')
        if classification not in MASK_CLASSES:
            raise ValueError('Reservation masks must exclude automatic opening population')
        if target in ('*',name) and low_floor<=floor1<=high_floor and low_bay<=bay1<=high_bay:
            matching.append(classification)
    return max(matching,key=MASK_CLASSES.index) if matching else value


def cell_allows_windows(classification):
    """Only WINDOW cells enter automatic window population; other classes are explicit."""
    return _class(classification)=='WINDOW'
