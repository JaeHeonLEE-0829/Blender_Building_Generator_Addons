"""Opt-in HDRI copies outside managed cache; rollback only exact owned bytes."""
from pathlib import Path
from copy import deepcopy
import base64,hashlib,os
import bpy
from building_creator.application.commands import village_resources as transport
from building_creator.core.lighting_presets import LightingPreset
from building_creator.core.values import canonical_json


def capture(scene,name,*,preset_id=None,preset_name=None):
    from building_creator.blender.adapters.scene_look import load_look,SceneLookAdapter,source_binding
    from building_creator.validation.reconciliation import reconcile
    document=load_look(scene)
    if not document or document.read_only or not document.data.get('active',True):raise ValueError('포함할 확정 조명을 먼저 적용하세요.')
    if reconcile(document.plan(),SceneLookAdapter(scene).bindings(document.building_id)):raise ValueError('직접 수정된 조명을 조용히 묶지 않습니다. 먼저 보존/수락하세요.')
    if preset_id is None:preset=LightingPreset.capture(document,name+' · 조명')
    else:
        from building_creator.core.lighting_presets import FORMAT,VERSION
        preset=LightingPreset({'format':FORMAT,'version':VERSION,'preset_id':preset_id,'name':preset_name if preset_name is not None else name+' · 조명','look':document.data,'extensions':{}})
    light=preset.data['look']['lighting'];item=None
    if light['hdri']:
        source=Path(bpy.path.abspath(light['hdri'])).resolve();suffix=source.suffix.lower()
        if suffix not in ('.exr','.hdr'):raise ValueError('휴대 가능한 마을 HDRI는EXR/HDR만 지원합니다.')
        actual=source_binding(str(source));bound=light.get('hdri_source')
        if not bound or any(actual[k]!=bound.get(k) for k in ('size','sha256')):raise ValueError('포함할 HDRI 원본이 변경됐습니다. 명시적으로 다시 선택하세요.')
        if actual['size']>transport.LIMIT:raise ValueError('마을 묶음 HDRI는64MiB 이하만 지원합니다.')
        raw=source.read_bytes()
        if len(raw)!=actual['size'] or hashlib.sha256(raw).hexdigest()!=actual['sha256']:raise ValueError('읽는 중 HDRI가 변경됐습니다.')
        light['hdri']='environment'+suffix;item={'name':light['hdri'],**{k:actual[k] for k in ('size','sha256')},'base64':base64.b64encode(raw).decode('ascii')}
    resource={'version':'1.0.0','preset':preset.data,'hdri':item};transport.lighting(resource);return resource


def prepare(environment,owner,resources,*,allow_existing=False):
    transport.validate(resources);resource=deepcopy(resources['lighting']);preset,_=transport.lighting(resource)
    root=Path(bpy.utils.user_resource('CONFIG',path='building_creator/village_resources')).resolve()/owner
    from building_creator.blender import cache_runtime
    for store in (cache_runtime.store(),cache_runtime.temporary_store()):
        if root.is_relative_to(store.root.resolve()):raise ValueError('마을 원본 조명 자원은 managed 캐시 밖에 저장해야 합니다.')
    target=root/'preset.json';raw=preset.dumps().encode('utf8');binding={'version':'1.0.0','path':str(target),'sha256':hashlib.sha256(raw).hexdigest(),'preset_hash':preset.hash}
    package={'root':str(root),'resource':resource,'binding':binding}
    if root.exists():
        if not allow_existing or root.is_symlink() or root.resolve()!=root:raise ValueError('기존 마을 자원 폴더는 덮어쓰지 않습니다: '+str(root))
        package['reuse_existing']=True
        Publication(package).verify()
    def bind(d):
        extensions=d['villages'][owner].setdefault('extensions',{})
        if transport.KEY in extensions:raise ValueError('기존 묶음 조명 참조를 조용히 덮어쓰지 않습니다.')
        extensions[transport.KEY]=binding
    return environment.edited(bind),package


