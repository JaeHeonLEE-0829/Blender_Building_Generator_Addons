"""Isolated CPU thumbnail rendering with verified per-user cache entries."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import tempfile
import threading

import bpy
from mathutils import Matrix, Quaternion, Vector

from building_creator.assets import Asset, thumbnail_cache_key
from building_creator.core.values import canonical_json, digest
from .execution import object_facts


def _png(path):
    return path.is_file() and path.stat().st_size > 24 and path.read_bytes()[:8] == b'\x89PNG\r\n\x1a\n'


def _remove_volatile_png_metadata(path):
    """Cycles writes elapsed time as PNG text even with visible stamping disabled."""
    source = path.read_bytes()
    result, offset = bytearray(source[:8]), 8
    while offset < len(source):
        if offset + 12 > len(source):
            raise ValueError('Truncated thumbnail PNG chunk')
        length = struct.unpack('>I', source[offset:offset + 4])[0]
        end = offset + length + 12
        if end > len(source):
            raise ValueError('Truncated thumbnail PNG payload')
        if source[offset + 4:offset + 8] not in (b'tEXt', b'iTXt', b'zTXt', b'tIME'):
            result.extend(source[offset:end])
        offset = end
    path.write_bytes(result)


def _settings(metadata):
    options = metadata.get('extensions', {}).get('org.buildingcreator.thumbnail', {})
    if not isinstance(options, dict):
        raise ValueError('Thumbnail options must be an object')
    size, samples = options.get('size', 256), options.get('samples', 16)
    if type(size) is not int or not 32 <= size <= 2048 or type(samples) is not int or not 1 <= samples <= 256:
        raise ValueError('Thumbnail size/samples outside supported bounds')
    captured = metadata.get('extensions', {}).get('org.buildingcreator.geometry')
    return dict(size=size, samples=samples, engine='CYCLES', device='CPU', seed=0,
                renderer_version=2 if captured else 1, blender_version=list(bpy.app.version)), options


def _atomic_copy(source, destination):
    if source.resolve() == destination.resolve():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix='.bc-thumbnail-', suffix='.png', dir=destination.parent)
    os.close(handle)
    try:
        shutil.copyfile(source, temporary)
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def render_thumbnail(source_object, asset_metadata, output_path=None):
    """Render into the selected disposable cache, preserving the source scene."""
    from building_creator.blender import cache_runtime
    cache=cache_runtime.derived_store(4*1024**2);leases=[]
    try:
        return _render_thumbnail(source_object,asset_metadata,output_path,cache,leases)
    finally:
        for owner,lease in leases:owner.unpin(lease)


def _render_thumbnail(source_object, asset_metadata, output_path, cache, leases):
    """Return a PNG Path. No source transforms, data, materials or scene are edited.

    CAMERA uses the active scene camera. VIEWPORT uses the active 3D region view;
    unavailable context raises ValueError. CUSTOM reads camera_position/target from
    extensions.org.buildingcreator.thumbnail. USER_IMAGE reads thumbnail.path.
    All other modes render a copied evaluated object in an isolated studio scene.
    """
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError('Thumbnail rendering requires the Blender main thread')
    metadata = Asset.from_dict(asset_metadata.to_dict() if isinstance(asset_metadata, Asset) else asset_metadata).to_dict()
    settings, options = _settings(metadata)
    mode, profile = metadata['thumbnail']['mode'], metadata['thumbnail']['profile']
    source_scene = bpy.context.scene
    source_image = None
    camera_matrix = None
    camera_properties = None
    if mode == 'USER_IMAGE':
        source_image = Path(bpy.path.abspath(metadata['thumbnail']['path'])).expanduser().resolve()
        if not source_image.is_file():
            raise ValueError('USER_IMAGE requires an existing thumbnail image')
        settings['image_sha256'] = hashlib.sha256(source_image.read_bytes()).hexdigest()
    else:
        if source_object is None or source_object.type not in ('MESH', 'CURVE', 'SURFACE', 'FONT', 'META'):
            raise ValueError('Thumbnail rendering requires an evaluable geometry object')
        settings['source_fingerprint'] = digest(object_facts(source_object))
        if mode == 'CAMERA':
            if source_scene.camera is None:
                raise ValueError('CAMERA thumbnail requires an active scene camera')
            camera_matrix = source_scene.camera.matrix_world.copy()
            camera_properties = dict(type=source_scene.camera.data.type, lens=source_scene.camera.data.lens,
                                     ortho_scale=source_scene.camera.data.ortho_scale,
                                     shift_x=source_scene.camera.data.shift_x, shift_y=source_scene.camera.data.shift_y)
            if camera_properties['type'] not in ('PERSP', 'ORTHO'):
                raise ValueError('Thumbnail camera must be perspective or orthographic')
        elif mode == 'VIEWPORT':
            region = getattr(bpy.context.space_data, 'region_3d', None)
            if region is None:
                raise ValueError('VIEWPORT thumbnail requires an active 3D View region')
            camera_matrix = region.view_matrix.inverted()
            camera_properties = dict(type='PERSP' if region.is_perspective else 'ORTHO',
                                     lens=bpy.context.space_data.lens, ortho_scale=region.view_distance * 2,
                                     shift_x=0, shift_y=0)
        if camera_matrix is not None:
            settings['camera_matrix'] = [list(row) for row in camera_matrix]
            settings['camera_properties'] = camera_properties
        if profile == 'CUSTOM' and camera_matrix is None:
            for field in ('camera_position', 'target'):
                value = options.get(field)
                if not isinstance(value, list) or len(value) != 3 or not all(type(v) in (int, float) and math.isfinite(v) for v in value):
                    raise ValueError('CUSTOM thumbnail requires finite camera_position and target vectors')
            if Vector(options['camera_position']) == Vector(options['target']):
                raise ValueError('CUSTOM camera position must differ from target')
            settings['custom_camera'] = {k: options[k] for k in ('camera_position', 'target')}

    key = thumbnail_cache_key(metadata, settings)
    cache_dir = cache.path('thumbnail','directory').parent
    cache_path, manifest_path = cache_dir / (key + '.png'), cache_dir / (key + '.json')
    leases.append((cache,cache.pin([cache_path,manifest_path])))
    destination = Path(output_path).expanduser().resolve() if output_path is not None else cache_path
    if destination.suffix.lower() != '.png':
        raise ValueError('Thumbnail output must use the .png extension')
    valid_cache = False
    if cache.read(cache_path,key) is not None and cache.read(manifest_path,key) is not None and _png(cache_path) and manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            valid_cache = manifest.get('key') == key and manifest.get('sha256') == hashlib.sha256(cache_path.read_bytes()).hexdigest()
        except (OSError, ValueError):
            valid_cache = False
    if valid_cache:
        _atomic_copy(cache_path, destination)
        return destination

    scene = None
    owned_objects, owned_meshes, owned_cameras, owned_lights = [], [], [], []
    world, image = None, None
    handle, render_path = tempfile.mkstemp(prefix='.render-', suffix='.png', dir=cache_dir)
    os.close(handle)
    try:
        scene = bpy.data.scenes.new('BC Thumbnail Studio')
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
        scene.cycles.samples = settings['samples']
        scene.cycles.seed = 0
        scene.cycles.use_animated_seed = False
        scene.cycles.use_denoising = False
        scene.render.threads_mode = 'FIXED'
        scene.render.threads = 1
        scene.render.resolution_x = scene.render.resolution_y = settings['size']
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = 'PNG'
        scene.render.image_settings.color_mode = 'RGBA'
        scene.render.image_settings.color_depth = '8'
        scene.render.film_transparent = True
        scene.render.filepath = render_path
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
        scene.view_settings.exposure = 0
        scene.view_settings.gamma = 1
        if source_image is not None:
            image = bpy.data.images.load(str(source_image), check_existing=False)
            image.scale(settings['size'], settings['size'])
            image.save_render(render_path, scene=scene)
        else:
            world = bpy.data.worlds.new('BC Thumbnail World')
            scene.world = world
            world.use_nodes = True
            world.node_tree.nodes['Background'].inputs['Color'].default_value = (.12, .12, .12, 1)
            world.node_tree.nodes['Background'].inputs['Strength'].default_value = .5
            if profile == 'MATERIAL_SPHERE':
                import bmesh
                mesh = bpy.data.meshes.new('BC Thumbnail Sphere')
                owned_meshes.append(mesh)
                bm = bmesh.new()
                try:
                    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1)
                    bm.to_mesh(mesh)
                finally:
                    bm.free()
                for face in mesh.polygons:
                    face.use_smooth = True
                if source_object.active_material is None:
                    raise ValueError('MATERIAL_SPHERE requires a source material')
                mesh.materials.append(source_object.active_material)
                matrix = Matrix.Identity(4)
            else:
                evaluated = source_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
                mesh = bpy.data.meshes.new_from_object(evaluated)
                owned_meshes.append(mesh)
                # Registered geometry is in the asset's local frame. Its saved
                # adapter already contains the chosen orientation and scale;
                # applying the source's world frame too would apply them twice.
                captured = metadata.get('extensions', {}).get('org.buildingcreator.geometry')
                matrix = Matrix.Identity(4) if captured else evaluated.matrix_world.copy()
                transform = metadata.get('adapter_transform')
                if transform:
                    matrix = Matrix.LocRotScale(Vector(transform['position']), Quaternion(transform['rotation_quaternion']), Vector(transform['scale'])) @ matrix
            obj = bpy.data.objects.new('BC Thumbnail Subject', mesh)
            owned_objects.append(obj)
            scene.collection.objects.link(obj)
            obj.matrix_world = matrix
            points = [matrix @ vertex.co for vertex in mesh.vertices]
            if not points:
                raise ValueError('Thumbnail source has no realized vertices')
            minimum = Vector(tuple(min(p[i] for p in points) for i in range(3)))
            maximum = Vector(tuple(max(p[i] for p in points) for i in range(3)))
            center, radius = (minimum + maximum) / 2, max((maximum - minimum).length / 2, .01)
            camera_data = bpy.data.cameras.new('BC Thumbnail Camera')
            owned_cameras.append(camera_data)
            camera = bpy.data.objects.new('BC Thumbnail Camera', camera_data)
            owned_objects.append(camera)
            scene.collection.objects.link(camera)
            scene.camera = camera
            camera_data.clip_start, camera_data.clip_end = max(.0001, radius / 1000), radius * 1000
            if camera_matrix is not None:
                camera.matrix_world = camera_matrix
                for name, value in camera_properties.items():
                    setattr(camera_data, name, value)
            else:
                if profile == 'CUSTOM':
                    target, position = Vector(options['target']), Vector(options['camera_position'])
                else:
                    direction = {'WINDOW_FRONT': (0, -1, 0), 'PROFILE_SIDE': (1, 0, 0),
                                 'PROP_3Q': (1, -1.5, 1), 'MATERIAL_SPHERE': (1, -1.5, .7)}[profile]
                    target, position = center, center + Vector(direction).normalized() * radius * 4
                camera.location = position
                camera.rotation_euler = (target - position).to_track_quat('-Z', 'Y').to_euler()
                camera_data.type, camera_data.ortho_scale = 'ORTHO', radius * 2.4
            for direction, energy in (((-1, -2, 3), 500), ((2, -1, 1), 250), ((0, 2, 2), 350)):
                light_data = bpy.data.lights.new('BC Thumbnail Light', 'AREA')
                owned_lights.append(light_data)
                light_data.energy, light_data.shape, light_data.size = energy * radius * radius, 'DISK', radius * 2
                light = bpy.data.objects.new('BC Thumbnail Light', light_data)
                owned_objects.append(light)
                scene.collection.objects.link(light)
                light.location = center + Vector(direction) * radius
                light.rotation_euler = (center - light.location).to_track_quat('-Z', 'Y').to_euler()
            result = bpy.ops.render.render(write_still=True, scene=scene.name)
            if 'FINISHED' not in result:
                raise RuntimeError('Thumbnail render did not finish')
        rendered = Path(render_path)
        if not _png(rendered):
            raise RuntimeError('Thumbnail renderer produced no valid PNG')
        _remove_volatile_png_metadata(rendered)
        data=Path(render_path).read_bytes()
        manifest=canonical_json({'key':key,'sha256':hashlib.sha256(data).hexdigest()}).encode('utf8')
        if not cache.write(cache_path,key,'thumbnail',data):
            from building_creator.blender import cache_runtime
            cache=cache_runtime.temporary_store()
            cache_dir=cache.path('thumbnail','directory').parent
            cache_path,manifest_path=cache_dir/(key+'.png'),cache_dir/(key+'.json')
            leases.append((cache,cache.pin([cache_path,manifest_path])))
            if not cache.write(cache_path,key,'thumbnail',data):raise OSError('Temporary thumbnail cache unavailable')
            if output_path is None:destination=cache_path
        if not cache.write(manifest_path,key,'thumbnail',manifest):raise OSError('Thumbnail manifest unavailable')
        _atomic_copy(cache_path, destination)
        return destination
    finally:
        if image is not None:
            bpy.data.images.remove(image)
        if scene is not None:
            bpy.data.scenes.remove(scene)
        for obj in owned_objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        for mesh in owned_meshes:
            bpy.data.meshes.remove(mesh)
        for camera in owned_cameras:
            bpy.data.cameras.remove(camera)
        for light in owned_lights:
            bpy.data.lights.remove(light)
        if world is not None:
            bpy.data.worlds.remove(world)
        if os.path.exists(render_path):
            os.unlink(render_path)
