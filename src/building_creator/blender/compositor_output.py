"""Derived compositor-only Scene lifecycle, owned by the existing SceneLook."""
import bpy
from building_creator.blender.observation import semantic_values
from building_creator.blender.resource_ownership import created

KEY='bc_compositor_result_scene'
COLOR='bc_captured_output_color'


def color_settings(scene,*,version=None):
    """Capture native authoring parameters, never set derived whitepoint RGB.

    Blender converts that eyedropper coordinate to temperature/tint. Applying
    all three setters repeats the conversion and changes the authored values.
    """
    view=semantic_values(scene.view_settings);view.pop('white_balance_whitepoint',None)
    result={'version':1,'display':semantic_values(scene.display_settings),'view':view,'sequencer':{'name':scene.sequencer_colorspace_settings.name}}
    if version==1:
        if view['use_curve_mapping']:raise ValueError('이전 출력 기록에는 활성 커브의 native 대응이 없습니다.')
        return result
    if version not in (None,2):raise ValueError('새 출력 색 관리 형식은 읽기 전용입니다.')
    if scene.view_settings.curve_mapping is not None:
        from building_creator.blender.compositor_color_curves import capture
        result.update(version=2,curves=capture(scene.view_settings.curve_mapping))
    return result


def write_colors(scene,record):
    from building_creator.blender.adapters.restoration import value
    record=value(record);schema=color_settings(scene);version=record.get('version');keys={'version','display','view','sequencer'}|({'curves'} if version==2 else set())
    if version not in (1,2) or set(record)!=keys or any(not isinstance(record.get(key),dict) or set(record[key])!=set(schema[key]) for key in ('display','view','sequencer')):raise ValueError('출력 색 관리의 미지 자료형/필드를 생략하지 않습니다.')
    if version==1 and record['view'].get('use_curve_mapping'):raise ValueError('이전 출력 기록에는 활성 커브의 native 대응이 없습니다.')
    if version==2:
        from building_creator.blender.compositor_color_curves import validate
        validate(record['curves'])
    for name,attribute in (('display','display_settings'),('view','view_settings'),('sequencer','sequencer_colorspace_settings')):
        values=record[name];target=getattr(scene,attribute)
        # Set the device and transform before the transform-specific look.
        for key in ('display_device','view_transform','look'):
            if key in values:setattr(target,key,values[key])
        for key,item in values.items():
            if key not in ('display_device','view_transform','look'):setattr(target,key,item)
    if version==2:
        from building_creator.blender.compositor_color_curves import restore
        # The derived Scene is owned. Never initialize or write a source curve.
        active=scene.view_settings.use_curve_mapping
        if scene.view_settings.curve_mapping is None:scene.view_settings.use_curve_mapping=True
        restore(scene.view_settings.curve_mapping,record['curves']);scene.view_settings.use_curve_mapping=active
    if color_settings(scene,version=version)!=record:raise ValueError('출력 색 관리의 실제 native 파라미터가 캡처와 다릅니다.')


def verify_colors(scene,record):
    from building_creator.blender.adapters.restoration import value
    record=value(record)
    if color_settings(scene,version=record.get('version'))!=record:raise ValueError('캡처한 출력 색 관리·시퀀서 색공간의 직접 수정을 먼저 보존하세요: '+str(scene.get('bc_compositor_result_id','?')))


def target(source):
    result=source.get(KEY)
    if result is None:return source
    if not isinstance(result,bpy.types.Scene) or result==source:raise ValueError('합성 결과 장면의 실제 참조가 잘못됐습니다.')
    return result


