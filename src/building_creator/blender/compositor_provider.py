"""Explicit installed-provider adapter for private final-frame preparation."""
from pathlib import Path
import hashlib,sys
import bpy
from building_creator.blender.observation import semantic_values

MODULE='bl_ext.user_default.my_anime_vfx'
PROFILE='bc_prepared_output_defaults'
PROFILE_TAG='bc_provider_profile_id'


def profile_references(tree):
    """Explicit native defaults only; names never identify a transported ID."""
    if not (tree.get('bc_prepared_tail_id') or tree.get(PROFILE_TAG)):return []
    found=[]
    def visit(value,path):
        if isinstance(value,bpy.types.ID):
            if not isinstance(value,bpy.types.NodeTree):raise ValueError('출력 기본 설정의 지원하지 않는 실제 ID: '+path)
            found.append((path,value));return
        if hasattr(value,'to_dict'):value=value.to_dict()
        if hasattr(value,'to_list'):value=value.to_list()
        if isinstance(value,dict):
            for key,item in value.items():visit(item,path+'/'+__import__('json').dumps(key))
        elif isinstance(value,(tuple,list)):
            for index,item in enumerate(value):visit(item,path+'/'+str(index))
    visit(tree.get(PROFILE,{}),'defaults');return found


def restore_settings(group,record):
    """Write owned RNA storage without dispatching provider update callbacks.

    Native CollectionProperty storage needs add()/clear(); an IDProperty list
    of dictionaries looks similar but is not the registered RNA collection.
    Unknown fields remain exact raw properties, including native ID bindings.
    """
    from building_creator.blender.adapters.restoration import value
    record=value(record)
    for key in list(group.keys()):del group[key]
    for key,item in record.items():
        prop=group.bl_rna.properties.get(key)
        if prop and prop.type=='COLLECTION':
            if not isinstance(item,list):raise ValueError('제공자 설정 목록의 원래 자료형이 다릅니다: '+key)
            collection=getattr(group,key);collection.clear()
            for row in item:
                if not isinstance(row,dict):raise ValueError('제공자 설정 목록 항목이 다릅니다: '+key)
                restore_settings(collection.add(),row)
        elif prop and prop.type=='POINTER' and isinstance(item,dict):
            child=getattr(group,key)
            if isinstance(child,bpy.types.PropertyGroup):restore_settings(child,item)
            elif child is not None or item:raise ValueError('제공자 ID 포인터의 불명확한 원시 저장소를 대체하지 않습니다: '+key)
            # Blender5.2 represents a null RNA ID pointer with its own empty
            # native group. Reading it above initializes the correct storage;
            # replacing that group with a Python dict destroys its RNA type.
        else:group[key]=item


def profile_verify(tree,reference):
    from building_creator.core.values import digest
    from building_creator.blender.compositor_resource import tree_facts,_native_references
    from building_creator.blender.compositor_prepared import groups
    if tree is None or tree.get(PROFILE_TAG)!=reference['tree_id'] or tree.get('bc_locked') or tree.get('bc_detached') or digest(tree_facts(tree))!=reference['sha256']:raise ValueError('제공자 출력 기본 설정의 실제 내용·ID가 변경됐습니다.')
    for path,item in _native_references(tree).items():
        if not isinstance(item,bpy.types.NodeTree):raise ValueError('출력 기본 설정에 미지원3D/이미지 참조가 있습니다: '+path)
    if any(g.animation_data for g in groups(tree)):raise ValueError('애니메이션 출력 기본 설정은 고정하지 않습니다.')


