"""Verified, packed, immutable linear plates for the SceneLook compositor.

Image names never identify inputs. The document's stable image ID and encoded
content digest bind the actual Image. Unpublished allocations can be discarded
without removing any existing/user Image.
"""
from pathlib import Path
import hashlib
import bpy

from building_creator.core.values import new_id
from building_creator.blender.adapters.execution import main_thread
from building_creator.blender.resource_ownership import created


def packed_bytes(image):
    files=list(image.packed_files)
    if len(files)!=1:raise ValueError('합성 입력은 검증된 단일 packed 이미지여야 합니다: '+image.get('bc_compositor_image_id','?'))
    return bytes(files[0].packed_file.data)


def _interpretation(image):
    return {'source':image.source,'type':image.type,'alpha_mode':image.alpha_mode,
            'space':image.colorspace_settings.name,'half':image.use_half_precision}


def _properties(image):
    from building_creator.blender.adapters.restoration import value
    return value({k:v for k,v in image.items() if k!='bc_compositor_properties'})


def load(path,*,expected_sha256,size,image_id=None):
    main_thread();path=Path(path).resolve();data=path.read_bytes()
    if path.suffix.lower()!='.exr' or hashlib.sha256(data).hexdigest()!=expected_sha256:
        raise ValueError('분리 렌더의 실제 EXR 바이트가 변경됐습니다.')
    from building_creator.core.compositor_plates import header
    if header(data)['size']!=size:raise ValueError('인코딩된 실제 EXR 영역이 기록과 다릅니다.')
    image=created('images',bpy.data.images.load(str(path),check_existing=False))
    try:
        # Native pack() preserves multilayer metadata. The data= overload
        # reinitializes it as a flat placeholder in Blender5.2. Verify the
        # packed bytes below so a file change cannot be silently adopted.
        image.pack();image.alpha_mode='PREMUL';image.use_half_precision=False
        # Trigger the lazy native EXR header decode before inspecting .type.
        # is_float/size cause a flat placeholder to become MULTILAYER.
        floating=image.is_float;native_size=list(image.size);kind=image.type
        if image.source!='FILE' or kind not in ('IMAGE','MULTILAYER') or kind!='MULTILAYER' and not floating:
            raise ValueError('실제 선형 부동소수점 EXR 입력이 필요합니다: '+str((image.source,image.type,image.is_float,list(image.size))))
        if image.colorspace_settings.name not in ('Linear Rec.709','Linear ACEScg','Linear ACES'):
            raise ValueError('이 EXR의 실제 선형 색 공간은 아직 지원하지 않습니다: '+image.colorspace_settings.name)
        # A multilayer Image exposes no .pixels/.size until a native pass is
        # evaluated. Its worker receipt carries the decoded render domain;
        # actual layer/socket existence is checked again at every binding.
        if image.type!='MULTILAYER' and list(image.size)!=size:raise ValueError('실제 합성 입력 해상도가 기록과 다릅니다.')
        image['bc_compositor_image_id']=image_id or new_id('cimg');image['bc_compositor_bytes']=expected_sha256
        image['bc_compositor_size']=size
        # Keep a native absolute label for the packed payload. Save As remaps
        # relative paths even when their bytes are packed, invalidating an
        # otherwise unchanged exact observation. No file is written here.
        image.filepath=str(path.parent/'BuildingCreatorPacked'/(image['bc_compositor_image_id']+'.exr'))
        from building_creator.core.values import canonical_json
        image['bc_compositor_interpretation']=canonical_json(_interpretation(image))
        image['bc_compositor_properties']=canonical_json(_properties(image))
        verify(image,{'image_id':image['bc_compositor_image_id'],'sha256':expected_sha256,'size':size})
        return image
    except BaseException:
        if image.users==0:bpy.data.images.remove(image)
        raise


def verify(image,reference):
    main_thread()
    from building_creator.core.values import canonical_json
    if image is None or image.get('bc_compositor_image_id')!=reference['image_id'] or image.get('bc_locked') or image.get('bc_detached'):
        raise ValueError('합성 입력의 ID·잠금·분리 참조가 변경됐습니다: '+reference['image_id'])
    # Decode lazy packed metadata first, including immediately after reopening.
    _=image.is_float;_=list(image.size)
    if image.is_dirty or image.get('bc_compositor_interpretation')!=canonical_json(_interpretation(image)) or image.get('bc_compositor_properties')!=canonical_json(_properties(image)):
        raise ValueError('합성 입력의 픽셀·색·알파 설정이 직접 수정됐습니다: '+reference['image_id'])
    if list(image.get('bc_compositor_size',[]))!=reference['size'] or image.get('bc_compositor_bytes')!=reference['sha256'] or hashlib.sha256(packed_bytes(image)).hexdigest()!=reference['sha256']:
        raise ValueError('합성 입력의 실제 packed 바이트·해상도가 기록과 다릅니다: '+reference['image_id'])


def resolve(reference):
    candidates=[im for im in bpy.data.images if im.get('bc_compositor_image_id')==reference['image_id']]
    if len(candidates)!=1:raise ValueError('합성 입력 ID가 누락·중복됐습니다: '+reference['image_id'])
    verify(candidates[0],reference);return candidates[0]


def socket(tree,reference,*,image=None):
    """Bind a declared exact pass, with no nearest-layer/name guessing."""
    image=resolve(reference) if image is None else image;verify(image,reference)
    node=tree.nodes.new('CompositorNodeImage');node.image=image
    try:
        layer=reference.get('layer')
        if layer is not None:
            if image.type!='MULTILAYER':raise ValueError('다중 패스 입력이 필요한 참조입니다.')
            node.layer=layer
            if node.layer!=layer:raise ValueError('분리 렌더의 명시적 레이어가 끊어졌습니다: '+layer)
        channel=reference.get('channel','Image')
        matches=[s for s in node.outputs if s.identifier==channel and not s.is_unavailable]
        if len(matches)!=1:raise ValueError('합성 입력의 실제 패스가 없습니다: '+reference['image_id']+' / '+channel)
        node['bc_compositor_image_id']=reference['image_id'];return matches[0]
    except BaseException:tree.nodes.remove(node);raise
