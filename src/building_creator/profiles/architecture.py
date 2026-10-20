"""Opt-in, versioned architecture layers, independent of occupancy and finish.

Dimensions below are art-direction choices, not historical measurements.
Legacy documents never acquire a style simply by being loaded.
"""
from copy import deepcopy
from building_creator.core.values import stable_id

VERSION = 1
STYLES = {
    'SEOUL_LOWRISE': {
        'label': '서울 저층 상가주택 · 1985–2000 / Seoul low-rise',
        'scope': '서울 주거지 가로변의 벽돌 상가·다가구, 1985–2000',
        'floors': 4, 'height': 2.8, 'ground': 3.4, 'bay': 3.2,
        'window': 'SLIDING', 'window_width': 1.8, 'window_height': 1.45,
        'reveal': .16, 'wall': .26, 'band': .16, 'parapet': .7,
        'balcony': 'METAL', 'balcony_depth': .75,
        'roof': 'FLAT', 'cornice': .15,
        'color': [.47, .23, .15, 1], 'finish': 'BRICK',
    },
    'TOKYO_SHOWA': {
        'label': '도쿄 쇼와 간판상점 · 1927–1955 / Tokyo kanban',
        'scope': '도쿄 간다의 쇼와 초기 간판건축, 1927–1955',
        'floors': 2, 'height': 2.7, 'ground': 3.1, 'bay': 2.5,
        'window': 'LATTICE', 'window_width': 1.6, 'window_height': 1.65,
        'reveal': .10, 'wall': .22, 'band': .10, 'parapet': .35,
        'balcony': 'NONE', 'balcony_depth': 0,
        'roof': 'KANBAN', 'cornice': .35,
        'color': [.39, .48, .43, 1], 'finish': 'TILE',
    },
    'CIVIC_BRUTALIST': {
        'label': '근미래 콘크리트 복합건축 / Civic brutalist',
        'scope': '런던 1960–1982 브루탈리즘을 바탕으로 한 가상 근미래 복합건축',
        'floors': 5, 'height': 3.4, 'ground': 4.4, 'bay': 4.0,
        'window': 'DEEP', 'window_width': 2.65, 'window_height': 1.65,
        'reveal': .45, 'wall': .55, 'band': .38, 'parapet': 1.1,
        'balcony': 'SOLID', 'balcony_depth': 1.1,
        'roof': 'FLAT', 'cornice': .38,
        'color': [.54, .52, .47, 1], 'finish': 'CONCRETE',
    },
}


def style_parameters(key):
    if key not in STYLES:
        raise ValueError('Unknown architectural kit: ' + str(key))
    s = STYLES[key]
    return {
        'building.style': key, 'architecture.version': VERSION,
        'architecture.detail': 'DETAILED', 'architecture.ground_height': s['ground'],
        'architecture.bay_width': s['bay'], 'architecture.window_module': s['window'],
        'architecture.wing_width': 4.5, 'architecture.bar_depth': 4.5,
        'architecture.wing_drop': 0, 'architecture.setback_floors': 0,
        'architecture.setback': 1.0, 'architecture.rooftop': True,
        'building.floor_count': s['floors'], 'building.floor_height': s['height'],
        'site.width': 16., 'site.depth': 13.,
        'window.width': s['window_width'], 'window.height': s['window_height'],
        'window.frame': .065, 'window.mullions': 1,
        'door.width': 1.5, 'door.height': 2.35, 'entrance.facade': 'front',
        'roof.parapet': s['parapet'], 'roof.slope': 0, 'roof.design': 'MINIMAL',
        'balcony.enabled': s['balcony'] != 'NONE',
        'massing.taper': 0., 'massing.offset': 0., 'massing.podium': False,
        'massing.mechanical': False, 'massing.penthouse': False,
        'vegetation.count': 0, 'material.color': s['color'],
        'material.wall_texture': s['finish'], 'material.roof_color': [.25, .27, .25, 1],
        'material.frame_color': [.19, .20, .18, 1],
    }


def layer(key):
    return {
        'profile_id': stable_id('prof', 'architecture', key), 'version': '1.0.0',
        'kind': 'ARCHITECTURAL_STYLE', 'priority': 200, 'enabled': True,
        'display_name': STYLES[key]['label'], 'capabilities': [],
        'parameters': style_parameters(key),
    }