def facts(scene,resolver,*,version=1):
    from building_creator.blender.compositor_capture import _custom
    def values(value):
        if isinstance(value,bpy.types.ID):return resolver(value)
        if hasattr(value,'to_dict'):value=value.to_dict()
        if hasattr(value,'to_list'):value=value.to_list()
        if isinstance(value,dict):return {k:values(v) for k,v in value.items()}
        if isinstance(value,(list,tuple)):return [values(v) for v in value]
        return value
    from building_creator.blender.compositor_provider import assigned
    provider=assigned(scene,'anime_vfx_settings')
    if version not in (1,2,3,4):raise ValueError('새 출력 장면 관찰 형식은 읽기 전용입니다.')
    collection_settings=semantic_values(scene.collection)
    # Native master Collections change this internal lifecycle bit on reload.
    # All authored visibility, provider values and unknown fields stay observed.
    if version>=2:collection_settings.pop('is_runtime_data',None)
    # Merely registering a diagnostic connector is not an edit to this result.
    # Raw ID properties and the actual provider remain observed separately.
    settings=semantic_values(scene,assigned_runtime=version>=3)
    result={'settings':settings,'render':semantic_values(scene.render),'format':semantic_values(scene.render.image_settings),'provider_settings':values(dict(provider.items())) if provider is not None else {},
            'display':semantic_values(scene.display_settings),'view':semantic_values(scene.view_settings),'sequencer':semantic_values(scene.sequencer_colorspace_settings),
            'custom':values(dict(scene.items())),'world':resolver(scene.world) if scene.world else None,'camera':resolver(scene.camera) if scene.camera else None,
            'objects':[resolver(obj) for obj in scene.objects],'collection_settings':collection_settings,'children':[resolver(c) for c in scene.collection.children],
            'layers':[[layer.name,semantic_values(layer)] for layer in scene.view_layers]}
    if version>=4:
        from building_creator.blender.compositor_color_curves import capture
        result['view_curve']=capture(scene.view_settings.curve_mapping)
    return result


def protect(source,result,root,owner,scene_id,*,retained_roots=()):
    if result==source or result.get('bc_compositor_result_id')!=scene_id or result.get('bc_compositor_source_scene')!=source or result.get('bc_scene_look_id')!=owner or result.get('bc_locked') or result.get('bc_detached'):
        raise ValueError('합성 결과 장면의 ID·소유권·잠금·분리가 변경됐습니다.')
    if result.camera or result.world or result.objects or result.collection.children:raise ValueError('결과 장면에 추가한 카메라·World·3D 자원을 먼저 보존하세요.')
    from building_creator.blender.compositor_provider import assigned
    provider=assigned(result,'anime_vfx_settings')
    if provider is not None and provider.get('use_glare_compositor',False):raise ValueError('결과 장면에서 활성화한 다른 VFX 합성 소유자를 먼저 보존하세요.')
    users=bpy.data.user_map(subset={result,root})
    from building_creator.blender.compositor_viewer import authorized_users
    if users.get(result,set())-{source,root,*retained_roots,*authorized_users(result)} or users.get(root,set())-{result}:raise ValueError('결과 장면/노드의 다른 사용자 연결을 먼저 보존하세요.')


def apply_defaults(scene,defaults):
    from building_creator.blender.compositor_provider import PROFILE,MODULE
    profile=defaults.get(PROFILE) if defaults is not None else None
    import sys
    if profile is None:
        if MODULE in sys.modules:raise ValueError('제공자의 저장 가능한 출력 기본 설정을 먼저 별도 준비하세요.')
        return
    module=sys.modules.get(MODULE)
    if module is None or list(module.bl_info['version'])!=list(profile['provider_version']) or profile['module']!=MODULE:raise ValueError('출력 기본 설정 제공자의 실제 설치 버전이 다릅니다.')
    props=scene.anime_vfx_settings
    if props.bl_rna.identifier!=profile['schema'] or props.get('use_glare_compositor',False):raise ValueError('출력 기본 설정 형식/합성 소유자가 충돌합니다.')
    from building_creator.blender.compositor_provider import restore_settings
    restore_settings(props,profile['settings'])
    for key,item in profile['flags'].items():scene[key]=item


def create(source,owner,capture,*,defaults=None):
    result=created('scenes',bpy.data.scenes.new('BC captured composition'));result.use_fake_user=False
    try:
        apply_defaults(result,defaults)
        result['bc_compositor_result_id']=capture['output_scene_id'];result['bc_compositor_source_scene']=source;result['bc_scene_look_id']=owner
        result.render.engine=capture['engine'];result.render.use_compositing=True;result.render.use_sequencer=False;result.render.compositor_precision='FULL';result.use_nodes=True
        result.render.resolution_x=capture['size'][0];result.render.resolution_y=capture['size'][1];result.render.resolution_percentage=100;result.frame_current=capture['frame'];result.frame_subframe=capture['subframe']
        _timeline(result,capture,source)
        write_colors(result,defaults.get(COLOR) if defaults is not None and COLOR in defaults else color_settings(source))
        result.view_layers[0].update();return result
    except BaseException:bpy.data.scenes.remove(result);raise


