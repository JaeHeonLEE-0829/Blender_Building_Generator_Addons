"""Off-process design thumbnails; UI callbacks never compile or render buildings.

Only plain file paths cross the process boundary. The worker owns its temporary
scene. Existing design documents and user scenes are never used as render studios.
"""
from pathlib import Path
from collections import deque
import json,subprocess,uuid,os,hashlib
import bpy

REVISION=4
_queue=deque()
_pending=set()
_process=None
_job=None
_task=None
_log=None
_errors={}
_files=[]
_directories=[]
_leases=[]
_cache=None
_fallback_outputs={}
_epoch=0

def _publish_cover(output,data):
    """Exclusive same-directory publication, including cross-volume caches."""
    if output.exists():raise ValueError('기존/변경된 프리셋 표지는 덮어쓰지 않습니다: '+str(output))
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('완전한 PNG 썸네일이 아닙니다.')
    part=output.with_name('.bc-cover-'+uuid.uuid4().hex+'.tmp');identity=None;written=hashlib.sha256()
    try:
        with part.open('xb',buffering=0) as f:
            identity=os.fstat(f.fileno()).st_ino;offset=0
            while offset<len(data):
                n=f.write(data[offset:])
                if not n:raise OSError('표지 이미지 부분 쓰기 실패')
                written.update(data[offset:offset+n]);offset+=n
            os.fsync(f.fileno())
        # link creates the destination atomically and never replaces it. The
        # stage is beside its target, so a D:cache/C:library split is supported.
        os.link(part,output)
    finally:
        if identity is not None and part.exists() and part.stat().st_ino==identity and hashlib.sha256(part.read_bytes()).hexdigest()==written.hexdigest():part.unlink()


def directory():
    from building_creator.blender import cache_runtime
    return cache_runtime.derived_store(1024**2).path('thumbnail','directory').parent


def _cleanup():
    global _cache
    for path in _files:
        path.unlink(missing_ok=True)
    _files.clear()
    # Never recursively adopt/remove unexpected files in a worker's private
    # temp/config directory. Only empty directories can be released here.
    for path in reversed(_directories):
        try:path.rmdir()
        except OSError:pass
    _directories.clear()
    for owner,token in _leases:owner.unpin(token)
    _leases.clear();_cache=None


def _publish_design(output,key,data):
    """Immutable refreshes never replace a reader's or user's existing bytes."""
    from building_creator.blender import cache_runtime
    primary=cache_runtime.store()
    owner=primary if output.is_relative_to(primary.root) else cache_runtime.temporary_store()
    if owner.write(output,key,'thumbnail',data):return output
    content='preview-content:'+key+':'+hashlib.sha256(data).hexdigest()
    path=owner.key_path('thumbnail',content,'.png')
    if owner.write(path,key,'thumbnail',data):return path
    if owner is primary:
        fallback=cache_runtime.temporary_store();path=fallback.key_path('thumbnail',content,'.png')
        if fallback.write(path,key,'thumbnail',data):return path
    raise OSError('미리보기를 저장할 공간이 부족합니다. 기존 이미지는 유지했습니다.')


def design_path(bp):
    from building_creator.blender import cache_runtime
    known=_fallback_outputs.get(bp.hash)
    if known and known.is_file():return known
    key=f'design-v{REVISION}-{cache_runtime.source_key()}-{bp.hash}'
    return directory()/(hashlib.sha256(key.encode()).hexdigest()+'.png')


def error(path):return _errors.get(str(path),'')


def busy():return _process is not None or bool(_queue)


def _enqueue(job,force=False):
    output=Path(job['output'])
    if str(output) in _pending:return output
    if output.is_file() and not force:
        if not job.get('design_id') and not job.get('derived'):return output
        from building_creator.blender import cache_runtime
        try:
            owner=cache_runtime.store()
            if not output.is_relative_to(owner.root):owner=cache_runtime.temporary_store()
            if owner.read(output,job['hash']) is not None:return output
        except (OSError,ValueError):pass
    _errors.pop(str(output),None)
    job['epoch']=_epoch;_pending.add(str(output));_queue.append(job)
    if not bpy.app.timers.is_registered(tick):bpy.app.timers.register(tick,first_interval=.1)
    return output


