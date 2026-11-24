"""Owned display-only native PNGs; SceneLook/output remain authoritative."""
from pathlib import Path
import hashlib,tempfile,time
import bpy
from building_creator.blender import compositor_output
from building_creator.application.services.compositor_files import receipt


def _state(image):
    from building_creator.blender.material_resources import _state as native_state
    from building_creator.blender.adapters.restoration import value
    return {'name':image.name_full,'state':native_state(image),'custom':value(dict(image.items())),
            'space':image.colorspace_settings.name,'size':list(image.size)}


def exact(record):
    try:
        image=record['image']
        return not image.is_dirty and not image.use_fake_user and not getattr(image,'animation_data',None) and _state(image)==record['state'] and image.packed_file is not None and hashlib.sha256(bytes(image.packed_file.data)).hexdigest()==record['sha256']
    except (ReferenceError,ValueError,TypeError):return False


def prepare(result):
    # This is the native sRGB output encoded by save_render, not a new look.
    # Other display encodings must be validated explicitly before preview.
    if result.display_settings.display_device!='sRGB':raise ValueError('PNG 색 미리보기는 현재 검증된 sRGB 출력에서 지원합니다. 원본 출력 장치는 변경하지 않습니다.')
    image=bpy.data.images.get('Render Result')
    if image is None:raise ValueError('현재 독립 결과를 먼저 렌더하세요.')
    root=Path(tempfile.mkdtemp(prefix='bc-output-color-view-'));path=root/'display.png';allocated=None;owned=None
    wall=time.perf_counter();cpu=time.process_time();fmt=result.render.image_settings
    keys=('media_type','file_format','color_mode','color_depth','compression');before={key:getattr(fmt,key) for key in keys}
    try:
        try:
            fmt.media_type='IMAGE';fmt.file_format='PNG';fmt.color_mode='RGBA';fmt.color_depth='16';fmt.compression=0
            if path.exists():raise ValueError('기존 미리보기 파일을 덮어쓰지 않습니다.')
            image.save_render(str(path),scene=result)
        finally:
            for key,value in before.items():setattr(fmt,key,value)
        owned=receipt(path);data=path.read_bytes()
        if data[:8]!=b'\x89PNG\r\n\x1a\n' or data[24:26]!=bytes((16,6)):raise ValueError('실제 출력 색 PNG16 RGBA가 필요합니다.')
        from building_creator.blender.resource_ownership import created
        allocated=created('images',bpy.data.images.load(str(path),check_existing=False));allocated.use_half_precision=False
        allocated.use_view_as_render=False;allocated.colorspace_settings.name='sRGB';allocated.alpha_mode='STRAIGHT';allocated.use_fake_user=False
        size=list(allocated.size)
        if size!=[result.render.resolution_x,result.render.resolution_y] or not allocated.has_data:raise ValueError('색 미리보기의 실제 출력 크기가 다릅니다.')
        allocated.pack()
        if not allocated.packed_file or hashlib.sha256(bytes(allocated.packed_file.data)).hexdigest()!=owned['sha256']:raise ValueError('색 미리보기 packed 바이트가 native PNG와 다릅니다.')
        record={'image':allocated,'state':_state(allocated),'sha256':owned['sha256'],'output_colors':compositor_output.color_settings(result),
                'wall_seconds':time.perf_counter()-wall,'cpu_seconds':time.process_time()-cpu,'payload_bytes':owned['bytes'],'additional_3D_renders':0,'retained_root':''}
        if not exact(record):raise ValueError('새 출력 색 이미지의 실제 설정·바이트가 다릅니다.')
        return record
    except BaseException as exc:
        if allocated is not None and not allocated.users:bpy.data.images.remove(allocated)
        if isinstance(exc,Exception):raise ValueError(str(exc)+' · 색 미리보기 진단: '+str(root)) from exc
        raise
    finally:
        # Never recursively delete a folder, changed file or unknown partial.
        if owned is not None and path.is_file() and not path.is_symlink() and receipt(path)==owned:path.unlink()
        try:root.rmdir()
        except OSError:
            if 'record' in locals():record['retained_root']=str(root)


def release(entry):
    record=entry.get('display')
    if not record:return
    image=record['image']
    try:
        if not exact(record):
            source=entry['source'];index=1
            while 'bc_compositor_recovered_display_'+str(index) in source:index+=1
            source['bc_compositor_recovered_display_'+str(index)]=image
        else:index=None
        if image.is_dirty:
            # FILE.pack may retain the previous encoded PNG. Back up the real
            # edited float32 pixels as well as the original ID/custom data;
            # never overwrite its original file or discard painted values.
            from array import array
            from building_creator.blender.material_resources import _image_from_pixels
            from building_creator.blender.resource_ownership import ResourceOwner,scope
            pixels=array('f',[0])*len(image.pixels);image.pixels.foreach_get(pixels);width,height=image.size
            owner=ResourceOwner()
            try:
                # This backup stores raw RGBA values, not another sRGB color
                # interpretation. The original ID above retains its color and
                # alpha metadata. Avoid gamma/premultiplication conversion.
                with scope(owner):backup=_image_from_pixels(pixels,width=width,height=height,color_space='Non-Color',alpha_mode='CHANNEL_PACKED',float_buffer=True,source_kind='GENERATED',half_precision=False)
                actual=array('f',[0])*len(backup.pixels);backup.pixels.foreach_get(actual)
                if actual.tobytes()!=pixels.tobytes():raise ValueError('수정한 미리보기 픽셀의 복구 복사본이 다릅니다.')
                source['bc_compositor_recovered_display_pixels_'+str(index)]=backup
            except BaseException:
                owned=[v for v in bpy.data.images if owner.owns('images',v) and not v.users]
                if owned:bpy.data.batch_remove(owned)
                raise
            return
        users=bpy.data.user_map(subset={image}).get(image,set())
        if image.users>int(image.use_extra_user) or users:return
        if exact(record):bpy.data.images.remove(image)
        # Non-pixel edits already have a recovery reference above, including
        # unknown properties/ID links even while another window still uses it.
    except ReferenceError:return
