"""Main-thread snapshots of native asset sources into copied, JSON-safe values.

Object sources use object-local coordinates; collection sources use collection
coordinates minus ``instance_offset``. The caller applies adapter_transform.
No source ID, source shader, selection or scene is modified by this adapter.
"""
from pathlib import Path, PureWindowsPath

import bpy
from mathutils import Matrix

from .execution import main_thread


def _ids():
    result = {}
    for prop in bpy.data.bl_rna.properties:
        if prop.type != 'COLLECTION':
            continue
        for value in getattr(bpy.data, prop.identifier, ()):
            if isinstance(value, bpy.types.ID):
                result[value.as_pointer()] = value
    return result


def _reject_scripts(roots):
    # user_map is ID -> its users; reverse it to walk source dependencies.
    dependencies = {}
    for dependency, users in bpy.data.user_map().items():
        for user in users:
            dependencies.setdefault(user, set()).add(dependency)
    pending, seen = list(roots), set()
    while pending:
        value = pending.pop()
        if value in seen:
            continue
        seen.add(value)
        animation = getattr(value, 'animation_data', None)
        if animation and any(curve.driver.type == 'SCRIPTED' for curve in animation.drivers):
            raise ValueError('Asset source uses scripted drivers; executable source evaluation is unsupported')
        pending.extend(dependencies.get(value, ()))


def _name(source):
    name = source.get('datablock_name') or source.get('locator', '')
    if '://' in name:
        name = name.split('://', 1)[1]
    if not name:
        raise ValueError('Asset source requires an explicit named datablock')
    return name


def _external(source, root):
    if root is None:
        raise ValueError('External blend source requires a confined source root')
    relative = source.get('locator', '')
    name = source.get('datablock_name')
    if not name:
        raise ValueError('External blend source requires datablock_name')
    candidate = Path(relative)
    windows = PureWindowsPath(relative)
    if candidate.is_absolute() or windows.is_absolute() or windows.drive:
        raise ValueError('External blend locator must be relative to the source root')
    base = Path(root).resolve(strict=True)
    path = (base / candidate).resolve(strict=True)
    if not path.is_relative_to(base) or path.suffix.lower() != '.blend':
        raise ValueError('External blend source escapes its root or is not a .blend file')
    with bpy.data.libraries.load(str(path), link=False) as (available, loaded):
        kinds = [kind for kind in ('objects', 'collections', 'materials') if name in getattr(available, kind)]
        if len(kinds) != 1:
            raise ValueError('External blend datablock is missing or ambiguous: ' + name)
        kind = kinds[0]
        setattr(loaded, kind, [name])
    value = getattr(loaded, kind)[0]
    if value is None:
        raise ValueError('External blend datablock could not be loaded: ' + name)
    return value


def _different(a, b):
    if hasattr(a, '__len__') and not isinstance(a, str):
        return len(a) != len(b) or any(abs(float(x)-float(y)) > 1e-6 for x, y in zip(a, b))
    return abs(float(a)-float(b)) > 1e-6


