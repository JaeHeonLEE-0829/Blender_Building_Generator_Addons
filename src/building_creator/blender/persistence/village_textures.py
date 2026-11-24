"""Explicit surface image copies outside cache, sharing the owned publication journal."""
from pathlib import Path
from contextlib import contextmanager
import hashlib,os,uuid
import bpy
from building_creator.application.commands import village_textures as transport
from building_creator.blender.persistence.village_resources import Publication as OwnedPublication


def capture(blueprints):
    result={};images=set();seen=set()
    def scan(tree):
        if not tree or tree.as_pointer() in seen:return
        seen.add(tree.as_pointer())
        for node in tree.nodes:
            if node.type=='TEX_IMAGE' and node.image:images.add(node.image)
            if node.type=='GROUP':scan(node.node_tree)
    for obj in bpy.data.objects:
        if obj.get('bc_building_id') in blueprints:
            for slot in obj.material_slots:
                if slot.material:scan(slot.material.node_tree)
    for bp in blueprints.values():
        for reference in transport.references(bp.to_dict()):
            if reference in result:continue
            if reference.replace('/','\\').startswith('\\\\') or reference.startswith(transport.PREFIX):raise ValueError('미해결·네트워크 텍스처는 추측으로 복사하지 않습니다: '+reference)
            path=Path(bpy.path.abspath(reference)).resolve()
            if not path.is_file() or path.stat().st_size>transport.LIMIT:raise ValueError('묶음 텍스처 원본이 없거나16MiB를 초과합니다: '+str(path))
            stamp=path.stat();raw=path.read_bytes()
            if path.stat()!=stamp:raise ValueError('읽는 중 텍스처 원본이 변경됐습니다.')
            # Existing material loader binds the exact observed file revision.
            # A stale native image may still display old pixels after an external
            # file edit; never silently export the new file as those old pixels.
            from building_creator.core.values import digest
            for im in images:
                if im.get('bc_surface_source') and Path(bpy.path.abspath(im.filepath)).resolve()==path:
                    expected={digest([str(path),stamp.st_size,stamp.st_mtime_ns,non_color]) for non_color in (False,True)}
                    if im.get('bc_surface_source') not in expected:raise ValueError('실제 재질과 텍스처 원본 버전이 다릅니다. 변경된 이미지 읽기와 적용을 먼저 수행하세요: '+reference)
            result[reference]=transport.image(raw,path.suffix)
    return result


