"""Cached catalog metadata/previews. No disk scans, hashing or generation on motion."""
import json
import hashlib
from pathlib import Path
import bpy
from building_creator.blender.adapters.city import load_city,source_collection
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.blender.persistence import presets
from building_creator.core.city import footprint

_cache={}
_icons=None
_strings={}
_overlaps={}


def invalidate():
    _cache.clear(); _overlaps.clear()


def clear():
    global _icons
    invalidate(); _strings.clear()
    if _icons is not None:
        import bpy.utils.previews
        bpy.utils.previews.remove(_icons); _icons=None


def thumbnail_path(bp):
    root=Path(bpy.utils.user_resource('CONFIG',path='building_creator/city_thumbnails',create=True))
    return root/(bp.hash+'.png')


def missing_references(bp):
    from building_creator.blender.adapters.assets import registry
    result=[]
    p=bp.to_dict()['parameters']
    for key in ('color','roughness','normal','height'):
        value=p.get('material.texture_'+key+'_image')
        if value and not Path(bpy.path.abspath(value)).is_file():
            result.append('Texture: '+value)
    assets=registry()
    for value in bp.to_dict()['asset_bindings'].values():
        aid=value.get('asset_id'); version=value.get('asset_version',value.get('version'))
        if aid:
            matches=[a.to_dict() for a in assets.all() if a.to_dict()['asset_id']==aid and
                     (not version or a.to_dict()['version']==version)]
            if not matches:
                result.append('Asset: '+aid); continue
            asset=matches[-1]
            if asset.get('extensions',{}).get('org.buildingcreator.geometry'):
                continue
            source=asset.get('source',{}); kind=source.get('kind')
            if kind=='EXTERNAL_BLEND':
                from building_creator.sdk import runtime_packs
                root=runtime_packs.source_root_for(asset['asset_id'],asset['version'])
                if root is None or not (Path(root)/source.get('locator','')).is_file():
                    result.append('Asset file: '+source.get('locator',''))
            elif kind in ('OBJECT','GEOMETRY_NODES','COLLECTION','MATERIAL'):
                from building_creator.blender.adapters.asset_sources import _name
                data={'OBJECT':bpy.data.objects,'GEOMETRY_NODES':bpy.data.objects,
                      'COLLECTION':bpy.data.collections,'MATERIAL':bpy.data.materials}[kind]
                if data.get(_name(source)) is None: result.append('Asset source: '+_name(source))
    return result


def overlapping_placements(scene):
    from building_creator.core.city import collisions
    city=load_city(scene)
    if city is None or city.read_only: return []
    metadata=entries(scene); shapes={k:v['shape'] for k,v in metadata.items() if v.get('design_id')}
    token=(scene.as_pointer(),city.hash,tuple((k,v.get('hash')) for k,v in metadata.items()))
    if token not in _overlaps:
        found=set()
        for pid,p in city.data['placements'].items():
            if collisions(p,shapes[p['design_id']],city.data['placements'],shapes,exclude=pid): found.add(pid)
        _overlaps.clear(); _overlaps[token]=sorted(found)
    return _overlaps[token]


