"""Immutable prepared compositor tails: native graph/image resources only.

This is a derived input to SceneLook, not a second scene authority. The original
provider prepares its final state privately; the live source is never frozen by
disabling callbacks or changing a provider's internal task/preview flags.
"""
from pathlib import Path
import hashlib,json
import bpy
from building_creator.core.values import canonical_json,digest,stable_id
from building_creator.blender import compositor_inputs
from building_creator.blender.compositor_resource import tree_facts,_bind_native_references,_native_references,REFERENCES,REFERENCE_PATHS

TAG='bc_prepared_tail_id'
PORT='bc_prepared_main_image'
INPUTS='bc_prepared_inputs'
IMAGE_OWNER='bc_prepared_image_owner'


def allowed_references(root):
    for path,item in _native_references(root).items():
        if isinstance(item,bpy.types.NodeTree) and ('/"bc_prepared_output_defaults"/' in path or path.startswith('defaults/')):continue
        if isinstance(item,bpy.types.NodeTree) and path.endswith('/rna/node_tree') and item.bl_idname=='CompositorNodeTree':continue
        if isinstance(item,bpy.types.Image) and path.endswith('/rna/image'):continue
        raise ValueError('준비 꼬리의 미지 ID 확장 참조를 생략하지 않습니다. 명시적 대응이 필요합니다: '+path)


def groups(root):
    result=[];seen=set()
    def visit(tree):
        if tree.as_pointer() in seen:return
        seen.add(tree.as_pointer());result.append(tree)
        for node in tree.nodes:
            if getattr(node,'node_tree',None):visit(node.node_tree)
        from building_creator.blender.compositor_provider import profile_references
        for _,group in profile_references(tree):visit(group)
    visit(root);return result


def verify(root,reference):
    if root is None or root.get(TAG)!=reference['tree_id'] or root.get('bc_locked') or root.get('bc_detached') or root.get('bc_look_realized')!=reference['sha256'] or digest(tree_facts(root))!=reference['sha256']:
        raise ValueError('준비된 합성 원본의 ID·노드·곡선·이미지·잠금·분리가 변경됐습니다: '+reference['tree_id'])
    allowed_references(root)
    if any(n.bl_idname=='CompositorNodeRLayers' for tree in groups(root) for n in tree.nodes):raise ValueError('고정된 꼬리에 실시간 Render Layers가 남았습니다.')
    if root.get(INPUTS)!=canonical_json(reference['inputs']):raise ValueError('준비 꼬리의 실제 보조 입력 목록이 변경됐습니다.')
    from building_creator.blender.compositor_provider import PROFILE
    if reference['version']==2 and PROFILE not in root:raise ValueError('준비된 제공자 출력 기본 설정이 없습니다.')
    if reference['version']==3:
        from building_creator.blender.compositor_output import COLOR
        if COLOR not in root:raise ValueError('캡처한 출력 색 관리 파라미터가 없습니다.')
    for item in reference['inputs'].values():compositor_inputs.resolve(item)
    if not any(n.get(PORT) for n in root.nodes):raise ValueError('준비된 꼬리의 주 Image 삽입 지점이 없습니다.')


