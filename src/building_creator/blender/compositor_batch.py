"""Sequential private captures; one SceneLook transaction owns final results."""
from copy import deepcopy
import bpy
from building_creator.core.values import stable_id
from building_creator.core.compositing import defaults
from building_creator.core.compositor_sequence import frame_numbers,completed_frames
from building_creator.blender.compositor_capture import Capture
from building_creator.blender.compositor_capture_frames import requested_frame


class Batch:
    def __init__(self,scene,collection,layer,start,end,step,source_set_id,output_scene_id,*,directory=None):
        requested_frame(scene,start);requested_frame(scene,end);frames=frame_numbers(start,end,step)
        if (end-start)//step+1>120:raise ValueError('범위 캡처는 최대120개 프레임을 명시적으로 처리합니다.')
        self.scene=scene;self.collection=collection;self.layer=layer;self.frames=list(frames);self.start=start;self.end=end;self.step=step;self.source_set_id=source_set_id;self.output_scene_id=output_scene_id;self.directory=directory
        self.frame_rate={'fps':scene.render.fps,'fps_base':scene.render.fps_base}
        self.source_frame=scene.frame_current;self.source_subframe=scene.frame_subframe;self.jobs=[];self.records=[];self.receipts=[];self.closed=False;self._done=False;self._failed=None
        try:self._spawn()
        except BaseException:
            self.cancel();self.cleanup();raise
        self.root=self.current.root;self.tail_sources=self.current.tail_sources;self.provider=self.current.provider

    def _spawn(self):
        frame=self.frames[len(self.records)]
        job=Capture(self.scene,self.collection,self.layer,isolated=True,frame=frame,directory=self.directory,tree_id=stable_id('ctail',self.source_set_id,'FRAME/'+str(frame)))
        self.jobs.append(job);self.current=job
        self.root=job.root
        if self.jobs[0].before!=job.before or self.jobs[0].provider!=job.provider:raise ValueError('범위 캡처 중 원본이나 실제 제공자 코드가 변경됐습니다.')

    def poll(self):
        if self._failed is not None:return self._failed
        if self._done:return 0
        code=self.current.poll()
        if code is None:return None
        if code:self._failed=code;return code
        refs,receipt=self.current.result();frame=self.frames[len(self.records)]
        if receipt['frame']!=frame or receipt['subframe']!=0.:raise ValueError('실제 완료 프레임이 요청과 다릅니다.')
        config=defaults();config.update(enabled=True,inputs=refs,prepared_tail=self.current.prepared['reference'],capture={'version':2,'mode':'FIXED_FRAME','source_set_id':stable_id('cset',self.source_set_id,str(frame)),'engine':receipt['engine'],'layer':receipt['layer'],'frame':frame,'subframe':0.,'output':'ISOLATED','output_scene_id':self.output_scene_id,'size':receipt['size']})
        self.records.append({'frame':frame,'settings':config});self.receipts.append(receipt)
        if len(self.records)==len(self.frames):self._done=True;return 0
        self._spawn();return None

    @property
    def prepared_frames(self):return {frame:job.prepared['root'] for frame,job in zip(self.frames,self.jobs) if job.prepared}

    def unchanged(self,*,compositor=None):
        self.jobs[0].unchanged(compositor=compositor)
        if self.provider:
            from building_creator.blender.compositor_provider import verify_code
            verify_code(self.provider)
        from building_creator.blender import compositor_prepared
        for job in self.jobs:
            if job.prepared:compositor_prepared.verify(job.prepared['root'],job.prepared['reference'])

    def result(self):
        if not self._done:
            if self._failed:self.current.result()
            raise ValueError('범위의 모든 프레임이 완료되지 않았습니다.')
        self.unchanged();records=completed_frames(self.start,self.end,self.step,self.records);first=self.receipts[0]
        receipt={'capture_version':'1.5.0','mode':'FRAME_SEQUENCE','range':[self.start,self.end,self.step],'frame_count':len(records),'engine':first['engine'],'layer':first['layer'],'frame':self.start,'subframe':0.,'size':first['size'],
                 'scene_renders':sum(r['scene_renders'] for r in self.receipts),'auxiliary_scene_renders':sum(r.get('auxiliary_scene_renders',0) for r in self.receipts),'compositor_renders':sum(r['compositor_renders'] for r in self.receipts),'payload_bytes':sum(r['payload_bytes'] for r in self.receipts),'frames':deepcopy(self.receipts)}
        return records,receipt

    def discard_images(self):
        for job in self.jobs:job.discard_images()

    def cancel(self):
        for job in reversed(self.jobs):job.cancel()

    def cleanup(self):
        retained=[]
        for job in self.jobs:retained.extend(job.cleanup())
        self.closed=True;return retained