def writable_result(resource,result,defaults):
    """Curve allocation cannot be undone on a Scene (readonly RNA pointer).

    Retain the old derived Scene and copy it inside the transaction instead.
    Rollback restores its exact identity/curve allocation, including None.
    The copy also preserves every existing field/provider/unknown property.
    """
    # Retain all old result settings, not only curve allocation. A direct user
    # edit during preview must never be overwritten by restoration writes.
    for layer in result.view_layers:layer.update()
    copied=created('scenes',result.copy());copied.use_fake_user=False;resource.created_scenes.append(copied)
    # Scene.new, file loading and native Undo give Scenes this lifecycle user.
    # Scene.copy omits it. Establish the native state before stamping facts;
    # keep observing it strictly rather than masking the post-Redo change.
    copied.use_extra_user=True
    for layer in copied.view_layers:layer.update()
    resource.scene[KEY]=copied;return copied


def state(scene):
    from building_creator.blender.compositor_provider import assigned
    from building_creator.blender.adapters.restoration import value
    props=assigned(scene,'anime_vfx_settings')
    return {'engine':scene.render.engine,'x':scene.render.resolution_x,'y':scene.render.resolution_y,'percentage':scene.render.resolution_percentage,'frame':scene.frame_current,'subframe':scene.frame_subframe,'timeline':{'start':scene.frame_start,'end':scene.frame_end,'step':scene.frame_step,'fps':scene.render.fps,'fps_base':scene.render.fps_base},'provider':value(dict(props.items())) if props is not None else None,'colors':color_settings(scene)}


def configure(scene,capture,*,defaults=None):
    apply_defaults(scene,defaults)
    if defaults is not None and COLOR in defaults:write_colors(scene,defaults[COLOR])
    scene.render.engine=capture['engine'];scene.render.resolution_x=capture['size'][0];scene.render.resolution_y=capture['size'][1];scene.render.resolution_percentage=100;scene.frame_current=capture['frame'];scene.frame_subframe=capture['subframe']
    _timeline(scene,capture,scene.get('bc_compositor_source_scene') or scene)


def restore_state(scene,value):
    scene.render.engine=value['engine'];scene.render.resolution_x=value['x'];scene.render.resolution_y=value['y'];scene.render.resolution_percentage=value['percentage'];scene.frame_current=value['frame'];scene.frame_subframe=value['subframe']
    if value.get('timeline'):
        v=value['timeline'];scene.frame_end=max(v['start'],v['end']);scene.frame_start=v['start'];scene.frame_end=v['end'];scene.frame_step=v['step'];scene.render.fps=v['fps'];scene.render.fps_base=v['fps_base']
    if value.get('colors') is not None:write_colors(scene,value['colors'])
    if value.get('provider') is not None:
        from building_creator.blender.compositor_provider import restore_settings
        restore_settings(scene.anime_vfx_settings,value['provider'])


def _timeline(scene,capture,source):
    # A fixed prepared pipeline is one frame. Native Ctrl-F12 must never
    # silently repeat that image over a multi-frame range; use explicit export.
    frame=capture['frame'];scene.frame_end=max(scene.frame_end,frame);scene.frame_start=frame;scene.frame_end=frame;scene.frame_step=1
    rate=capture.get('frame_rate',{'fps':source.render.fps,'fps_base':source.render.fps_base});scene.render.fps=rate['fps'];scene.render.fps_base=rate['fps_base']


def remove_unreferenced(scene):
    # Scene IDs have a native extra user even with an empty user_map. It is
    # not an authored link. Never clear counts or unlink another user's data.
    if scene.use_fake_user or any(w.scene==scene for w in bpy.context.window_manager.windows) or bpy.data.user_map(subset={scene}).get(scene):return False
    if scene.users>int(scene.use_extra_user):return False
    bpy.data.scenes.remove(scene);return True