def entries(scene,refresh=False):
    key=scene.as_pointer()
    if not refresh and key in _cache:
        return _cache[key]
    result={}
    city=load_city(scene)
    if city and not city.read_only:
        for did,d in city.data['designs'].items():
            bp=load_blueprint(did)
            if bp is None:
                result[did]={'key':did,'name':d['name'],'type':'MISSING','missing':['Blueprint missing'],
                             'ready':False,'design_id':did,'shape':footprint({}),'thumbnail':None}
                continue
            missing=missing_references(bp)
            try:
                ready=source_collection(did) is not None
                if not ready: missing.append('Design source collection missing')
            except ValueError as exc:
                ready=False; missing.append(str(exc))
            result[did]={'key':did,'name':d['name'],'type':bp.to_dict()['parameters'].get('building.type',''),
                'missing':missing,'ready':ready,'design_id':did,
                'shape':footprint(bp.to_dict()['parameters']),'thumbnail':thumbnail_path(bp),'hash':bp.hash}
    from building_creator.application.commands.designs import validate_preset
    for path in sorted(presets.directory().glob('*.json')):
        key='preset:'+path.name
        try:
            value=presets.read(path); bp=validate_preset(value)
            result[key]={'key':key,'name':value['name'],'type':bp.to_dict()['parameters'].get('building.type',''),
                         'missing':missing_references(bp),'ready':False,'path':str(path),
                         'shape':footprint(bp.to_dict()['parameters']),'thumbnail':path.with_suffix('.png')}
            if city and not city.read_only:
                reusable=next((did for did,d in city.data['designs'].items()
                    if d.get('preset_key')==key and d.get('preset_hash')==value['blueprint_hash']
                    and result.get(did,{}).get('hash')==d.get('prepared_hash') and result[did]['ready']),None)
                if reusable:
                    result[key].update(ready=True,design_id=reusable,thumbnail=result[reusable]['thumbnail'])
        except (OSError,ValueError,KeyError,TypeError) as exc:
            result[key]={'key':key,'name':path.stem,'type':'INVALID','missing':[str(exc)],'ready':False,
                         'shape':footprint({}),'thumbnail':None}
    _cache[scene.as_pointer()]=result
    return result


def enum_items(settings,context):
    global _icons
    if context is None:
        return []
    import bpy.utils.previews
    if _icons is None: _icons=bpy.utils.previews.new()
    result=[]
    for key,item in entries(context.scene).items():
        icon=0; path=item.get('thumbnail')
        if path and Path(path).is_file():
            cache_key=str(path)
            if cache_key not in _icons:
                _icons.load(cache_key,cache_key,'IMAGE')
            icon=_icons[cache_key].icon_id
        number=int.from_bytes(hashlib.sha256(key.encode()).digest()[:4],'big')&0x7fffffff
        label=item['name']+(' ⚠' if item['missing'] else '')
        entry=(key,label,item['type']+' · '+('User library' if key.startswith('preset:') else 'Project'),icon,number)
        _strings[entry]=entry; result.append(_strings[entry])
    if not result:
        entry=('NONE','건물을 목록에 추가하세요 / Add a building','',0,0)
        _strings[entry]=entry; result.append(entry)
    return result


def render_thumbnail(design_id):
    """Small workbench render of shared source objects, without baking/evaluation copies."""
    from mathutils import Vector
    from building_creator.blender.adapters.thumbnails import _remove_volatile_png_metadata
    bp=load_blueprint(design_id); path=thumbnail_path(bp)
    if path.is_file(): return path
    collection=source_collection(design_id)
    scene=bpy.data.scenes.new('BC City thumbnail')
    camera_data=None; objects=[]
    try:
        scene.collection.children.link(collection)
        try: scene.render.engine='BLENDER_WORKBENCH'
        except TypeError as exc: raise ValueError('Workbench thumbnail renderer unavailable') from exc
        scene.render.resolution_x=scene.render.resolution_y=192
        scene.render.resolution_percentage=100
        scene.render.image_settings.file_format='PNG'
        scene.render.film_transparent=True
        scene.display.shading.light='STUDIO'; scene.display.shading.color_type='MATERIAL'
        scene.display.shading.show_shadows=True; scene.display.shading.show_cavity=True
        shape=footprint(bp.to_dict()['parameters'])
        center=Vector((0,0,shape['height']/2))
        radius=max(shape['width'],shape['depth'],shape['height'])
        camera_data=bpy.data.cameras.new('City thumbnail camera')
        camera=bpy.data.objects.new('City thumbnail camera',camera_data); objects.append(camera)
        scene.collection.objects.link(camera); scene.camera=camera
        camera.location=center+Vector((1,-1.4,1))*radius*2
        camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
        camera_data.type='ORTHO'; camera_data.ortho_scale=radius*1.65
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        _remove_volatile_png_metadata(path)
        return path
    finally:
        bpy.data.scenes.remove(scene)
        for obj in objects: bpy.data.objects.remove(obj,do_unlink=True)
        if camera_data: bpy.data.cameras.remove(camera_data)