def verify(binding):
    from building_creator.blender.persistence import lighting_presets
    if not isinstance(binding,dict) or binding.get('version')!='1.0.0':raise ValueError('지원하지 않는 묶음 조명 참조입니다.')
    if binding['path'].replace('/','\\').startswith('\\\\'):raise ValueError('네트워크 묶음 자원은 자동 접근하지 않습니다.')
    path=Path(binding['path'])
    if not path.is_file() or path.stat().st_size>lighting_presets.LIMIT or hashlib.sha256(path.read_bytes()).hexdigest()!=binding['sha256']:raise ValueError('묶음 조명 원본이 변경/누락됐습니다. 추측으로 대체하지 않습니다.')
    preset=lighting_presets.read(path)
    if preset.hash!=binding['preset_hash']:raise ValueError('묶음 조명 프리셋 내용이 다릅니다.')
    lighting_presets.resolve_hdri(preset,path);return path


class Publication:
    directory='building_creator/village_resources'
    def __init__(self,package):
        self.package=package;self.rows=[];self.root=Path(package['root']).resolve();self.created_dirs=[]
        base=Path(bpy.utils.user_resource('CONFIG',path=self.directory)).resolve()
        if self.root.parent!=base:raise ValueError('마을 조명 자원은 지정된 새 원본 폴더에만 저장합니다.')
        from building_creator.core.values import validate_id
        validate_id(self.root.name,'vlg')
    def publish(self):
        preset,hdri=transport.lighting(self.package['resource'])
        if self.package.get('reuse_existing'):
            self.verify();return
        if self.root.exists():raise FileExistsError('기존 마을 조명 폴더는 덮어쓰지 않습니다: '+str(self.root))
        missing=[];p=self.root
        while not p.exists():missing.append(p);p=p.parent
        for path in reversed(missing):
            path.mkdir(exist_ok=False);self.created_dirs.append(path)
        if hdri is not None:self.write(self.root/self.package['resource']['hdri']['name'],hdri)
        self.write(self.root/'preset.json',preset.dumps().encode('utf8'));self.verify()
        if hdri is not None:
            from building_creator.blender.resource_ownership import created
            image=None
            try:
                image=created('images',bpy.data.images.load(str(self.root/self.package['resource']['hdri']['name']),check_existing=False))
                count=len(image.pixels)  # Native file images load pixels lazily.
                if image.source!='FILE' or not count or not image.has_data or min(image.size)<=0:raise ValueError('묶음 HDRI의 실제 이미지를 읽을 수 없습니다.')
            finally:
                if image is not None:bpy.data.images.remove(image)
            self.verify()
    def write(self,path,raw):
        if path.parent!=self.root:raise ValueError('마을 자원 폴더 밖 쓰기를 차단했습니다.')
        row={'path':path,'identity':None,'hash':hashlib.sha256()};self.rows.append(row)
        with path.open('xb',buffering=0) as f:
            row['identity']=os.fstat(f.fileno()).st_ino;offset=0
            while offset<len(raw):
                n=f.write(raw[offset:offset+1024**2])
                if not n:raise OSError('마을 조명 자원의 부분 쓰기 실패')
                row['hash'].update(raw[offset:offset+n]);offset+=n
            os.fsync(f.fileno())
    def verify(self):
        if self.package.get('reuse_existing') and (Path(self.package['root']).is_symlink() or Path(self.package['root']).resolve()!=self.root):raise ValueError('재사용 조명 폴더가 변경됐습니다.')
        if self.package.get('reuse_existing'):
            names=['preset.json']+([self.package['resource']['hdri']['name']] if self.package['resource']['hdri'] else [])
            if any((self.root/name).is_symlink() or (self.root/name).resolve().parent!=self.root for name in names):raise ValueError('연결된 조명 원본 파일은 자동으로 재사용하지 않습니다.')
        return verify(self.package['binding'])
    def rollback(self):
        for row in reversed(self.rows):
            p=row['path']
            try:
                if row['identity'] is not None and p.stat().st_ino==row['identity'] and hashlib.sha256(p.read_bytes()).hexdigest()==row['hash'].hexdigest():p.unlink()
            except OSError:pass
        for path in reversed(self.created_dirs):
            try:path.rmdir()
            except OSError:pass  # Changed/new user files stay, never recursive cleanup.
