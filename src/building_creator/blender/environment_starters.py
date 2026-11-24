"""The existing browser supplies explicit starting-slot choices, without applying them."""
from pathlib import Path
from building_creator.profiles.environment_starters import RECIPES, blueprint
from building_creator.application.commands.designs import validate_preset, _rebase
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.values import new_id
from building_creator.core.city import footprint


def catalog(scene):
    from building_creator.blender import city_catalog
    result = dict(city_catalog.entries(scene, True))
    for key, name, occupancy, style, shape, x in RECIPES:
        result['builtin:'+key] = {'key':'builtin:'+key, 'name':name, 'type':occupancy,
            'style':style,'shape':footprint(blueprint(key).to_dict()['parameters']),
            'missing':[], 'ready':False,
            'thumbnail':Path(__file__).parents[1]/'resources/environments'/(key+'.png')}
    return result


def selected(scene):
    from building_creator.blender import city_catalog
    from building_creator.blender.adapters.execution import load_blueprint
    from building_creator.blender.persistence import presets
    metadata = None; result = []
    for slot, recipe in enumerate(RECIPES):
        key = getattr(scene.bc_environment, 'starter_'+str(slot)) or 'builtin:'+recipe[0]
        if key.startswith('builtin:'):
            bp = blueprint(key.removeprefix('builtin:')); name = next(r[1] for r in RECIPES if 'builtin:'+r[0]==key)
        else:
            metadata = metadata or city_catalog.entries(scene, True)
            item = metadata.get(key)
            if not item or item['missing']: raise ValueError('시작 건물 참조가 없습니다. 이미지를 다시 선택하세요: '+key)
            bp = validate_preset(presets.read(item['path'])) if item.get('path') else load_blueprint(item['design_id'])
            if bp is None: raise ValueError('시작 건물 설계가 없습니다: '+key)
            bp = BuildingBlueprint(_rebase(bp.to_dict(), new_id('bldg'))); name = item['name']
        result.append({'key':key,'name':name,'x':recipe[-1],'blueprint':bp})
    return result
