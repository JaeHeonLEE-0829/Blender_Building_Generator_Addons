"""Export isolated evaluated derivatives without changing authoring data."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import tempfile

import bpy

from building_creator.blender.adapters.execution import main_thread, text_for
from building_creator.core.values import digest, validate_id


@dataclass(frozen=True)
class ExportAdapter:
    extension: str
    write: object


def _blend(scene, path):
    bpy.data.libraries.write(str(path), {scene}, path_remap='ABSOLUTE', fake_user=True, compress=True)
    return {'FINISHED'}


def _fbx(scene, path, axis_forward='-Y', axis_up='Z'):
    return bpy.ops.export_scene.fbx(
        filepath=str(path), check_existing=False, use_selection=True,
        use_mesh_modifiers=False, use_custom_props=True, bake_anim=False,
        object_types={'MESH', 'LIGHT', 'EMPTY'}, path_mode='COPY', embed_textures=True,
        axis_forward=axis_forward, axis_up=axis_up, apply_unit_scale=True)


def _glb(scene, path):
    return bpy.ops.export_scene.gltf(
        filepath=str(path), check_existing=False, export_format='GLB',
        use_selection=True, use_active_scene=True, export_extras=True,
        export_animations=False, export_apply=False, export_lights=True,
        export_yup=True, will_save_settings=False)


_ADAPTERS = {
    'BLEND': ExportAdapter('.blend', _blend),
    'FBX': ExportAdapter('.fbx', _fbx),
    'FBX_UNREAL': ExportAdapter('.fbx', _fbx),
    'FBX_UNITY': ExportAdapter('.fbx', lambda scene, path: _fbx(scene, path, '-Z', 'Y')),
    'GLB': ExportAdapter('.glb', _glb),
}


def register_export_adapter(name, extension, writer):
    """Register a namespaced writer receiving only the prepared derivative scene.

    The writer must return {'FINISHED'} and create the supplied single output file.
    It must not mutate external Blender IDs, fetch data, or write sidecar files.
    """
    main_thread()
    if ':' not in name or name in _ADAPTERS:
        raise ValueError('Export adapter names require a unique plugin namespace')
    if not extension.startswith('.') or not extension[1:].isalnum() or not callable(writer):
        raise ValueError('Invalid export extension or writer')
    _ADAPTERS[name] = ExportAdapter(extension, writer)


def unregister_export_adapter(name):
    main_thread()
    if ':' not in name:
        raise ValueError('Built-in export adapters cannot be removed')
    _ADAPTERS.pop(name, None)


def _metadata(source, building_id, instance_index=None):
    data = {'bc_building_id': building_id, 'bc_component_id': source['bc_component_id'],
            'bc_semantic': source.get('bc_semantic', source.type),
            'bc_export_derivative': True, 'bc_detached': bool(source.get('bc_detached'))}
    if instance_index is not None:
        data['bc_export_instance'] = instance_index
    return data


def export_building(scene, building_id, path, format, diagnostics):
    """Export one building as BLEND, FBX, GLB or a registered preparation target.

    Returns observational artifact metadata. Exceptions remain failures, with a
    structured diagnostic and deterministic cleanup of all owned temporary IDs.
    The existing destination is only replaced after complete successful output.
    """
    main_thread()
    validate_id(building_id, 'bldg')
    context = diagnostics.operation(building_id)
    diagnostics.trace('EXPORT.BEGIN', context, {'format': format})
    sandbox = None
    owned_objects = []
    owned_meshes = []
    owned_lights = []
    window = bpy.context.window
    original_scene = window.scene if window else None
    original_layer = window.view_layer if window else None
    source_layer = scene.view_layers[0]
    preserved_layers = [source_layer]
    if original_layer is not None and original_layer != source_layer:
        preserved_layers.append(original_layer)
    selections = [(layer, layer.objects.active,
                   [(obj, obj.select_get(view_layer=layer)) for obj in layer.objects])
                  for layer in preserved_layers]
    try:
        adapter = _ADAPTERS.get(format)
        if adapter is None:
            from building_creator.sdk import runtime_registry
            providers=dict(runtime_registry.implementations('EXPORT_ADAPTER'))
            provider=providers.get(format)
            if provider is not None:
                extension=getattr(provider,'extension','')
                if not extension.startswith('.') or not extension[1:].isalnum():
                    raise ValueError('Plugin export adapter must declare a file extension')
                adapter=ExportAdapter(extension,provider.export)
        if adapter is None:
            raise ValueError('Unsupported export format')
        destination = Path(path).expanduser().resolve()
        if destination.suffix.lower() != adapter.extension.lower():
            raise ValueError('Output extension does not match selected export format')
        if bpy.data.filepath and destination == Path(bpy.data.filepath).resolve():
            raise ValueError('A derivative cannot replace the current authoring file')
        sources = [obj for obj in scene.objects if obj.get('bc_building_id') == building_id
                   and obj.get('bc_component_id')]
        if not sources:
            raise ValueError('Building has no managed exportable objects')
        ids = [validate_id(obj['bc_component_id'], 'cmp') for obj in sources]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate managed component identities')
        if any(obj.mode != 'OBJECT' for obj in sources):
            raise ValueError('Finish editing managed objects before export')
        unsupported = {obj.type for obj in sources} - {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META', 'LIGHT', 'EMPTY'}
        if unsupported:
            raise ValueError('Unsupported managed export object types: ' + ', '.join(sorted(unsupported)))

        sandbox = bpy.data.scenes.new('Building Creator export derivative')
        sandbox.unit_settings.system = 'METRIC'
        sandbox.unit_settings.scale_length = 1.0
        sandbox['bc_building_id'] = building_id
        sandbox['bc_export_derivative'] = True
        sandbox['bc_export_format'] = format
        blueprint_text = text_for(building_id, 'blueprint')
        blueprint_hash = hashlib.sha256(blueprint_text.as_string().encode('utf-8')).hexdigest() if blueprint_text else None
        if blueprint_hash:
            sandbox['bc_source_blueprint_hash'] = blueprint_hash

        def realize(source, evaluated, matrix, depsgraph, instance_index=None):
            if evaluated.type == 'LIGHT':
                data = evaluated.data.copy()
                owned_lights.append(data)
            elif evaluated.type == 'EMPTY':
                data = None
            else:
                data = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True,
                                                       depsgraph=depsgraph)
                if data is None:
                    raise ValueError('Managed geometry could not be evaluated for export')
                owned_meshes.append(data)
            obj = bpy.data.objects.new(source.get('bc_semantic', 'Building component'), data)
            owned_objects.append(obj)
            sandbox.collection.objects.link(obj)
            obj.matrix_world = matrix
            for key, value in _metadata(source, building_id, instance_index).items():
                obj[key] = value
            if blueprint_hash:
                obj['bc_source_blueprint_hash'] = blueprint_hash

        with bpy.context.temp_override(scene=scene, view_layer=source_layer):
            source_layer.update()
            depsgraph = bpy.context.evaluated_depsgraph_get()
            for source in sorted(sources, key=lambda obj: obj['bc_component_id']):
                evaluated = source.evaluated_get(depsgraph)
                realize(source, evaluated, evaluated.matrix_world.copy(), depsgraph)
            managed = {obj.as_pointer(): obj for obj in sources}
            instance_index = 0
            for instance in depsgraph.object_instances:
                if not instance.is_instance or instance.parent is None:
                    continue
                source = managed.get(instance.parent.original.as_pointer())
                if source is None:
                    continue
                if instance.object.type not in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META', 'LIGHT', 'EMPTY'}:
                    raise ValueError('Unsupported evaluated building instance')
                realize(source, instance.object, instance.matrix_world.copy(), depsgraph, instance_index)
                instance_index += 1

        diagnostics.trace('EXPORT.PREPARED', context, {
            'source_components': len(sources), 'exported_objects': len(owned_objects),
            'instances': instance_index, 'source_blueprint_hash': blueprint_hash})
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='bc-export-', dir=destination.parent) as temporary:
            output = Path(temporary) / ('building' + adapter.extension)
            layer = sandbox.view_layers[0]
            with bpy.context.temp_override(scene=sandbox, view_layer=layer,
                                           selected_objects=owned_objects,
                                           selected_editable_objects=owned_objects,
                                           active_object=owned_objects[0], object=owned_objects[0]):
                layer.update()
                for obj in owned_objects:
                    obj.select_set(True, view_layer=layer)
                layer.objects.active = owned_objects[0]
                result = adapter.write(sandbox, output)
            if result != {'FINISHED'} or not output.is_file() or output.stat().st_size == 0:
                raise RuntimeError('Export did not produce a complete output file')
            checksum = hashlib.sha256()
            with output.open('rb') as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b''):
                    checksum.update(block)
            artifact_hash = checksum.hexdigest()
            size_bytes = output.stat().st_size
            output.replace(destination)
        result = {'format': format, 'building_id': building_id, 'path': str(destination),
                  'size_bytes': size_bytes, 'sha256': artifact_hash,
                  'source_components': len(sources), 'exported_objects': len(owned_objects),
                  'component_ids_hash': digest(sorted(ids)), 'source_blueprint_hash': blueprint_hash}
        diagnostics.trace('EXPORT.COMPLETE', context, {k: v for k, v in result.items() if k != 'path'})
        return result
    except Exception as exc:
        # Export is an Application-facing failure boundary: preserve and re-raise.
        diagnostics.report('BC.EXPORT.FAILED', context,
                           actual={'exception': type(exc).__name__, 'message': str(exc)})
        raise
    finally:
        if window is not None:
            window.scene = original_scene
            window.view_layer = original_layer
        for layer, active, selected in selections:
            for obj, state in selected:
                obj.select_set(state, view_layer=layer)
            layer.objects.active = active
        for obj in owned_objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        if sandbox is not None:
            bpy.data.scenes.remove(sandbox)
        for mesh in owned_meshes:
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        for light in owned_lights:
            if light.users == 0:
                bpy.data.lights.remove(light)
