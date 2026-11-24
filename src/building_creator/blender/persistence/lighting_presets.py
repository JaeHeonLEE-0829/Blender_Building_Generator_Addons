"""New lighting-library entries only; existing presets and HDRIs are read-only."""
from pathlib import Path
import hashlib,os
import bpy
from building_creator.core.lighting_presets import LightingPreset
from building_creator.blender.adapters.scene_look import source_binding
from building_creator.core.values import canonical_json

LIMIT=1024*1024

def directory():return Path(bpy.utils.user_resource('CONFIG',path='building_creator/lighting_presets',create=True))

def read(path):
    path=Path(path)
    if path.stat().st_size>LIMIT:raise ValueError('조명 프리셋 JSON이1MiB를 넘습니다. HDRI는 별도 자원으로 저장하세요.')
    return LightingPreset.loads(path.read_text(encoding='utf-8'))

def resolve_hdri(preset,path):
    if preset.read_only:raise ValueError('새 조명 프리셋은 읽기 전용입니다.')
    light=preset.data['look']['lighting'];uri=light['hdri']
    if not uri:return ''
    if uri.replace('/','\\').startswith('\\\\'):raise ValueError('네트워크 HDRI 참조는 자동 접근하지 않습니다. 로컬 복사본을 명시적으로 선택하세요.')
    value=Path(uri);root=Path(path).resolve().parent
    if value.is_absolute():target=value.resolve()
    else:
        if '..' in value.parts:raise ValueError('프리셋 자원의 상위 경로 참조를 차단했습니다.')
        target=(root/value).resolve()
        if not target.is_relative_to(root):raise ValueError('프리셋 밖으로 벗어난 자원 링크입니다.')
    actual=source_binding(str(target));bound=light.get('hdri_source')
    if not bound or any(actual[k]!=bound.get(k) for k in ('sha256','size')):raise ValueError('HDRI 원본의 누락/내용 변경을 자동 대체하지 않습니다: '+str(target))
    return str(target)

def save(document,name,*,copy_hdri=False,root=None):
    """Explicit save creates a unique bundle. Rollback removes exact own bytes.

    No existing JSON/cover/source is replaced, moved, adopted or cleaned. A
    concurrently changed newly-created file is preserved instead of deleted.
    """
    preset=LightingPreset.capture(document,name);target_root=(Path(root) if root is not None else directory()).resolve()
    from building_creator.blender import cache_runtime
    # User source libraries must not become managed derived-cache contents.
    for store in (cache_runtime.store(),cache_runtime.temporary_store()):
        if target_root.is_relative_to(store.root.resolve()):raise ValueError('원본 조명 프리셋은 managed 캐시 안에 저장하지 않습니다.')
    target_root.mkdir(parents=True,exist_ok=True)
    bundle=target_root/preset.data['preset_id'];bundle.mkdir(exist_ok=False);owned=[]
    def write_new(path,chunks):
        path=path.resolve()
        if not path.is_relative_to(bundle):raise ValueError('새 프리셋 폴더 밖 쓰기를 차단했습니다.')
        h=hashlib.sha256();row={'path':path,'identity':None,'hash':h};owned.append(row)
        with path.open('xb',buffering=0) as f:
            row['identity']=os.fstat(f.fileno()).st_ino
            for chunk in chunks:
                offset=0
                while offset<len(chunk):
                    n=f.write(chunk[offset:])
                    if not n:raise OSError('조명 자원의 부분 쓰기 실패')
                    h.update(chunk[offset:offset+n]);offset+=n
            os.fsync(f.fileno())
        return h.hexdigest()
    try:
        light=preset.data['look']['lighting'];uri=light['hdri']
        if uri:
            source=Path(bpy.path.abspath(uri)).resolve();actual=source_binding(str(source));bound=light.get('hdri_source')
            if bound and any(actual[k]!=bound.get(k) for k in ('sha256','size')):raise ValueError('적용된 HDRI 원본이 변경됐습니다. 명시적으로 다시 선택하세요.')
            if copy_hdri:
                destination=bundle/('environment'+source.suffix.lower())
                with source.open('rb') as f:copied=write_new(destination,iter(lambda:f.read(1024*1024),b''))
                if copied!=actual['sha256']:raise ValueError('복사 중 HDRI 내용이 바뀌었습니다. 원본은 유지했습니다.')
                light['hdri']=destination.name
            else:light['hdri']=str(source)
            light['hdri_source']=dict(bound or actual)
            preset.data['look']['version']='1.1.0';light.setdefault('sun_enabled',True)
        preset=LightingPreset(preset.data);content=preset.dumps().encode('utf8')
        if len(content)>LIMIT:raise ValueError('조명 프리셋이1MiB를 넘습니다.')
        path=bundle/'preset.json';write_new(path,[content]);return path
    except BaseException:
        for row in reversed(owned):
            path=row['path']
            if not path.is_relative_to(bundle):continue
            try:
                if row['identity'] is not None and path.stat().st_ino==row['identity'] and hashlib.sha256(path.read_bytes()).hexdigest()==row['hash'].hexdigest():path.unlink()
            except OSError:pass
        try:bundle.rmdir()
        except OSError:pass
        raise

def entries():
    """Timer-side metadata only; full resource byte verification is on use."""
    from building_creator.blender import thumbnail_jobs
    result={};root=directory().resolve()
    for path in sorted(root.glob('*/preset.json')):
        relative=path.relative_to(root).as_posix();key='light-invalid:'+relative
        try:
            if not path.resolve().is_relative_to(root):raise ValueError('조명 라이브러리 밖의 링크입니다.')
            preset=read(path);key='light:'+preset.data['preset_id'];missing=[]
            if preset.read_only:missing.append('지원하지 않는 새 조명 프리셋 형식')
            else:
                light=preset.data['look']['lighting'];uri=light['hdri']
                if preset.data['look']['compositing'].get('enabled'):missing.append('검증되지 않은 합성은 조명 프리셋에서 활성화하지 않음')
                if uri:
                    value=Path(uri);target=value if value.is_absolute() else path.parent/value
                    if uri.replace('/','\\').startswith('\\\\') or '..' in value.parts or (not value.is_absolute() and not target.resolve().is_relative_to(path.parent.resolve())):missing.append('안전하게 자동 접근할 수 없는 HDRI 경로')
                    elif not target.is_file():missing.append('HDRI 파일 누락: '+str(target))
                    elif light.get('hdri_source') and target.stat().st_size!=light['hdri_source']['size']:missing.append('HDRI 크기 변경; 실제 사용 전 내용 검증 필요')
            if key in result:
                result[key]['missing'].append('중복 프리셋 ID: '+str(path));key='light-conflict:'+relative;missing.append('중복 프리셋 ID')
            result[key]={'key':key,'name':preset.data['name'],'type':'LIGHTING','style':preset.data.get('look',{}).get('lighting',{}).get('preset',''),'missing':missing,'ready':False,'path':str(path),'lighting_preset':str(path),'hash':preset.hash,'thumbnail':thumbnail_jobs.lighting_path(preset) if not missing else None}
        except (ValueError,KeyError,TypeError,OSError) as exc:result[key]={'key':key,'name':path.parent.name+' · 읽기 오류','type':'LIGHTING','missing':[str(exc)],'ready':False,'path':str(path),'thumbnail':None}
    return result