def preset(path,force=False):
    path=Path(path).resolve();raw=path.read_bytes()
    return _enqueue({'preset':str(path),'preset_sha256':hashlib.sha256(raw).hexdigest(),'output':str(path.with_suffix('.png'))},force)


def design(design_id,force=False):
    from building_creator.blender.adapters.execution import load_blueprint
    bp=load_blueprint(design_id)
    if bp is None:raise ValueError('Missing thumbnail design')
    return _enqueue({'design_id':design_id,'output':str(design_path(bp)),'hash':bp.hash},force)

def lighting_key(preset):
    from copy import deepcopy
    from building_creator.core.values import digest
    from building_creator.blender import cache_runtime
    light=deepcopy(preset.data['look']['lighting']);light['hdri']=light.get('hdri_source',{}).get('sha256','') if light.get('hdri_source') else ''
    return digest(['lighting-thumbnail',REVISION,cache_runtime.source_key(),light,preset.data['look']['compositing']])

def lighting_path(preset):
    from building_creator.blender import cache_runtime
    key=lighting_key(preset);known=_fallback_outputs.get('lighting:'+key)
    if known and known.is_file():return known
    return cache_runtime.derived_store(1024**2).path('thumbnail','lighting:'+key,'.png')

def lighting(path,force=False):
    from building_creator.blender.persistence import lighting_presets
    path=Path(path).resolve();raw=path.read_bytes();preset=lighting_presets.read(path)
    if preset.read_only:raise ValueError('새 조명 프리셋은 썸네일을 만들지 않습니다.')
    lighting_presets.resolve_hdri(preset,path)
    incoming=8*1024**2+(preset.data['look']['lighting'].get('hdri_source') or {}).get('size',0)
    return _enqueue({'lighting_preset':str(path),'preset_sha256':hashlib.sha256(raw).hexdigest(),'hash':lighting_key(preset),'output':str(lighting_path(preset)),'derived':True,'incoming_bytes':incoming},force)

def village_key(preset):
    from building_creator.core.values import digest
    from building_creator.blender import cache_runtime
    return digest(['village-thumbnail',REVISION,cache_runtime.source_key(),preset['version'],preset['sha256']])

def village_path(preset):
    from building_creator.blender import cache_runtime
    key=village_key(preset);known=_fallback_outputs.get('village:'+key)
    if known and known.is_file():return known
    return cache_runtime.derived_store(1024**2).path('thumbnail','village:'+key,'.png')

def village(path,force=False,*,prepared=None):
    from building_creator.blender.persistence import villages
    path=Path(path).resolve()
    if prepared is None:preset,binding=villages.read(path)
    elif type(prepared) is villages._Prepared:preset,binding=prepared.verify(path)
    else:raise ValueError('검증된 마을 저장 바이트가 필요합니다.')
    from building_creator.core.environment import REGIONS
    from building_creator.blender.environment_runtime import _development_regions
    regions=sorted(_development_regions) if _development_regions else sorted(set(REGIONS)-{'RESIDENTIAL'})
    return _enqueue({'village_preset':str(path),'preset_sha256':binding['sha256'],'hash':village_key(preset),'output':str(village_path(preset)),'derived':True,'development_regions':regions},force)


