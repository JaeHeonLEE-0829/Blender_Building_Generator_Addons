"""Explicit PNG sequence output in a disposable render child, not user's timeline."""
from pathlib import Path
import hashlib,json,os,subprocess,tempfile
import bpy
from building_creator.core.values import digest
from building_creator.blender.adapters.scene_look import load_look
from building_creator.blender.compositor_capture import source_facts
from building_creator.application.services.compositor_files import Publication,receipt

_jobs={}


def active():return bool(_jobs)


class Export:
    def __init__(self,scene,parent,*,directory=None):
        from building_creator.blender import compositor_runtime as flow,compositor_provider
        from building_creator.core.compositor_sequence import is_sequence,frame_numbers
        if flow.busy():raise ValueError('미리보기·캡처·다른 출력을 먼저 마무리하세요.')
        flow.verify_render(scene);doc=load_look(scene);config=doc.data['compositing']
        if not is_sequence(config):raise ValueError('확정한 프레임 범위가 필요합니다.')
        self.parent=Path(bpy.path.abspath(str(parent))).resolve(strict=True) if parent else None
        if self.parent is None or not self.parent.is_dir():raise ValueError('존재하는 결과 폴더를 명시적으로 선택하세요.')
        self.scene=scene;self.raw=doc.dumps();self.config=config;self.frames=list(frame_numbers(config['sequence']['start'],config['sequence']['end'],config['sequence']['step']));self.process=None;self.log=None;self.files={};self.publication=None;self.done=False
        from building_creator.blender.compositor_series import frame_sources
        from building_creator.blender.compositor_output import target,COLOR
        from building_creator.blender.adapters.restoration import value
        self.frame_colors={frame:digest(value(source[COLOR])) for frame,source in frame_sources(target(scene).compositing_node_group).items()}
        self.collection=scene.get('bc_compositor_vfx_collection');self.layer=scene.view_layers.get(config['capture']['layer'])
        self.provider=compositor_provider.identify(scene);self.before=digest(source_facts(scene,self.collection,self.layer,provider_prepare=bool(self.provider)))
        self.root=Path(tempfile.mkdtemp(prefix='bc-sequence-output-',dir=directory));self.temp=self.root/'temp';self.temp.mkdir();self.private_config=self.root/'config';self.private_config.mkdir();datafiles=self.root/'datafiles';datafiles.mkdir()
        try:
            for layer in scene.view_layers:layer.update()
            snapshot=self.root/'source.blend';bpy.data.libraries.write(str(snapshot),{scene},path_remap='ABSOLUTE',fake_user=False,compress=True);self.files[snapshot]=receipt(snapshot)
            self.unchanged()
            job={'version':1,'snapshot':snapshot.name,'snapshot_sha256':self.files[snapshot]['sha256'],'scene':scene.name_full,'document':self.raw,'frames':self.frames,'frame_rate':config['sequence']['frame_rate'],'provider':self.provider}
            path=self.root/'job.json';path.write_text(json.dumps(job,ensure_ascii=False),encoding='utf8');self.files[path]=receipt(path)
            env=dict(os.environ);env.update(TEMP=str(self.temp),TMP=str(self.temp),TMPDIR=str(self.temp),BLENDER_USER_CONFIG=str(self.private_config),BLENDER_USER_DATAFILES=str(datafiles),PYTHONPYCACHEPREFIX=str(self.temp/'pycache'))
            command=[bpy.app.binary_path,'--background','--factory-startup','--disable-autoexec','--python',str(Path(__file__).with_name('compositor_export_worker.py')),'--',str(path),self.files[path]['sha256']]
            self.log=(self.root/'worker.log').open('xb');self.process=subprocess.Popen(command,env=env,stdout=self.log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        except BaseException:self.cancel();raise
        _jobs[scene.as_pointer()]=self

    def unchanged(self):
        from building_creator.blender import compositor_runtime as flow,compositor_provider
        if self.scene.get('bc_scene_look_document')!=self.raw:raise ValueError('출력 중 권위 합성 문서가 변경됐습니다.')
        flow.verify_render(self.scene)
        if digest(source_facts(self.scene,self.collection,self.layer,provider_prepare=bool(self.provider)))!=self.before:raise ValueError('출력 중 원본 장면·입력·시간이 변경됐습니다. 결과를 게시하지 않습니다.')
        if self.provider:compositor_provider.verify_code(self.provider)

    def poll(self):return self.process.poll()

    def progress(self):
        path=self.root/'progress.json'
        try:return json.loads(path.read_text(encoding='utf8'))['completed']
        except (OSError,ValueError,KeyError):return 0

    def result(self):
        if self.poll() is None:raise ValueError('시퀀스 출력이 진행 중입니다.')
        if self.log and not self.log.closed:self.log.close()
        try:
            if self.process.returncode:
                error=self.root/'error.txt';raise ValueError(error.read_text(encoding='utf8') if error.exists() else '시퀀스 출력 프로세스가 실패했습니다.')
            self.unchanged();record=json.loads((self.root/'result.json').read_text(encoding='utf8'))
            rows=record.get('frames',[])
            if record.get('document_sha256')!=hashlib.sha256(self.raw.encode()).hexdigest() or record.get('frame_rate')!=self.config['sequence']['frame_rate'] or [r.get('frame') for r in rows]!=self.frames:raise ValueError('출력 범위·문서·FPS의 실제 완료 기록이 다릅니다.')
            output=[]
            for row in rows:
                name='frame_'+format(row['frame'],'07d')+'.png'
                if row.get('file')!=name or row.get('output_color_sha256')!=self.frame_colors[row['frame']]:raise ValueError('요청한 프레임의 출력 경로·색 검증값이 다릅니다.')
                path=self.root/name
                if receipt(path)!=row['receipt']:raise ValueError('출력 PNG가 변경됐습니다: '+name)
                self.files[path]=row['receipt'];output.append({'path':str(path),'receipt':row['receipt'],'name':name})
            self.publication=Publication(self.parent)
            metadata={k:v for k,v in record.items() if k!='frames'};metadata['frames']=[{'frame':r['frame'],'file':r['file'],'output_color_sha256':r['output_color_sha256']} for r in rows]
            self.publication.publish(output,metadata);self.done=True;return str(self.publication.root)
        except BaseException:
            if self.publication and self.publication.root.exists():self.publication.rollback()
            raise
        finally:_jobs.pop(self.scene.as_pointer(),None)

    def cancel(self):
        # Own exact Popen handle; never kill another Blender by name/PID/port.
        if self.process and self.process.poll() is None:self.process.terminate();self.process.wait()
        if self.log and not self.log.closed:self.log.close()
        if self.publication and not self.done and self.publication.root.exists():self.publication.rollback()
        _jobs.pop(self.scene.as_pointer(),None)
        self.cleanup()

    def cleanup(self):
        if self.process and self.process.poll() is None:raise ValueError('실행 중인 출력은 먼저 취소하세요.')
        retained=[]
        for path,expected in self.files.items():
            if not path.exists():continue
            if not path.is_symlink() and receipt(path)==expected:path.unlink()
            else:retained.append(str(path))
        # Child partials/logs/crash files are recovery evidence, never user output.
        return retained


def cancel(scene):
    job=_jobs.get(scene.as_pointer())
    if job:job.cancel()


def cancel_all():
    for job in list(_jobs.values()):job.cancel()
