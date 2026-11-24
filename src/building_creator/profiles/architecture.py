"""Opt-in, versioned architecture layers, independent of occupancy and finish.

Dimensions below are art-direction choices, not historical measurements.
Legacy documents never acquire a style simply by being loaded.
"""
from copy import deepcopy
from building_creator.core.values import stable_id

VERSION = 2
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
        'label': '도쿄 쇼와 · 주택·가로건축 / Tokyo Showa',
        'scope': '도쿄 1927–1955 · 가로형 간판건축 / 쇼와 초기 목조 주택',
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


def style_parameters(key, occupancy='APARTMENT', version=VERSION):
    if key not in STYLES:
        raise ValueError('Unknown architectural kit: ' + str(key))
    s = STYLES[key]
    values = {
        'building.style': key, 'architecture.version': version,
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
    if version>=2:
        values.update({'architecture.ground_use':'AUTO','architecture.facade_detail':True,
            'architecture.services':True,'architecture.detail_variation':.35,
            'architecture.roof_pitch':28.,'architecture.eave':.45})
        if key=='CIVIC_BRUTALIST':
            values.update({'architecture.setback_floors':1,'architecture.setback':.8})
        if occupancy=='HOUSE':
            values.update({'building.floor_count':2,'site.width':10.,'site.depth':8.,
                'architecture.ground_height':2.8,'architecture.bay_width':2.7,
                'architecture.wing_width':3.2,'architecture.bar_depth':3.2,
                'door.width':.95,'door.height':2.1,'architecture.rooftop':False,
                'balcony.enabled':False})
            if key=='TOKYO_SHOWA':
                values.update({'material.wall_texture':'WOOD','material.color':[.46,.38,.25,1],
                    'material.roof_color':[.14,.19,.22,1],'architecture.bay_width':2.4,
                    'window.width':1.5,'window.height':1.35})
            elif key=='SEOUL_LOWRISE':
                values.update({'architecture.rooftop':True,
                    'architecture.setback_floors':1,'architecture.setback':.8})
            elif key=='CIVIC_BRUTALIST':
                values.update({'architecture.rooftop':True,'balcony.enabled':True})
    return values


def layer(key,occupancy='APARTMENT',version=VERSION):
    return {
        'profile_id': stable_id('prof', 'architecture', key), 'version': f'{version}.0.0',
        'kind': 'ARCHITECTURAL_STYLE', 'priority': 200, 'enabled': True,
        'display_name': STYLES[key]['label'], 'capabilities': [],
        'parameters': style_parameters(key,occupancy,version),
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


def deactivate_style(doc):
    """Explicit legacy selection removes only this kit's layer and unedited defaults."""
    state=doc['extensions'].get('org.buildingcreator.architecture',{})
    if state.get('style') not in STYLES:return
    if state.get('version',1) not in (1,2) or doc['parameters'].get('architecture.version',1) not in (1,2):
        raise ValueError('Newer architectural kit version; preserve this design without regenerating it.')
    from building_creator.generators.building import preserve_population
    if any(c['state']['generation']!='DETACHED' and preserve_population(c,doc) for c in doc['components'].values()):
        raise ValueError('잠금·직접 수정된 부품이 있어 양식을 전환할 수 없습니다. 잠금을 해제하거나 사본을 편집하세요 / Protected components prevent this style change')
    from building_creator.profiles.authoring import default_parameters
    p=doc['parameters']; defaults=default_parameters(p['building.type'],seed=p['building.seed'])
    for key,value in style_parameters(state['style'],state.get('occupancy',p['building.type']),state.get('version',1)).items():
        if key not in doc['overrides'] and p.get(key)==value:
            if key in defaults:p[key]=deepcopy(defaults[key])
            else:p.pop(key,None)
    p['building.style']='LEGACY'
    ids={stable_id('prof','architecture',k) for k in STYLES}
    documents=doc['extensions'].get('org.buildingcreator.profiles',{}).get('documents',[])
    documents[:]=[d for d in documents if d['profile_id'] not in ids]
    doc['profile_stack']=[r for r in doc['profile_stack'] if r['profile_id'] not in ids]
    for key in ('faces','omitted','levels','module_contract','structural_parameters'):state.pop(key,None)
    state.update(style='LEGACY')


def resolve_style(doc):
    """Explicit selection supplies defaults once, retaining edits on later compiles."""
    p = doc['parameters']
    key = p.get('building.style', 'LEGACY')
    if key == 'LEGACY':
        deactivate_style(doc)
        return None
    if key not in STYLES:
        if not doc['extensions'].get('org.buildingcreator.architecture'):
            # Existing asset compatibility tags (e.g. MODERN) are not kit IDs.
            return None
        raise ValueError('Unsupported architectural kit: ' + str(key))
    if p.get('building.type') not in ('APARTMENT', 'HOUSE', 'CUSTOM'):
        raise ValueError('These kits support residential/mixed use only. Choose Apartment, House or Custom.')
    state = doc['extensions'].get('org.buildingcreator.architecture', {})
    if state.get('version',1) not in (1,2) or p.get('architecture.version',VERSION) not in (1,2):
        raise ValueError('Newer architectural kit version; preserve this design without regenerating it.')
    occupancy=p['building.type']
    switching=state.get('style')!=key
    revision=(p.get('architecture.version',VERSION) if not state else VERSION) if switching else p.get('architecture.version',state.get('version',1))
    prior_occupancy=state.get('occupancy',occupancy)
    # Old v1 documents retain their exact assembly until an explicit switch/upgrade.
    if switching or revision!=state.get('version',1) or prior_occupancy!=occupancy:
        old_defaults = style_parameters(state['style'],prior_occupancy,state.get('version',1)) if state.get('style') in STYLES else {}
        if state.get('style') not in STYLES:
            from building_creator.profiles.authoring import default_parameters
            old_defaults = default_parameters(p['building.type'],seed=p['building.seed'])
        # Changing style is explicit. Unedited old defaults follow the new kit;
        # property overrides and deliberate custom settings retain precedence.
        new_defaults=style_parameters(key,occupancy,revision)
        effective_floors=(new_defaults['building.floor_count'] if p.get('building.floor_count')==old_defaults.get('building.floor_count')
                          else p.get('building.floor_count',new_defaults['building.floor_count']))
        if effective_floors==1:new_defaults['architecture.setback_floors']=0
        for name, value in new_defaults.items():
            if name in doc['overrides']:
                continue
            if name not in p or p[name] == old_defaults.get(name):
                p[name] = deepcopy(value)
        # First activation preserves the user's footprint, orientation and seed.
        p['building.style'] = key
        p['architecture.version']=revision
        documents = doc['extensions'].setdefault('org.buildingcreator.profiles', {}).setdefault('documents', [])
        ids = {stable_id('prof', 'architecture', k) for k in STYLES}
        documents[:] = [d for d in documents if d['profile_id'] not in ids] + [layer(key,occupancy,revision)]
        doc['profile_stack'] = [d for d in doc['profile_stack'] if d['profile_id'] not in ids] + [{
            'profile_id': layer(key)['profile_id'], 'version': f'{revision}.0.0', 'enabled': True, 'priority': 200}]
    for node in doc['stage_graph']['nodes'].values():
        if node['stage_type'] == 'SETUP':
            node['inputs'] = sorted(set(node['inputs']) | {'building.style', 'architecture.'})
    doc['extensions']['org.buildingcreator.architecture'] = {
        **state, 'version': revision, 'style': key,
    }
    style=deepcopy(STYLES[key])
    if revision>=2:
        doc['extensions']['org.buildingcreator.architecture']['occupancy']=occupancy
        style.update(revision=revision,occupancy=occupancy,key=key)
        if occupancy=='HOUSE' and key=='TOKYO_SHOWA':
            style.update(roof='GABLE',cornice=.2)
    return style