def prepare_defaults(module,tree_id):
    """Only the private preparation child may initialize provider defaults.

    Its source snapshot has already been written. The user process never runs
    the provider's global migration/initialization to create an output Scene.
    """
    from building_creator.core.values import digest
    from building_creator.blender.compositor_resource import tree_facts,_bind_native_references
    template=bpy.data.scenes.new('Private output defaults');bpy.context.window.scene=template
    module._vfx_load_post(None);settings=template.anime_vfx_settings
    # Provider load/render callbacks lazily read many optional RNA pointers.
    # Materialize those defaults in this private new Scene before stamping.
    # Doing this on a user source or in an observer would be a mutation bug.
    seen=set()
    def initialize_pointers(group):
        token=group.as_pointer()
        if token in seen:return
        seen.add(token)
        for prop in group.bl_rna.properties:
            if prop.identifier in ('rna_type','id_data'):continue
            if prop.type=='POINTER':
                child=getattr(group,prop.identifier)
                if isinstance(child,bpy.types.PropertyGroup):initialize_pointers(child)
            elif prop.type=='COLLECTION':
                for child in getattr(group,prop.identifier):
                    if isinstance(child,bpy.types.PropertyGroup):initialize_pointers(child)
    initialize_pointers(settings)
    memo={}
    def copy_tree(tree):
        if tree.as_pointer() in memo:return memo[tree.as_pointer()]
        clone=tree.copy();clone.use_fake_user=False;memo[tree.as_pointer()]=clone
        for node in clone.nodes:
            if getattr(node,'node_tree',None):node.node_tree=copy_tree(node.node_tree)
        return clone
    def copy(value):
        if isinstance(value,bpy.types.ID):
            if not isinstance(value,bpy.types.NodeTree):raise ValueError('출력 기본 설정의 실제 ID를 생략하지 않습니다.')
            return copy_tree(value)
        if hasattr(value,'to_dict'):value=value.to_dict()
        if hasattr(value,'to_list'):value=value.to_list()
        if isinstance(value,dict):return {k:copy(v) for k,v in value.items()}
        if isinstance(value,(list,tuple)):return [copy(v) for v in value]
        return value
    root=bpy.data.node_groups.new('BC provider output defaults','CompositorNodeTree');root.use_fake_user=False
    root[PROFILE]={'version':1,'module':MODULE,'provider_version':list(module.bl_info['version']),'schema':settings.bl_rna.identifier,'settings':copy(dict(settings.items())),
                   'flags':{key:template.get(key,False) for key in ('_vfx_bulk_reset','_updating_vfx_sandbox','_vfx_job_active','_vfx_native_building')}}
    root[PROFILE_TAG]=tree_id;root['bc_compositor_observation_version']=3;_bind_native_references(root,tree_id);reference={'version':1,'tree_id':tree_id,'sha256':digest(tree_facts(root))};profile_verify(root,reference)
    return root,reference


def assigned(owner,name):
    # Blender5.2 stores registered RNA groups separately from ID.items().
    # is_property_set lets observation avoid creating a default group.
    if name not in owner.bl_rna.properties or not owner.is_property_set(name):return None
    return getattr(owner,name)


def code_files(root):
    root=Path(root).resolve();items={}
    for path in sorted(root.rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts or path.suffix not in ('.py','.toml'):continue
        if not path.resolve().is_relative_to(root):raise ValueError('제공자 코드의 외부 경로는 자동 채택하지 않습니다.')
        items[path.relative_to(root).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
    return items


def identify(scene):
    module=sys.modules.get(MODULE);settings=assigned(scene,'anime_vfx_settings')
    if module is None:return None
    version=list(module.bl_info['version'])
    if version!=[2,5,26]:raise ValueError('이 실제 VFX 제공자 버전의 독립 준비 연결을 먼저 검증해야 합니다: '+str(version))
    root=Path(module.__file__).resolve().parent
    return {'module':MODULE,'version':version,'root':str(root),'code_files':code_files(root)}


def verify_code(descriptor):
    if descriptor.get('module')!=MODULE or descriptor.get('version')!=[2,5,26] or code_files(descriptor['root'])!=descriptor['code_files']:raise ValueError('준비 중 제공자의 실제 코드·버전·파일 집합이 변경됐습니다.')


def facts(scene):
    module=sys.modules.get(MODULE);settings=assigned(scene,'anime_vfx_settings')
    if module is None or settings is None or not settings.get('use_glare_compositor',False):return None
    from building_creator.blender.compositor_capture import _pointer,_custom
    # Reading uninitialized RNA PropertyGroup pointers can create IDProperty
    # storage. Observe assigned native data directly. Effective defaults are
    # bound by the explicit installed provider version/code receipt, and every
    # authored setter changes this stored data or the existing native graph.
    objects=[]
    for obj in scene.objects:
        objects.append([_pointer(obj),{name:_custom(dict(value.items())) if (value:=assigned(obj,name)) is not None else {} for name in ('anime_vfx_effect','anime_vfx_glare')}])
    collections=[[_pointer(c),_custom(dict(value.items())) if (value:=assigned(c,'anime_vfx_glare')) is not None else {}] for c in [scene.collection,*scene.collection.children_recursive]]
    return {'module':str(Path(module.__file__).resolve()),'version':list(module.bl_info['version']),'settings':_custom(dict(settings.items())),'objects':objects,'collections':collections,
            'binding':_custom({k:scene.get(k) for k in ('_avfx_selective_group','_avfx_aov_names')})}


def collection_path(scene,selected):
    def visit(collection,path):
        if collection==selected:return path
        for index,child in enumerate(collection.children):
            result=visit(child,path+[index])
            if result is not None:return result
    result=visit(scene.collection,[])
    if result is None:raise ValueError('선택한 VFX 컬렉션의 실제 연결 경로가 없습니다.')
    return result


def collection_at(scene,path):
    if not isinstance(path,list) or any(type(index) is not int or index<0 for index in path):raise ValueError('잘못된 VFX 컬렉션 전송 경로입니다.')
    current=scene.collection
    for index in path:
        if index>=len(current.children):raise ValueError('스냅샷 VFX 컬렉션 연결 경로가 끊어졌습니다.')
        current=current.children[index]
    return current
