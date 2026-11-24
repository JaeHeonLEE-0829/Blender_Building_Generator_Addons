"""Exact opaque coverage bridge in the disposable provider-preparation child.

The provider's foreign-surface volume pass already replaces surfaces by
holdouts, retaining only coverage. Certify coverage=1 on the original instance
graph before supplying that pass with a native opaque closure. The source and
its color/shadow render materials are never replaced. No provider file/flag or
user-process function is edited.
"""
from contextlib import contextmanager
import inspect
import bpy


@contextmanager
def opaque_volume_sources(materials):
    if not bpy.app.background:raise ValueError('불투명 가림 연결은 별도 준비 프로세스에서만 실행합니다.')
    from bl_ext.user_default.my_anime_vfx.core import glare_volume
    from building_creator.blender.compositor_materials import opaque_material,port
    from building_creator.blender.material_resources import capture
    original=glare_volume._shader_copy
    if tuple(inspect.signature(original).parameters)!=('original','entry','keep_volume','mask_only'):
        raise ValueError('제공자 volume-copy 계약이 변경됐습니다. 추측으로 실행하지 않습니다.')
    selected=set(materials);proofs=[]

    def copy(material,entry,keep_volume,mask_only):
        if keep_volume or material not in selected or not material.use_nodes or not any(n.type=='GROUP' for n in material.node_tree.nodes):
            return original(material,entry,keep_volume,mask_only)
        # A linked/unknown alpha, transmission, holdout, refraction or volume
        # is blocked, rather than approximated by an opaque occluder.
        opaque_material(material);before=capture(material)
        proxy=bpy.data.materials.new('Certified private opaque volume occluder')
        entry['materials'].append(proxy);proxy[glare_volume.TAG]=True;proxy.use_nodes=True
        shader=next(n for n in proxy.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        port(shader,'Alpha').default_value=1.;port(shader,'Transmission Weight').default_value=0.
        result=original(proxy,entry,keep_volume,mask_only)
        if capture(material)!=before:raise ValueError('가림 연결 중 원래 배경 재질이 변경됐습니다: '+material.name_full)
        proofs.append({'material_label':material.name_full,'material_resource_sha256':before['sha256'],
                       'surface_coverage':1.,'volume_absent':True,'provider_foreign_surface_only':True,
                       'keep_volume':False,'mask_only':bool(mask_only),'source_material_unchanged':True})
        return result

    glare_volume._shader_copy=copy
    try:yield proofs
    finally:
        if glare_volume._shader_copy is not copy:raise ValueError('준비 중 제공자 가림 함수가 외부에서 변경됐습니다.')
        glare_volume._shader_copy=original
