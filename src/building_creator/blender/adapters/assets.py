"""Non-destructive source capture and persisted immutable asset metadata."""
import bpy
from copy import deepcopy
from building_creator.assets import AssetRegistry,RegistrationDraft
from building_creator.core.values import new_id,stable_id,digest,Transform,canonical_json
from building_creator.blender.adapters.execution import main_thread


def registry():
    result=AssetRegistry()
    import json
    for text in bpy.data.texts:
        if text.get('bc_role')=='asset':
            result.register(json.loads(text.as_string()),owner='user')
    from building_creator.application.services.extensions import asset_providers
    return asset_providers(result)


def source_snapshots(assets):
    """Capture copied realization inputs on main thread before pure planning jobs."""
    steps=source_snapshot_steps(assets)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def source_snapshot_steps(assets):
    """Yield between native source captures; a single Blender read is indivisible."""
    main_thread()
    from building_creator.sdk import runtime_packs
    result={}
    for asset in assets.all():
        document=asset.to_dict()
        if document.get('extensions',{}).get('org.buildingcreator.geometry'):
            continue
        key=(document['asset_id'],document['version'])
        try:
            from building_creator.blender.adapters.asset_sources import geometry_from_source
            from building_creator.application.commands.material_resources import CAPABILITY
            result[key]=geometry_from_source(document,root=runtime_packs.source_root_for(*key),
                include_materials=CAPABILITY in document.get('compatibility',{}).get('required_capabilities',[]))
        except (ValueError,RuntimeError,OSError) as exc:
            result[key]={'error':str(exc)}
        yield len(result)
    return result


def prepare_asset(obj,semantic,asset_type='STATIC_ASSET',anchors=(),ports=(),clearances=(),thumbnail=False,
                  compatibility=None,lod=None,asset_id=None,version='1.0.0',thumbnail_profile='PROP_3Q',include_materials=False,*,_new_asset_id=None):
    """Read-only capture/validation; no registry Text or thumbnail publication."""
    main_thread()
    if obj is None or obj.type!='MESH':
        raise ValueError('Select a mesh source for asset registration')
    aid=asset_id or _new_asset_id or new_id('ast')
    from building_creator.core.values import validate_id
    validate_id(aid,'ast')
    existing=registry()
    if _new_asset_id and any(a.project('asset_id')['asset_id']==aid for a in existing.all()):
        raise ValueError('The inspected new asset ID is already registered; make a new preview')
    if asset_id:
        from building_creator.sdk.extensions import version_key
        versions=[a.to_dict()['version'] for a in existing.all() if a.to_dict()['asset_id']==asset_id]
        if not versions or version_key(version)<=max(map(version_key,versions)):
            raise ValueError('Asset updates require an existing ID and a newer immutable version')
    from building_creator.blender.adapters.asset_sources import geometry_from_source
    geometry=geometry_from_source({'source':{'kind':'OBJECT','datablock_name':obj.name}},include_materials=include_materials)
    from building_creator.application.commands.material_resources import geometry_resources,ASSET_KEY,required_capabilities
    geometry,resources,_=geometry_resources({},geometry)
    compatibility=deepcopy(compatibility) if compatibility is not None else {k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')}
    if include_materials:
        for capability in sorted(required_capabilities(resources.values())):
            if capability not in compatibility['required_capabilities']:compatibility['required_capabilities'].append(capability)
    sha=digest(geometry)
    document={'asset_schema_version':'1.0.0','asset_id':aid,'version':version,'type':asset_type,
              'semantic':semantic,'display_name':obj.name,'content_hash':sha,
              'source':{'kind':'DECLARATIVE','locator':'asset://'+aid},
              'adapter_transform':Transform(rotation_quaternion=tuple(obj.matrix_local.to_quaternion()),scale=tuple(obj.scale),space='ASSET').to_dict(),
              'anchors':list(anchors) or [{'anchor_id':stable_id('anc',aid,'origin'),'role':'ORIGIN','transform':Transform(space='ASSET').to_dict()}],
              'ports':list(ports),'clearance':list(clearances),
              'compatibility':compatibility,
              'lod':lod if lod is not None else {'LOD0':'asset://'+aid},'thumbnail':{'mode':'AUTO_STUDIO','path':'cache://'+sha,
              'profile':thumbnail_profile,'version':1,'content_hash':None},
              'extensions':{'org.buildingcreator.geometry':geometry}}
    if resources:document['extensions'][ASSET_KEY]=resources
    return RegistrationDraft(document).validate()


def publish_asset(asset,obj,*,thumbnail=False):
    """Publish an already validated immutable Asset using the existing registry."""
    main_thread()
    document=asset.to_dict();aid=document['asset_id']
    asset=registry().register(asset,owner='user')
    if thumbnail:
        from building_creator.blender.adapters.thumbnails import render_thumbnail
        render_thumbnail(obj,asset.to_dict())
    text=bpy.data.texts.new('BC asset')
    try:
        text['bc_role']='asset';text['bc_asset_id']=aid;text.write(canonical_json(asset.to_dict()))
    except BaseException:
        bpy.data.texts.remove(text);raise
    return asset


def capture_asset(obj,semantic,asset_type='STATIC_ASSET',anchors=(),ports=(),clearances=(),thumbnail=False,
                  compatibility=None,lod=None,asset_id=None,version='1.0.0',thumbnail_profile='PROP_3Q',include_materials=False):
    asset=prepare_asset(obj,semantic,asset_type,anchors,ports,clearances,compatibility=compatibility,lod=lod,asset_id=asset_id,version=version,thumbnail_profile=thumbnail_profile,include_materials=include_materials)
    return publish_asset(asset,obj,thumbnail=thumbnail)