def _material(material):
    result = {'material.style': 'PBR'}
    if not material.use_nodes:
        result.update({'material.color': list(material.diffuse_color),
                       'material.roughness': float(material.roughness),
                       'material.metallic': float(material.metallic),
                       'material.alpha': float(material.diffuse_color[3])})
        return {'kind': 'MATERIAL', 'appearance': result}
    tree = material.node_tree
    outputs = [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL' and node.is_active_output]
    if len(outputs) != 1:
        raise ValueError('Material source requires one active Material Output')
    output = outputs[0]
    surface = output.inputs['Surface']
    if output.inputs['Volume'].is_linked or output.inputs['Displacement'].is_linked or len(surface.links) != 1:
        raise ValueError('Material source contains unsupported volume, displacement or surface shading')
    shader = surface.links[0].from_node
    if shader.type != 'BSDF_PRINCIPLED' or any(socket.is_linked for socket in shader.inputs):
        raise ValueError('Material source requires an untextured Principled shader with constant inputs')
    supported = {'Base Color': 'material.color', 'Roughness': 'material.roughness',
                 'Metallic': 'material.metallic', 'IOR': 'material.ior', 'Alpha': 'material.alpha',
                 'Transmission Weight': 'material.transmission', 'Emission Color': 'material.emission_color',
                 'Emission Strength': 'material.emission_strength'}
    reference = bpy.data.materials.new('BC asset shader reference')
    reference.use_nodes = True
    try:
        defaults = next(node for node in reference.node_tree.nodes if node.type == 'BSDF_PRINCIPLED')
        for setting in ('distribution', 'subsurface_method'):
            if getattr(shader, setting, None) != getattr(defaults, setting, None):
                raise ValueError('Material source has an unsupported shader setting: ' + setting)
        reference_inputs = {socket.identifier: socket for socket in defaults.inputs}
        for socket in shader.inputs:
            if socket.name in supported:
                value = socket.default_value
                result[supported[socket.name]] = list(value) if hasattr(value, '__len__') else float(value)
            elif hasattr(socket, 'default_value') and _different(socket.default_value, reference_inputs[socket.identifier].default_value):
                raise ValueError('Material source has an unsupported nondefault shader input: ' + socket.name)
    finally:
        bpy.data.materials.remove(reference)
    return {'kind': 'MATERIAL', 'appearance': result}


def _evaluation_copy(source, objects=None, collections=None):
    """Copy source ownership, realizing GN instances only on temporary objects."""
    objects = {} if objects is None else objects
    collections = {} if collections is None else collections
    if isinstance(source, bpy.types.Collection):
        if source in collections:
            return collections[source]
        copied = bpy.data.collections.new('BC asset collection evaluation')
        copied.instance_offset = source.instance_offset
        collections[source] = copied
        for member in source.all_objects:
            copied.objects.link(_evaluation_copy(member, objects, collections))
        return copied
    if source in objects:
        return objects[source]
    copied = source.copy()
    objects[source] = copied
    if source.instance_collection:
        copied.instance_collection = _evaluation_copy(source.instance_collection, objects, collections)
    if any(modifier.type == 'NODES' and modifier.node_group for modifier in source.modifiers):
        group = bpy.data.node_groups.new('BC asset realize evaluation', 'GeometryNodeTree')
        group.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
        group.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
        input_node = group.nodes.new('NodeGroupInput')
        output_node = group.nodes.new('NodeGroupOutput')
        realize = group.nodes.new('GeometryNodeRealizeInstances')
        group.links.new(input_node.outputs['Geometry'], realize.inputs['Geometry'])
        group.links.new(realize.outputs['Geometry'], output_node.inputs['Geometry'])
        modifier = copied.modifiers.new('BC asset realize evaluation', 'NODES')
        modifier.node_group = group
    return copied


def _mesh_snapshot(source):
    source = _evaluation_copy(source)
    scene = bpy.data.scenes.new('BC asset evaluation')
    scene.frame_current = bpy.context.scene.frame_current
    scene.frame_subframe = bpy.context.scene.frame_subframe
    if isinstance(source, bpy.types.Collection):
        scene.collection.children.link(source)
        basis = Matrix.Translation(-source.instance_offset)
    else:
        scene.collection.objects.link(source)
        basis = None
    geometry = {'kind': 'MESH', 'vertices': [], 'faces': [], 'materials': [], 'face_materials': []}
    try:
        layer = scene.view_layers[0]
        with bpy.context.temp_override(scene=scene, view_layer=layer):
            layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            if basis is None:
                world = source.evaluated_get(graph).matrix_world
                if abs(world.to_3x3().determinant()) < 1e-12:
                    raise ValueError('Asset source has a singular object transform')
                basis = world.inverted()
            for instance in graph.object_instances:
                evaluated = instance.object
                if evaluated.type not in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}:
                    continue
                mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
                if mesh is None:
                    continue
                try:
                    matrix = basis @ instance.matrix_world
                    offset = len(geometry['vertices'])
                    geometry['vertices'].extend([list(matrix @ vertex.co) for vertex in mesh.vertices])
                    role_indices = []
                    for material in mesh.materials:
                        role = str(material.get('bc_material_role', material.name)) if material else 'asset'
                        if role not in geometry['materials']:
                            geometry['materials'].append(role)
                        role_indices.append(geometry['materials'].index(role))
                    if not role_indices:
                        if 'asset' not in geometry['materials']:
                            geometry['materials'].append('asset')
                        role_indices = [geometry['materials'].index('asset')]
                    reflected = matrix.to_3x3().determinant() < 0
                    for polygon in mesh.polygons:
                        face = [offset + index for index in polygon.vertices]
                        geometry['faces'].append(list(reversed(face)) if reflected else face)
                        geometry['face_materials'].append(role_indices[min(polygon.material_index, len(role_indices)-1)])
                finally:
                    evaluated.to_mesh_clear()
    finally:
        bpy.data.scenes.remove(scene)
    if not geometry['faces']:
        raise ValueError('Asset source contains no evaluated mesh faces')
    return geometry


def geometry_from_source(asset_document, root=None):
    """Snapshot OBJECT/COLLECTION/GEOMETRY_NODES/MATERIAL/EXTERNAL_BLEND.

    EXTERNAL_BLEND requires a root-relative .blend locator and unambiguous
    datablock_name. All imported dependencies and temporary IDs are removed,
    including on failure. Returned values never contain Blender references.
    Missing sources and unsupported shaders raise ValueError. Evaluation is
    main-thread only and sources with scripted drivers are rejected.
    """
    main_thread()
    source = asset_document.get('source', {})
    kind = source.get('kind')
    before = _ids()
    try:
        if kind == 'EXTERNAL_BLEND':
            value = _external(source, root)
        else:
            collections = {'OBJECT': bpy.data.objects, 'GEOMETRY_NODES': bpy.data.objects,
                           'COLLECTION': bpy.data.collections, 'MATERIAL': bpy.data.materials}
            if kind not in collections:
                raise ValueError('Unsupported native asset source kind: ' + str(kind))
            value = collections[kind].get(_name(source))
            if value is None:
                raise ValueError('Asset source datablock is missing: ' + _name(source))
        _reject_scripts([value])
        if kind == 'GEOMETRY_NODES' and not any(mod.type == 'NODES' and mod.node_group for mod in value.modifiers):
            raise ValueError('Geometry Nodes source requires a source object with a node group')
        return _material(value) if isinstance(value, bpy.types.Material) else _mesh_snapshot(value)
    finally:
        created = [value for pointer, value in _ids().items() if pointer not in before]
        if created:
            bpy.data.batch_remove(created)