def freeze(scene,source,refs,auxiliary,*,tree_id,output_defaults=None,output_color=None):
    """Copy the actual final-state tail, replacing all declared render inputs."""
    from building_creator.blender.compositor_tail import sources
    temporary=None
    if source is None:
        temporary=bpy.data.node_groups.new('Unprocessed captured source','CompositorNodeTree');temporary.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');node=temporary.nodes.new('CompositorNodeRLayers');node.scene=scene;node.layer=refs['FULL']['layer'];output=temporary.nodes.new('NodeGroupOutput');temporary.links.new(node.outputs['Image'],output.inputs['Image']);source=temporary
    selected=sources(scene,tree=source,enabled=True);memo={};stack=set()
    def copy(tree):
        if tree.as_pointer() in stack:raise ValueError('순환 합성 꼬리는 고정할 수 없습니다.')
        if tree.as_pointer() in memo:return memo[tree.as_pointer()]
        from building_creator.blender.compositor_provider import PROFILE,PROFILE_TAG
        from building_creator.blender.compositor_output import COLOR
        if any(k in tree for k in (TAG,REFERENCES,REFERENCE_PATHS,PROFILE,PROFILE_TAG,COLOR)):raise ValueError('사용자 합성과 준비 자원의 관리 키가 겹칩니다.')
        stack.add(tree.as_pointer());new=tree.copy();new.use_fake_user=False;memo[tree.as_pointer()]=new
        for node in new.nodes:
            if PORT in node:raise ValueError('사용자 노드와 준비 자원의 입력 키가 겹칩니다.')
            if getattr(node,'node_tree',None):node.node_tree=copy(node.node_tree)
        stack.remove(tree.as_pointer());return new
    extra={};primary=0;copied_images={}
    try:
        root=copy(source)
        for tree in memo.values():
            for node in list(tree.nodes):
                if node.bl_idname!='CompositorNodeRLayers':continue
                links=[link for socket in node.outputs for link in socket.links]
                if node.mute and links:raise ValueError('음소거 Render Layers의 우회 의미는 제공자 검증이 필요합니다.')
                if node.scene not in (None,scene):
                    matches=[s for s in selected if s['scene']==node.scene and s['layer'].name==node.layer]
                    if not matches:raise ValueError('대응하지 않은 보조 Render Layers 입력입니다.')
                    path=matches[0]['node_path'];matches=[a for a in auxiliary if a['node_path']==path]
                    if len(matches)!=1:raise ValueError('보조 Render Layers 캡처가 누락·중복됐습니다.')
                    channels=matches[0]['inputs']
                else:
                    if node.layer!=refs['FULL'].get('layer'):raise ValueError('주 Render Layers의 레이어가 다릅니다.')
                    channels={s.identifier:{**refs['FULL'],'channel':'Combined' if s.identifier=='Image' else s.identifier,'alpha':'PREMULTIPLIED' if s.identifier=='Image' else 'DATA'} for s in node.outputs if s.is_linked}
                # Preserve opaque node extensions in the replacement's explicit
                # transport record instead of dropping authored ID properties.
                opaque=dict(node.items())
                for socket in node.outputs:
                    outgoing=list(socket.links)
                    if not outgoing:continue
                    ref=channels[socket.identifier];output=compositor_inputs.socket(tree,ref)
                    output.node['bc_prepared_original_properties']=opaque
                    if node.scene in (None,scene) and socket.identifier=='Image':
                        if tree!=root:raise ValueError('중첩된 주 Image 삽입은 명시적 제공자 검증이 필요합니다.')
                        output.node[PORT]=True;primary+=1
                    elif node.scene not in (None,scene):extra[stable_id('ctport',tree_id,canonical_json(path),socket.identifier)]=ref
                    for link in outgoing:tree.links.new(output,link.to_socket)
                tree.nodes.remove(node)
        for tree in memo.values():
            for node in tree.nodes:
                image=getattr(node,'image',None)
                if image is None or image.get('bc_compositor_image_id'):continue
                if IMAGE_OWNER in image:raise ValueError('사용자 이미지와 준비 자원의 소유 키가 겹칩니다.')
                if image.as_pointer() not in copied_images:
                    value=image.copy();value.use_fake_user=False;value[IMAGE_OWNER]=tree_id;copied_images[image.as_pointer()]=value
                node.image=copied_images[image.as_pointer()]
        if not primary:raise ValueError('준비된 원본의 주 Image 연결이 없습니다.')
        if output_defaults is not None:
            from building_creator.blender.compositor_provider import PROFILE
            if PROFILE in root:raise ValueError('원본 합성 확장과 출력 기본 설정의 관리 키가 겹칩니다.')
            root[PROFILE]=output_defaults
        if output_color is not None:
            from building_creator.blender.compositor_output import COLOR
            root[COLOR]=output_color
        root[TAG]=tree_id;allowed_references(root)
        root[INPUTS]=canonical_json(extra);root['bc_compositor_observation_version']=3;_bind_native_references(root,tree_id);stamp=digest(tree_facts(root));root['bc_look_realized']=stamp
        reference={'version':3 if output_color is not None else 2 if output_defaults is not None else 1,'tree_id':tree_id,'sha256':stamp,'inputs':extra};verify(root,reference)
        if temporary:bpy.data.node_groups.remove(temporary)
        return root,reference
    except BaseException:
        release(list(memo.values()))
        for image in copied_images.values():
            if not image.users:bpy.data.images.remove(image)
        if temporary:bpy.data.node_groups.remove(temporary)
        raise


def release(items):
    """Only explicit derived copies; never remove an original or a used ID."""
    pending=list(items)
    while pending:
        removable=[item for item in pending if item.users==0]
        if not removable:break
        for item in removable:bpy.data.node_groups.remove(item)
        pending=[item for item in pending if item not in removable]


