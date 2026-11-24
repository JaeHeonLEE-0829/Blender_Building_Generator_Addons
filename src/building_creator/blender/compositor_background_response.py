"""Exact camera-only gain for an explicit emission-background capture.

This is deliberately not a BSDF-to-RGB conversion. Eevee evaluates that
conversion using a different lighting path, so it cannot promise unchanged
opaque-surface radiance. Only native Emission / Background closures and their
Add / Mix / group wiring are supported here. Textures, strengths, group instance
inputs and the original shader on all non-camera rays remain authored values.
All copies belong to the disposable checksum-bound render worker.
"""
import math

from building_creator.blender.compositor_materials import _Surface, port


def exposure(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value == 0. or not -16. <= value <= 16.:
        raise ValueError('실제 배경 응답 EV는 0 이외의 유한한 -16–16 값이어야 합니다.')
    return float(value), 2. ** value


class _RadianceSurface(_Surface):
    """Use the native instance-aware traversal, accepting one radiance closure."""
    def __init__(self, owner, closure):
        super().__init__(owner)
        self.closure = closure

    def shader(self, socket, context=()):
        if socket.is_output and not socket.node.mute:
            kind = socket.node.type
            if kind == self.closure:
                # Closure strength/color may be arbitrary linked native graphs.
                # They are scaled after evaluation, never reconstructed.
                port(socket.node, 'Strength')
                return
            if kind not in ('REROUTE', 'GROUP', 'GROUP_INPUT', 'MIX_SHADER', 'ADD_SHADER'):
                self.fail('정확한 배경 노출 응답은 Emission/Background와 Add/Mix/group 연결만 지원합니다.', socket, context)
        return super().shader(socket, context)


def validate(materials, world, ev, engine):
    """Fail before any scene render; leave the ordinary capture domain intact."""
    selected, gain = exposure(ev)
    if engine != 'BLENDER_EEVEE':
        raise ValueError('정확한 배경 노출 응답의 현재 검증 대상 엔진은 Eevee입니다.')
    for material in materials:
        if not material.use_nodes or material.node_tree is None:
            raise ValueError('배경 노출 응답에는 명시적인 노드 재질이 필요합니다: ' + material.name_full)
        outputs = [node for node in material.node_tree.nodes if node.type == 'OUTPUT_MATERIAL' and node.is_active_output]
        if len(outputs) != 1 or port(outputs[0], 'Volume').is_linked:
            raise ValueError('배경 노출 응답에는 단일 Surface 출력과 볼륨 없는 배경이 필요합니다.')
        _RadianceSurface(material, 'EMISSION').shader(port(outputs[0], 'Surface'))
    if world is not None:
        if not world.use_nodes or world.node_tree is None:
            raise ValueError('배경 노출 응답에는 명시적인 노드 World 또는 빈 World가 필요합니다.')
        outputs = [node for node in world.node_tree.nodes if node.type == 'OUTPUT_WORLD' and node.is_active_output]
        if len(outputs) != 1 or port(outputs[0], 'Volume').is_linked:
            raise ValueError('배경 노출 응답에는 단일 Surface 출력과 볼륨 없는 World가 필요합니다.')
        surface = port(outputs[0], 'Surface')
        if surface.is_linked:
            _RadianceSurface(world, 'BACKGROUND').shader(surface)
        # An unconnected World Surface is genuinely black; retain it verbatim.
    return selected, gain


def _scale_tree(tree, closure, gain, copies):
    """Scale native radiance strengths only on camera rays, preserving groups."""
    nodes, links = tree.nodes, tree.links
    authored = list(nodes)
    path = None
    factor = None
    for node in authored:
        nested = getattr(node, 'node_tree', None)
        if nested is not None:
            key = nested.as_pointer()
            if key not in copies:
                copies[key] = nested.copy()
                _scale_tree(copies[key], closure, gain, copies)
            node.node_tree = copies[key]
        if node.type != closure:
            continue
        if path is None:
            path = nodes.new('ShaderNodeLightPath')
            inverse = nodes.new('ShaderNodeMath'); inverse.operation = 'SUBTRACT'
            inverse.inputs[0].default_value = 1.; links.new(path.outputs['Is Camera Ray'], inverse.inputs[1])
            # (camera * gain) + (1-camera) avoids catastrophic cancellation
            # from 1 + camera*(gain-1) at the negative end of the EV range.
            factor = nodes.new('ShaderNodeMath'); factor.operation = 'MULTIPLY_ADD'
            links.new(path.outputs['Is Camera Ray'], factor.inputs[0]); factor.inputs[1].default_value = gain
            links.new(inverse.outputs[0], factor.inputs[2])
        strength = port(node, 'Strength')
        multiply = nodes.new('ShaderNodeMath'); multiply.operation = 'MULTIPLY'
        source = strength.links[0].from_socket if strength.is_linked else None
        if source is not None:
            links.new(source, multiply.inputs[0])
        else:
            multiply.inputs[0].default_value = strength.default_value
        links.new(factor.outputs[0], multiply.inputs[1])
        links.new(multiply.outputs[0], strength)


def material_copy(material, gain):
    copy = material.copy()
    _scale_tree(copy.node_tree, 'EMISSION', gain, {})
    return copy


def world_copy(world, gain):
    if world is None:
        return None
    copy = world.copy()
    _scale_tree(copy.node_tree, 'BACKGROUND', gain, {})
    return copy


def capture(scene, originals, modifiers, render, ev):
    """One explicit full render; restore every assigned pointer even on failure."""
    from building_creator.blender.compositor_sources import probe_geometry_nodes
    selected, gain = exposure(ev)
    materials, groups = {}, {}
    slots = [(slot, slot.link, slot.material) for obj in originals for slot in obj.material_slots if slot.material is not None]
    world = scene.world

    def scaled(material):
        if material is None:
            return None
        key = material.as_pointer()
        if key not in materials:
            materials[key] = material_copy(material, gain)
        return materials[key]

    try:
        for slot, _, material in slots:
            slot.link = 'OBJECT'; slot.material = scaled(material)
        for modifier, (group, values) in modifiers.items():
            modifier.node_group = probe_geometry_nodes(group, scaled, groups)
            for field, material in values.items():
                modifier[field] = scaled(material)
        scene.world = world_copy(world, gain)
        render('EXPOSED_FULL')
    finally:
        scene.world = world
        for modifier, (group, values) in modifiers.items():
            modifier.node_group = group
            for field, material in values.items():
                modifier[field] = material
        for slot, link, material in slots:
            slot.link = link; slot.material = material
    return {'version': 1, 'exposure_ev': selected, 'gain': gain,
            'method': 'CAMERA_EMISSION_GAIN', 'illumination_preserved': True,
            'vfx_materials_preserved': True, 'render_role': 'EXPOSED_FULL'}
