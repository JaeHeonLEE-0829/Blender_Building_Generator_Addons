"""Versioned starting recipes; occupancy/style remain separate Blueprint inputs."""
from building_creator.profiles.architecture import style_parameters
from building_creator.profiles.authoring import create_blueprint

RECIPES = (
    ('showa_house', '쇼와 목조 주택', 'HOUSE', 'TOKYO_SHOWA', 'RECTANGLE', -27),
    ('seoul_house', '서울 벽돌 다가구 · L자', 'HOUSE', 'SEOUL_LOWRISE', 'L', 0),
    ('concrete_apartment', '콘크리트 아파트 · U자', 'APARTMENT', 'CIVIC_BRUTALIST', 'U', 28),
)


def blueprint(key):
    _, _, occupancy, style, shape, _ = next(r for r in RECIPES if r[0] == key)
    values = style_parameters(style, occupancy)
    values.update({'building.archetype': shape, 'vegetation.count': 0})
    if occupancy == 'APARTMENT': values.update({'building.floor_count': 4, 'site.width': 18., 'site.depth': 14.})
    return create_blueprint(occupancy, parameters=values)