def prepare(blueprints,owner,resource,*,preset=False,allow_existing=False,allow_unused=False):
    images=transport.validate(resource,blueprints,allow_unused=allow_unused)
    directory=PresetPublication.directory if preset else Publication.directory
    root=Path(bpy.utils.user_resource('CONFIG',path=directory)).resolve()/owner
    from building_creator.blender import cache_runtime
    for store in (cache_runtime.store(),cache_runtime.temporary_store()):
        if root.is_relative_to(store.root.resolve()):raise ValueError('마을 원본 텍스처는 managed 캐시 밖에 저장해야 합니다.')
    bindings={name:{'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in images.items()}
    package={'root':str(root),'resource':resource,'bindings':bindings}
    if preset:package['kind']='BUILDING_PRESET'
    if root.exists():
        if not allow_existing or preset or root.is_symlink() or root.resolve()!=root:raise ValueError('기존 텍스처 원본 폴더는 덮어쓰지 않습니다.')
        package['reuse_existing']=True
        Publication(package).verify()
    return transport.resolve(blueprints,resource,root,allow_unused=allow_unused),package


def bind_guard(environment,owner,package):
    """Bind every copied transport image to its verified local original."""
    from copy import deepcopy
    from building_creator.application.commands.village import SOURCE_RECORD
    record=environment.data['villages'][owner].get('extensions',{}).get(SOURCE_RECORD,{})
    if record.get('texture_guard',{}).get('resource')!=package['resource']:raise ValueError('미지 설계 이미지 묶음이 복구 자원과 다릅니다.')
    binding={'version':'1.0.0','root':package['root'],'bindings':deepcopy(package['bindings'])}
    if 'texture_guard_binding' in record and record['texture_guard_binding']!=binding:raise ValueError('기존 미지 설계 이미지 원본 참조를 덮어쓰지 않습니다.')
    return environment.edited(lambda d:d['villages'][owner]['extensions'][SOURCE_RECORD].__setitem__('texture_guard_binding',binding))


def verify_guard(owner,record):
    guard=record.get('texture_guard');binding=record.get('texture_guard_binding')
    if guard is None:return
    if not isinstance(binding,dict) or set(binding)!={'version','root','bindings'} or binding['version']!='1.0.0':raise ValueError('미지 설계 이미지의 원본 참조가 없습니다. 명시적인 재연결이 필요합니다: '+owner)
    if not isinstance(guard,dict) or set(guard)!={'version','resource'} or guard['version']!='1.0.0':raise ValueError('미지 설계 이미지 보존 기록 형식이 다릅니다: '+owner)
    resource=guard['resource'];images=transport.validate(resource,{},allow_unused=True)
    rows={name:{'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in images.items()}
    if rows!=binding['bindings']:raise ValueError('미지 설계 이미지 원본의 내용 참조가 다릅니다: '+owner)
    Publication({'root':binding['root'],'bindings':rows,'resource':resource,'reuse_existing':True}).verify()


def reconnect_guard(environment,owner,directory):
    from building_creator.application.commands.village import SOURCE_RECORD
    village=environment.data['villages'].get(owner)
    if not village or village.get('locked') or village.get('detached'):raise ValueError('편집 가능한 마을을 명시적으로 선택하세요: '+owner)
    record=village.get('extensions',{}).get(SOURCE_RECORD,{})
    if not isinstance(record,dict) or 'texture_guard_binding' in record:raise ValueError('이미 연결됐거나 지원하지 않는 원본 보존 기록입니다: '+owner)
    guard=record.get('texture_guard')
    if not isinstance(guard,dict) or set(guard)!={'version','resource'} or guard['version']!='1.0.0':raise ValueError('연결할 미지 설계 이미지 보존 기록이 없습니다: '+owner)
    resource=guard['resource'];images=transport.validate(resource,{},allow_unused=True)
    rows={name:{'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in images.items()}
    root=Path(directory)
    if not directory or root.is_symlink() or root.resolve()!=root.absolute():raise ValueError('실제 이미지 원본 폴더를 명시적으로 선택하세요.')
    package={'root':str(root),'resource':resource,'bindings':rows,'reuse_existing':True}
    Publication(package).verify()
    return bind_guard(environment,owner,package)


class Publication(OwnedPublication):
    directory='building_creator/village_textures'
    def publish(self):
        if self.package.get('reuse_existing'):
            if Path(self.package['root']).is_symlink() or Path(self.package['root']).resolve()!=self.root:raise ValueError('연결된 텍스처 원본 폴더는 자동으로 재사용하지 않습니다.')
            self.verify();return
        if self.root.exists():raise FileExistsError('기존 마을 텍스처 폴더는 덮어쓰지 않습니다.')
        missing=[];p=self.root
        while not p.exists():missing.append(p);p=p.parent
        for path in reversed(missing):path.mkdir(exist_ok=False);self.created_dirs.append(path)
        for item in self.package['resource']['images']:
            raw=transport.decode(item);path=self.root/item['name'];self.write(path,raw)
            from building_creator.blender.resource_ownership import created
            im=None
            try:
                im=created('images',bpy.data.images.load(str(path),check_existing=False));count=len(im.pixels)
                if im.source!='FILE' or not count or not im.has_data or min(im.size)<=0:raise ValueError('묶음 텍스처의 실제 이미지를 읽을 수 없습니다.')
            finally:
                if im is not None:bpy.data.images.remove(im)
        self.verify()
    def verify(self):
        if self.package.get('reuse_existing') and (Path(self.package['root']).is_symlink() or Path(self.package['root']).resolve()!=self.root):raise ValueError('재사용 이미지 폴더가 변경됐습니다.')
        for name,binding in self.package['bindings'].items():
            if not transport.NAME.fullmatch(name):raise ValueError('묶음 텍스처 경로가 잘못됐습니다.')
            p=self.root/name
            if not p.is_file() or (self.package.get('reuse_existing') and p.is_symlink()) or p.resolve().parent!=self.root or p.stat().st_size!=binding['size'] or hashlib.sha256(p.read_bytes()).hexdigest()!=binding['sha256']:raise ValueError('묶음 텍스처 원본이 변경/누락됐습니다. 추측으로 대체하지 않습니다: '+name)


class PresetPublication(Publication):
    directory='building_creator/preset_textures'
    def __init__(self,package):
        self.package=package;self.rows=[];self.root=Path(package['root']).resolve();self.created_dirs=[]
        base=Path(bpy.utils.user_resource('CONFIG',path=self.directory)).resolve()
        if package.get('kind')!='BUILDING_PRESET' or self.root.parent!=base:raise ValueError('건물 프리셋 이미지는 지정된 새 원본 폴더에만 저장합니다.')
        from building_creator.core.values import validate_id
        validate_id(self.root.name,'ptx')


@contextmanager
def thumbnail_inputs(blueprints,resource,*,allow_unused=False):
    """Factory-only derived copies, never published as user original resources.

    A short private config child avoids nested cache initialization/MAX_PATH.
    The same inode/content journal protects concurrently changed scratch files.
    """
    if not bpy.app.background or not os.environ.get('BLENDER_USER_CONFIG'):raise ValueError('텍스처 썸네일 입력은 분리된 백그라운드 작업에서만 복사합니다.')
    base=Path(os.environ['BLENDER_USER_CONFIG']).resolve()
    if base!=Path(bpy.utils.user_resource('CONFIG')).resolve():raise ValueError('썸네일 전용 설정 폴더가 다릅니다.')
    images=transport.validate(resource,blueprints,allow_unused=allow_unused);root=base/('i'+uuid.uuid4().hex[:8])
    class FactoryPublication(Publication):
        def __init__(self):
            self.root=root;self.rows=[];self.created_dirs=[]
            self.package={'resource':resource,'bindings':{k:{'size':len(v),'sha256':hashlib.sha256(v).hexdigest()} for k,v in images.items()}}
    publication=FactoryPublication()
    try:
        publication.publish();yield transport.resolve(blueprints,resource,root,allow_unused=allow_unused);publication.verify()
    finally:publication.rollback()
