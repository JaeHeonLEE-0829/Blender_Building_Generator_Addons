"""Property group fields for Modular Connection Hubs (`connection_hubs`)."""
from bpy.props import EnumProperty, FloatProperty, StringProperty

_hub_strings = {}


def hub_items(settings, context):
    from building_creator.blender.display_environment import load_environment
    env = load_environment(settings.id_data)
    items = [('NONE', '연결점 지정', '편집할 연결점 모듈을 선택하세요')]
    if env and not env.read_only:
        style_ko = {'BRIDGEHEAD': '교두보', 'PLAZA': '광장', 'ROUNDABOUT': '로터리'}
        for hid, h in sorted(env.data.get('connection_hubs', {}).items()):
            lbl = f"{style_ko.get(h.get('style', ''), '허브')} ({len(h.get('ports', []))}갈래) · {hid[-6:]}"
            items.append((hid, lbl, hid))
    return [_hub_strings.setdefault(v, v) for v in items]


def hub_get(settings):
    return next((i for i, v in enumerate(hub_items(settings, None)) if v[0] == settings.hub_selection_id), 0)


def hub_set(settings, index):
    items = hub_items(settings, None)
    settings.hub_selection_id = items[index][0] if 0 <= index < len(items) else ''


PROPERTIES = {
    'hub_selection_id': StringProperty(default='', options={'HIDDEN'}),
    'hub_selection': EnumProperty(
        name='연결점 모듈',
        items=hub_items,
        get=hub_get,
        set=hub_set,
    ),
    'hub_style': EnumProperty(
        name='모듈 스타일',
        items=[
            ('BRIDGEHEAD', '교두보·계단형', '다리·도로를 석재 계단·난간·옹벽으로 깔끔하게 연결합니다'),
            ('PLAZA', '광장형', '여러 갈래 도로·다리를 자연스럽게 모으는 원형 포장 광장입니다'),
            ('ROUNDABOUT', '로터리형', '중앙 교통섬과 포장 도로가 있는 원형 로터리 교차점입니다'),
        ],
        default='BRIDGEHEAD',
    ),
    'hub_radius': FloatProperty(
        name='모듈 반경 (m)',
        default=2.4,
        min=1.4,
        max=16.0,
        step=10,
        precision=2,
    ),
    'hub_material': EnumProperty(
        name='포장 재질',
        items=[
            ('sidewalk', '보도 석재', '밝은 석재 보도 포장'),
            ('asphalt', '아스팔트', '차도 아스팔트 포장'),
            ('retaining', '석축 콘크리트', '견고한 교두보 석축 포장'),
        ],
        default='sidewalk',
    ),
    'hub_height_offset': FloatProperty(
        name='높이 미세 조정 (m)',
        default=0.0,
        min=-5.0,
        max=5.0,
        step=5,
        precision=2,
        options={'SKIP_SAVE'},
    ),
}
