"""One-click Top-Down Coarse-to-Fine real-3D scene and building starter operator."""
from __future__ import annotations

import bpy
from bpy.props import StringProperty


_LANDSCAPE_PRESETS: dict[str, dict[str, object]] = {
    'HILLSIDE_VILLAGE': {
        'development_kind': 'NONE',
        'start': 'HILLSIDE',
        'size': 100.0,
        'roads': True,
        'vegetation': True,
        'buildings': True,
    },
    'SINGLE_TERRAIN': {
        'development_kind': 'NONE',
        'start': 'SINGLE',
        'size': 100.0,
        'roads': True,
        'vegetation': True,
    },
    'COMMERCIAL_STREET': {
        'development_kind': 'COMMERCIAL',
        'size': 140.0,
    },
    'COUNTRYSIDE_FARM': {
        'development_kind': 'COUNTRYSIDE',
        'size': 140.0,
    },
    'SEA_COAST': {
        'development_kind': 'SEA',
        'size': 128.0,
    },
    'MOUNTAIN_PASS': {
        'development_kind': 'MOUNTAIN',
        'size': 128.0,
    },
    'VALLEY_STREAM': {
        'development_kind': 'VALLEY',
        'size': 128.0,
    },
    'INDUSTRIAL_DISTRICT': {
        'development_kind': 'INDUSTRIAL',
        'size': 192.0,
    },
    'GREEN_PARK': {
        'development_kind': 'GREEN',
        'size': 128.0,
    },
}

_STANDALONE_PROFILES: dict[str, str] = {
    'STANDALONE_HOUSE': 'HOUSE',
    'STANDALONE_APARTMENT': 'APARTMENT',
    'STANDALONE_SHOP': 'CUSTOM',
    'STANDALONE_TRADITIONAL': 'TRADITIONAL',
    'STANDALONE_FACTORY': 'FACTORY',
}


def _normalize_modal_dispatch(result: set[str]) -> set[str]:
    return {'FINISHED'} if result == {'RUNNING_MODAL'} else result


class BC_OT_quick_start(bpy.types.Operator):
    """Create a complete real-3D landscape scene or standalone building in one click."""

    bl_idname = 'building_creator.quick_start'
    bl_label = '빠른 시작 / Quick Start'
    bl_description = '원클릭으로 실제 3D 완성 배경 또는 단독 건물을 즉시 생성합니다'
    bl_options = {'REGISTER', 'UNDO'}

    preset_key: StringProperty(
        name='프리셋 키 / Preset Key',
        default='HILLSIDE_VILLAGE',
        options={'SKIP_SAVE'},
    )

    def execute(self, context):
        from building_creator.operators.jobs import generation_running
        from building_creator.blender.live_apply import enhance_viewport_shading, reset_managed_world

        scene = context.scene
        if generation_running() or scene.bc_environment.busy:
            ko = scene.bc_settings.language == 'KO'
            self.report(
                {'WARNING'},
                '진행 중인 생성 작업이 끝난 뒤 다시 시도하세요.'
                if ko else 'Wait for the active generation task to finish first.',
            )
            return {'CANCELLED'}

        key = self.preset_key.strip().upper()
        s = scene.bc_environment
        bc_settings = scene.bc_settings

        if key in _LANDSCAPE_PRESETS:
            reset_managed_world(scene)
            spec = _LANDSCAPE_PRESETS[key]
            s.development_kind = str(spec['development_kind'])
            if 'start' in spec:
                s.start = str(spec['start'])
            s.size = float(spec['size'])
            if 'roads' in spec:
                s.roads = bool(spec['roads'])
            if 'vegetation' in spec:
                s.vegetation = bool(spec['vegetation'])
            if 'buildings' in spec:
                s.buildings = bool(spec['buildings'])
            bc_settings.last_theme_key = key
            enhance_viewport_shading(context)
            return _normalize_modal_dispatch(
                bpy.ops.building_creator.live_commit(domain='ENVIRONMENT')
            )

        if key == 'RESEED_ENVIRONMENT':
            reset_managed_world(scene)
            s.seed = max(0, int(s.seed) + 1)
            enhance_viewport_shading(context)
            return _normalize_modal_dispatch(
                bpy.ops.building_creator.live_commit(domain='ENVIRONMENT')
            )

        if key in _STANDALONE_PROFILES:
            reset_managed_world(scene)
            target_profile = _STANDALONE_PROFILES[key]
            bc_settings.new_profile = target_profile
            bc_settings.hub_stage = 'REFINE'
            enhance_viewport_shading(context)
            result = bpy.ops.building_creator.generate(
                new_building=True,
                create_profile=bc_settings.new_profile,
            )
            return _normalize_modal_dispatch(result)

        ko = bc_settings.language == 'KO'
        self.report(
            {'WARNING'},
            f'알 수 없는 빠른 시작 항목입니다: {self.preset_key}'
            if ko else f'Unknown quick-start preset key: {self.preset_key}',
        )
        return {'CANCELLED'}


CLASSES = (BC_OT_quick_start,)