def export(root,reference,path,*,inputs=(),_verify=verify):
    _verify(root,reference);path=Path(path)
    if path.exists():raise ValueError('기존 준비 꼬리 전송 파일을 덮어쓰지 않습니다.')
    trees=groups(root);images={n.image for tree in trees for n in tree.nodes if getattr(n,'image',None)}|set(inputs)
    bpy.data.libraries.write(str(path),set(trees)|images,path_remap='ABSOLUTE',fake_user=False,compress=True)
    _verify(root,reference);data=path.read_bytes();return {'file':path.name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'group':root.name_full,'groups':[g.name_full for g in trees],'images':[i.name_full for i in sorted(images,key=lambda i:i.name_full)],'reference':reference}


def _append_library(path,returned,names,previous):
    # Blender retains an extra-user Library even after a local append. Its
    # association must come from an explicitly returned ID's native weak
    # library receipt, including its original ID code/name, not a global diff.
    path=path.resolve();associated=False
    for item,name in zip(returned,names):
        weak=item.library_weak_reference
        code='NT' if isinstance(item,bpy.types.NodeTree) else 'IM'
        if item.library is not None:return None
        if weak and Path(weak.filepath).resolve()==path and weak.id_name==code+name:associated=True
    if not associated:return None
    matches=[lib for lib in bpy.data.libraries if (lib.as_pointer(),lib.session_uid) not in previous and Path(lib.filepath).resolve()==path]
    if len(matches)!=1:return None
    lib=matches[0];return lib.as_pointer(),lib.session_uid


def _release_append_library(identity):
    if identity is None:return
    actual=[lib for lib in bpy.data.libraries if (lib.as_pointer(),lib.session_uid)==identity]
    if len(actual)!=1:return
    lib=actual[0]
    if lib.use_fake_user or lib.users!=int(lib.use_extra_user) or bpy.data.user_map(subset={lib}).get(lib):return
    # Local appended data remains; this removes only the exact, unreferenced
    # native bookkeeping ID. No source file or pre-existing Library is removed.
    bpy.data.libraries.remove(lib)


def load(path,transport,*,_verify=verify,_tag=TAG):
    """Append only a checksum-bound prepared input; register exact allocations."""
    from building_creator.blender.resource_ownership import created
    path=Path(path);data=path.read_bytes()
    if len(data)!=transport['bytes'] or hashlib.sha256(data).hexdigest()!=transport['sha256']:raise ValueError('준비 꼬리의 전송 바이트가 변경됐습니다.')
    reference=transport['reference'];existing=[g for g in bpy.data.node_groups if g.get(_tag)==reference['tree_id'] and (_tag!=TAG or g.get('bc_look_realized')==reference['sha256'])]
    if len(existing)>1:raise ValueError('준비 꼬리의 ID·내용 참조가 중복됐습니다.')
    if existing:_verify(existing[0],reference);return existing[0],[],[]
    # Returned append IDs are the allocation receipt. This registry only
    # prevents adopting a pre-existing ID; no global before/after difference
    # grants ownership of another callback's allocation.
    previous={(item.as_pointer(),item.session_uid) for collection in (bpy.data.node_groups,bpy.data.images) for item in collection};trees=[];images=[]
    previous_libraries={(item.as_pointer(),item.session_uid) for item in bpy.data.libraries};library=None
    try:
        with bpy.data.libraries.load(str(path),link=False) as (source,target):
            if any(getattr(source,key) for key in dir(source) if not key.startswith('_') and key not in ('node_groups','images','version')):raise ValueError('준비 꼬리 전송에3D/다른 자원이 있습니다. 할당 전에 차단합니다.')
            if set(source.node_groups)!=set(transport['groups']) or set(source.images)!=set(transport['images']) or transport['group'] not in transport['groups']:raise ValueError('준비 꼬리 전송의 실제 ID 목록이 다릅니다.')
            target.node_groups=list(transport['groups']);target.images=list(transport['images'])
        returned=[*target.node_groups,*target.images]
        trees=[item for item in target.node_groups if item is not None and (item.as_pointer(),item.session_uid) not in previous];images=[item for item in target.images if item is not None and (item.as_pointer(),item.session_uid) not in previous]
        if any(item is None or (item.as_pointer(),item.session_uid) in previous for item in returned):raise ValueError('기존/누락 ID를 새 준비 자원으로 채택하지 않습니다.')
        library=_append_library(path,returned,[*transport['groups'],*transport['images']],previous_libraries)
        for item in trees:created('node_groups',item)
        for item in images:created('images',item)
        root=trees[transport['groups'].index(transport['group'])];_verify(root,reference);return root,trees,images
    except BaseException:
        release(trees)
        for image in images:
            if not image.users:bpy.data.images.remove(image)
        raise
    finally:_release_append_library(library)