def tick():
    global _process,_job,_task,_log,_cache
    from building_creator.blender import runtime,city_catalog
    if _process is not None:
        if _task.cancelled.is_set():
            _process.terminate()
        code=_process.poll()
        if code is None:return .2
        _log.close();_log=None
        output=Path(_job['output']);rendered=Path(_job['temporary_output']);err=rendered.with_suffix('.error.json')
        message=''
        if err.is_file():
            try:message=json.loads(err.read_text(encoding='utf8'))['error']
            except (ValueError,KeyError,OSError):message='Thumbnail worker failed'
        success=code==0 and rendered.is_file() and not message and _job['epoch']==_epoch
        if _task.cancelled.is_set():
            success=False
        if success:
            try:
                # Publish once, after worker exit. Cancellation never removes or
                # truncates an existing preset cover.
                if _job.get('village_preset'):
                    from building_creator.blender.persistence import villages
                    # The worker validated the exact immutable input snapshot.
                    # Re-read actual source bytes here; matching that verified
                    # SHA does not require decoding the same large payload on
                    # the UI thread again. Changed/deleted inputs still block.
                    villages.verify({'path':_job['village_preset'],'sha256':_job['preset_sha256']})
                    published=_publish_design(output,_job['hash'],rendered.read_bytes())
                    if published!=output:_fallback_outputs['village:'+_job['hash']]=published
                    from building_creator.blender import preset_browser_index
                    for library in preset_browser_index._libraries.values():
                        if library.mode in ('VILLAGE','ENVIRONMENT'):library.refresh()
                elif _job.get('lighting_preset'):
                    from building_creator.blender.persistence import lighting_presets
                    source=Path(_job['lighting_preset'])
                    if hashlib.sha256(source.read_bytes()).hexdigest()!=_job['preset_sha256']:raise ValueError('조명 프리셋이 변경되어 이전 썸네일을 게시하지 않았습니다.')
                    lighting_presets.resolve_hdri(lighting_presets.read(source),source)
                    published=_publish_design(output,_job['hash'],rendered.read_bytes())
                    if published!=output:_fallback_outputs['lighting:'+_job['hash']]=published
                    from building_creator.blender import preset_browser_index
                    for library in preset_browser_index._libraries.values():
                        if library.mode=='LIGHT':library.refresh()
                elif _job.get('design_id'):
                    from building_creator.blender.adapters.execution import load_blueprint
                    current=load_blueprint(_job['design_id'])
                    if current is None or current.hash!=_job['hash']:raise ValueError('설계가 변경되어 이전 미리보기를 게시하지 않았습니다.')
                    published=_publish_design(output,_job['hash'],rendered.read_bytes())
                    if published!=output:
                        _fallback_outputs[_job['hash']]=published
                        while len(_fallback_outputs)>128:_fallback_outputs.pop(next(iter(_fallback_outputs)))
                        from building_creator.blender import cache_runtime
                        if not published.is_relative_to(cache_runtime.store().root):_errors[str(output)]='미리보기를 임시 캐시에 보관했습니다.'
                else:
                    source=Path(_job['preset'])
                    if hashlib.sha256(source.read_bytes()).hexdigest()!=_job.get('preset_sha256'):raise ValueError('프리셋이 변경되어 이전 썸네일을 게시하지 않았습니다.')
                    _publish_cover(output,rendered.read_bytes())
            except (OSError,ValueError) as exc:message=str(exc);success=False
        if not success:_errors[str(output)]=message or 'Thumbnail generation interrupted'
        _task.finish('SUCCESS' if success else 'CANCELLED' if _task.cancelled.is_set() else 'FAILED',message)
        _pending.discard(str(output));_process=None;_job=None;_task=None
        _cleanup()
        city_catalog.invalidate()
        from building_creator.blender.persistence import presets
        presets.invalidate()
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type=='VIEW_3D':area.tag_redraw()
    if _queue:
        from building_creator.operators.jobs import generation_running
        if generation_running():return .2
        _job=_queue.popleft()
        _task=runtime.monitor.begin(runtime.diagnostics().operation(_job.get('design_id')),
                                    '프리셋 미리보기 / Preset preview',runtime.diagnostics())
        try:
            token=uuid.uuid4().hex
            from building_creator.blender import cache_runtime
            _cache=cache_runtime.derived_store(_job.get('incoming_bytes',8*1024**2),require_space=True)
            root=_cache.path('scratch','directory').parent;jobfile=root/(token+'.json')
            snapshot=root/(token+'.blend');logfile=root/(token+'.log');rendered=root/(token+'.png')
            _job['temporary_output']=str(rendered)
            _files.extend((jobfile,snapshot,logfile,rendered,rendered.with_suffix('.error.json'),rendered.with_name(rendered.stem+'.render.png')))
            # A preset cover is authoritative and deliberately outside the cache.
            paths=[p for p in _files if p.is_relative_to(_cache.root)]
            if _job.get('design_id'):
                output=Path(_job['output']);owner=cache_runtime.store()
                if not output.is_relative_to(owner.root):owner=cache_runtime.temporary_store()
                if owner.root==_cache.root:paths.append(output)
                else:_leases.append((owner,owner.pin([output])))
            _leases.append((_cache,_cache.pin(paths)))
            if 'design_id' in _job:
                from building_creator.blender.adapters.execution import load_blueprint
                from building_creator.blender.adapters.city import source_scene
                bp=load_blueprint(_job['design_id'])
                if bp is None or bp.hash!=_job['hash']:
                    raise ValueError('Design changed; refresh its preview')
                scene=source_scene(bp.building_id) or next((s for s in bpy.data.scenes
                    if not s.get('bc_preview') and any(o.get('bc_building_id')==bp.building_id for o in s.objects)),None)
                if scene is None:raise ValueError('Design geometry unavailable')
                bpy.data.libraries.write(str(snapshot),{scene},compress=True)
                _job.update(source=str(snapshot),scene=scene.name)
            worker_job=dict(_job,output=str(rendered))
            if 'preset' in _job:
                # Read exactly one verified source snapshot; edits to the user
                # JSON while the worker runs cannot change its inputs.
                data=Path(_job['preset']).read_bytes()
                if hashlib.sha256(data).hexdigest()!=_job['preset_sha256']:raise ValueError('프리셋이 대기 중 변경됐습니다. 목록을 갱신하세요.')
                preset_snapshot=root/(token+'-preset.json');_files.append(preset_snapshot);preset_snapshot.write_bytes(data);worker_job['preset']=str(preset_snapshot)
            if 'lighting_preset' in _job:
                from building_creator.blender.persistence import lighting_presets
                source=Path(_job['lighting_preset']);data=source.read_bytes()
                if hashlib.sha256(data).hexdigest()!=_job['preset_sha256']:raise ValueError('조명 프리셋이 대기 중 변경됐습니다.')
                preset=lighting_presets.read(source);hdr=lighting_presets.resolve_hdri(preset,source);preset_snapshot=root/(token+'-lighting.json');_files.append(preset_snapshot);preset_snapshot.write_bytes(data);worker_job['lighting_preset']=str(preset_snapshot)
                if hdr:
                    copied=root/(token+'-hdri'+Path(hdr).suffix.lower());_files.append(copied);worker_job.update(hdri_source=hdr,hdri_copy=str(copied))
            if 'village_preset' in _job:
                from building_creator.blender.persistence import villages
                source=Path(_job['village_preset']);data=source.read_bytes()
                if hashlib.sha256(data).hexdigest()!=_job['preset_sha256']:raise ValueError('마을 묶음이 대기 중 변경됐습니다.')
                # Full decode/validation occurs in the existing private worker,
                # on this exact SHA-verified snapshot, before rendering.
                copy=root/(token+'-village.json');_files.append(copy);copy.write_bytes(data);worker_job['village_preset']=str(copy)
            temp=root/(token+'-private-temp');config=root/(token+'-private-config');temp.mkdir(exist_ok=False);config.mkdir(exist_ok=False)
            _directories.extend((temp,config))
            _job['private_directories']=[str(temp),str(config)]
            jobfile.write_text(json.dumps(worker_job),encoding='utf8')
            _log=logfile.open('w',encoding='utf8')
            args=[bpy.app.binary_path,'--background','--factory-startup','--disable-autoexec','--threads','2',
                  '--python',str(Path(__file__).with_name('thumbnail_worker.py')),'--',str(jobfile),hashlib.sha256(jobfile.read_bytes()).hexdigest()]
            environment=dict(os.environ);environment.update(TEMP=str(temp),TMP=str(temp),TMPDIR=str(temp),BLENDER_USER_CONFIG=str(config))
            _process=subprocess.Popen(args,stdout=_log,stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=environment)
            _task.report('THUMBNAIL',label='별도 프로세스에서 이미지 생성 중')
        except Exception as exc:
            _errors[_job['output']]=str(exc);_pending.discard(_job['output'])
            _task.finish('FAILED',str(exc));_job=None;_task=None
            if _log:_log.close();_log=None
            _cleanup()
    return .2 if busy() else None


def cancel_all():
    global _process,_job,_task,_log,_epoch
    _epoch+=1;_fallback_outputs.clear()
    if bpy.app.timers.is_registered(tick):bpy.app.timers.unregister(tick)
    _queue.clear();_pending.clear()
    if _process is not None:
        _process.terminate()
        try:_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _process.kill();_process.wait(timeout=5)
    if _task:_task.finish('CANCELLED','Thumbnail queue closed')
    if _log:_log.close()
    _process=None;_job=None;_task=None;_log=None
    _cleanup()