def replace_window(blueprint, component_id, module):
    """An explicit per-slot module override, using the existing component state."""
    from building_creator.generators.facade.kit_modules import validate_opening
    if module not in ('SLIDING', 'LATTICE', 'DEEP'):
        raise ValueError('Choose sliding, lattice or deep-frame windows.')
    def edit(doc):
        c=doc['components'].get(component_id)
        if not c or c['parameters'].get('kit_kind')!='OPENING' or '.WINDOW.' not in c['semantic']:
            raise ValueError('Select a kit window component.')
        if (c['state']['generation']=='DETACHED' or c['state']['lock']=='LOCKED'
                or c['state']['override']=='LOCKED_OVERRIDE'):
            raise ValueError('Unlock this window before replacing it; detached objects are independent.')
        stage=c.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
        if any(n['stage_type']==stage and n['state']=='LOCKED' for n in doc['stage_graph']['nodes'].values()):
            raise ValueError('Unlock the openings stage before replacing this window.')
        if doc['asset_bindings'].get(component_id,{}).get('binding_mode')=='EXACT':
            raise ValueError('Release the exact asset binding before replacing its procedural module.')
        c['parameters']['module']=module
        validate_opening(c['parameters'])
        c['semantic']='OPENING.WINDOW.'+module
        c['state']['override']='OVERRIDDEN'
        c.get('extensions',{}).pop('org.buildingcreator.override',None)
    return blueprint.edited(edit)


def resolve_style(doc):
    """Explicit selection supplies defaults once, retaining edits on later compiles."""
    p = doc['parameters']
    key = p.get('building.style', 'LEGACY')
    if key == 'LEGACY':
        if doc['extensions'].get('org.buildingcreator.architecture'):
            raise ValueError('Return to a legacy design with the whole-building preset transition.')
        return None
    if key not in STYLES:
        if not doc['extensions'].get('org.buildingcreator.architecture'):
            # Existing asset compatibility tags (e.g. MODERN) are not kit IDs.
            return None
        raise ValueError('Unsupported architectural kit: ' + str(key))
    if p.get('building.type') not in ('APARTMENT', 'HOUSE', 'CUSTOM'):
        raise ValueError('These kits support residential/mixed use only. Choose Apartment, House or Custom.')
    state = doc['extensions'].get('org.buildingcreator.architecture', {})
    if state.get('version', VERSION) != VERSION or p.get('architecture.version', VERSION) != VERSION:
        raise ValueError('Newer architectural kit version; preserve this design without regenerating it.')
    if state.get('style') != key:
        old_defaults = style_parameters(state['style']) if state.get('style') in STYLES else {}
        if not state:
            from building_creator.profiles.authoring import default_parameters
            old_defaults = default_parameters(p['building.type'],seed=p['building.seed'])
        # Changing style is explicit. Unedited old defaults follow the new kit;
        # property overrides and deliberate custom settings retain precedence.
        for name, value in style_parameters(key).items():
            if name in doc['overrides']:
                continue
            if name not in p or p[name] == old_defaults.get(name):
                p[name] = deepcopy(value)
        # First activation preserves the user's footprint, orientation and seed.
        p['building.style'] = key
        documents = doc['extensions'].setdefault('org.buildingcreator.profiles', {}).setdefault('documents', [])
        ids = {stable_id('prof', 'architecture', k) for k in STYLES}
        documents[:] = [d for d in documents if d['profile_id'] not in ids] + [layer(key)]
        doc['profile_stack'] = [d for d in doc['profile_stack'] if d['profile_id'] not in ids] + [{
            'profile_id': layer(key)['profile_id'], 'version': '1.0.0', 'enabled': True, 'priority': 200}]
    for node in doc['stage_graph']['nodes'].values():
        if node['stage_type'] == 'SETUP':
            node['inputs'] = sorted(set(node['inputs']) | {'building.style', 'architecture.'})
    doc['extensions']['org.buildingcreator.architecture'] = {
        **state, 'version': VERSION, 'style': key,
    }
    return STYLES[key]
