"""Explicit water preview/publication over the existing combined transaction."""
from concurrent.futures import ThreadPoolExecutor
import bpy
from building_creator.blender import runtime

_active=set();_drafts={}


def state(scene):
    from building_creator.blender.road_runtime import raw
    return raw(scene)


def clear_preview(scene):
    from building_creator.operators import environment
    if environment._previews.get(scene.as_pointer(),{}).get('owner')=='BRIDGE':environment._previews.pop(scene.as_pointer())
    from building_creator.operators.road_crossings import clear_handler
    clear_handler()


def cancel_all():
    for job in tuple(_active):job.cancel(bpy.context)
    for scene in bpy.data.scenes:clear_preview(scene)
    _drafts.clear()
    from building_creator.blender.bridge_editor import _loaded
    _loaded.clear()


class BC_OT_bridges(bpy.types.Operator):
    bl_idname='building_creator.bridge_edit'
    bl_label='연결 교량 편집'
    bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('PREVIEW','APPLY','CANCEL','LOAD','REFRESH')])

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self._scene=context.scene;self._timer=None;self._guard=None;self._steps=None;self._task=None;self._pool=None;self._future=None
        try:
            from building_creator.blender.bridge_editor import inputs,load,capture,prepare
            from building_creator.operators.environment import _previews
            key=self._scene.as_pointer()
            if self.action=='CANCEL':
                _drafts.pop(key,None);clear_preview(self._scene);self._scene.bc_environment.message='교량 미리보기 취소 · 원래 문서·자원 유지';return {'FINISHED'}
            if self.action=='REFRESH':
                from building_creator.blender.bridge_editor import choices
                choices(self._scene);self._scene.bc_environment.message='기존 수계 목록 읽기 · 연결할 대상을 직접 선택하세요.';return {'FINISHED'}
            if self.action=='LOAD':load(self._scene);self._scene.bc_environment.message='기존 교량 값 읽기 · 문서·ID 유지';return {'FINISHED'}
            if self.action=='PREVIEW':
                if key in _previews and _previews[key].get('owner')!='BRIDGE':raise ValueError('다른 미리보기를 먼저 확정하거나 취소하세요.')
                _drafts.pop(key,None);clear_preview(self._scene);self._capture=capture(self._scene);env,city,old,request,signature,settings=self._capture
                self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-bridge');self._future=self._pool.submit(prepare,env,city,old,request)
            else:
                draft=_drafts.get(key)
                if not draft or draft['before']!=state(self._scene) or draft['inputs']!=inputs(self._scene):raise ValueError('문서·입력이 변경됐습니다. 교량 미리보기를 다시 만드세요.')
                self._proposal=draft['proposal']
                if self._proposal['blocked']:raise ValueError('차단된 교량 변경은 확정할 수 없습니다.')
                self._proposal['validate']()
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'교량 '+self.action,runtime.diagnostics());self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._run();self._scene.bc_environment.busy=True;_active.add(self)
            if bpy.app.background:
                import time
                for _ in self._steps:
                    if self._future and not self._future.done():time.sleep(.001)
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:
            self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}

    def _run(self):
        key=self._scene.as_pointer()
        if self.action=='PREVIEW':
            from building_creator.application.services.transaction import Cancelled
            from building_creator.blender.bridge_editor import finalize,preview,inputs
            while not self._future.done():
                if self._task.cancelled.is_set():self._future.cancel()
                yield {'stage':'PLAN'}
            if self._task.cancelled.is_set():raise Cancelled('교량 계산 취소 · 원래 문서·자원 유지')
            q=finalize(self._scene,*self._capture,self._future.result());preview(self._scene,q)
            # Shown under the selected bridge's card, like the outcome of changing its kind.
            if q['report'].get('note') and not q['blocked']:self._scene.bc_environment.bridge_convert_note=self._capture[3]['bridge_id']+'|'+q['report']['note']
            _drafts[key]={'before':state(self._scene),'inputs':inputs(self._scene),'proposal':q};self._scene.bc_environment.message='교량 미리보기 · 연결·영향 ID·차단 이유를 확인하세요.';return
        from building_creator.blender.village_runtime import commit_steps
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.blender.adapters.city import load_city
        p=self._proposal
        yield from commit_steps(self._scene,load_environment(self._scene),p['environment'],load_city(self._scene),p['city'],
            input_validator=p['validate'],prepared_environment=p['prepared'],cancelled=self._task.cancelled.is_set,progress=self._task.report)
        _drafts.pop(key,None);clear_preview(self._scene)

    def modal(self,context,event):
        if event.type=='ESC' and event.value=='PRESS':self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
        try:next(self._steps)
        except StopIteration:self._finish(context,'SUCCESS');return {'FINISHED'}
        except Exception as exc:self._finish(context,'CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc));return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _finish(self,context,outcome,error=''):
        _active.discard(self)
        if self._future and not self._future.done():self._future.cancel()
        if self._pool:self._pool.shutdown(wait=True,cancel_futures=True);self._pool=None
        if outcome!='SUCCESS':_drafts.pop(self._scene.as_pointer(),None);clear_preview(self._scene)
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self._steps=None;self._future=None;self._scene.bc_environment.busy=False
        if error:self._scene.bc_environment.message=error
        elif self.action=='APPLY':
            from building_creator.blender.bridge_editor import set_companions
            set_companions(self._scene);s=self._scene.bc_environment
            # The editor shows the bridge as it now is: a changed width may have moved its landings.
            if s.bridge_action=='EDIT':
                try:
                    from building_creator.blender.bridge_editor import load
                    load(self._scene)
                except Exception:pass
            s.message='교량 반영 완료 · 문서·기존 보호 대상 유지'

    def cancel(self,context):
        if not getattr(self,'_scene',None):return
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED')


CLASSES=(BC_OT_bridges,)
