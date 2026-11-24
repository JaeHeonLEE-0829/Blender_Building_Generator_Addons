"""Cultivation controls: existing modal monitor, previews and combined transaction."""
from concurrent.futures import ThreadPoolExecutor
import bpy
from building_creator.blender import runtime
_active=set();_drafts={}


def clear(scene):
    from building_creator.operators.environment import _previews
    _drafts.pop(scene.as_pointer(),None)
    if _previews.get(scene.as_pointer(),{}).get('owner')=='CULTIVATION':_previews.pop(scene.as_pointer())
    from building_creator.operators.road_crossings import clear_handler
    clear_handler()


def cancel_all():
    for op in tuple(_active):op.cancel(bpy.context)
    for scene in bpy.data.scenes:clear(scene)
    from building_creator.blender.cultivation_editor import _loaded
    _loaded.clear()


class BC_OT_cultivation(bpy.types.Operator):
    bl_idname='building_creator.cultivation_edit';bl_label='경작 필지 · 작물·둑·경계 편집';bl_options={'UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('LOAD','BOUNDARY','PREVIEW','APPLY','CANCEL')])

    @classmethod
    def poll(cls,context):
        from building_creator.blender.cultivation_editor import available
        return available(context.scene)

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self.scene=context.scene;self._timer=None;self._task=None;self._guard=None;self._steps=None;self._pool=None;self._future=None
        from building_creator.blender import cultivation_editor as editor
        try:
            if self.action=='CANCEL':clear(self.scene);self.scene.bc_environment.message='경작 필지 미리보기 취소 · 문서·자원 유지';return {'FINISHED'}
            if self.action=='LOAD':
                editor.load(self.scene);self.scene.bc_environment.message={'CREATE':'새 경작 기본값 읽기 · 표시된 설정·시드 확인','RESTORE':'선택한 보관 원본 설정 읽기'}.get(self.scene.bc_environment.cultivation_operation,'선택 필지의 기존 경작 설정 읽기');return {'FINISHED'}
            if self.action=='BOUNDARY':
                from building_creator.blender.adapters.environment import load_environment
                from building_creator.core.cultivation import follows
                from building_creator.blender.property_groups.environment import parcel_point_changed
                s=self.scene.bc_environment;env=load_environment(self.scene);parcel=env.data['parcels'].get(s.cultivation_id)
                if parcel is None or not follows(parcel):raise ValueError('지형 추종·다각형 경작 전환을 먼저 미리보기하고 확정하세요. 이전 형식은 읽기만으로 바꾸지 않습니다.')
                clear(self.scene);s.parcel_selection_id=s.cultivation_id;s.region_selection_id=parcel['region_id'];s.parcel_operation='MOVE';s.parcel_index=1;parcel_point_changed(s,context)
                self.scene.bc_environment.message='필지 · 생성과 경계 편집에서 선택된 경작 필지의 점 추가·이동·삭제를 사용하세요. 지면·보호 높이는 유지합니다.';return {'FINISHED'}
            if self.action=='PREVIEW':
                from building_creator.operators.environment import _previews
                if _previews.get(self.scene.as_pointer(),{}).get('owner') not in (None,'CULTIVATION'):raise ValueError('다른 미리보기를 먼저 확정하거나 취소하세요.')
                clear(self.scene);self._capture=editor.capture(self.scene);self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-cultivation');self._future=self._pool.submit(editor.prepare,*self._capture)
            else:
                self.proposal=_drafts.get(self.scene.as_pointer())
                if not self.proposal or self.proposal['blocked']:raise ValueError('유효한 경작 필지 미리보기를 먼저 확인하세요.')
                editor.validate(self.scene,self.proposal)
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'경작 필지 '+self.action,runtime.diagnostics());self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self.run();self.scene.bc_environment.busy=True;_active.add(self)
            if bpy.app.background:
                import time
                for _ in self._steps:
                    if self._future and not self._future.done():time.sleep(.001)
                self.finish(context);return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:self.finish(context,str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}

    def run(self):
        from building_creator.blender import cultivation_editor as editor
        from building_creator.application.services.transaction import Cancelled
        if self.action=='PREVIEW':
            while not self._future.done():yield 'PLAN'
            if self._task.cancelled.is_set():raise Cancelled('경작 필지 계산 취소')
            q=self._future.result();editor.validate(self.scene,q)
            if not q['blocked']:
                try:q['validate']=editor.guard(self.scene,q);q['validate']()
                except ValueError as exc:q['blocked']=True;q['report']['reasons'].append(str(exc))
            editor.preview(self.scene,q);_drafts[self.scene.as_pointer()]=q;self.scene.bc_environment.message='경작 필지 미리보기 · 작물·둑·경계·영향 ID 확인';return
        from building_creator.blender.village_runtime import commit_steps
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.blender.adapters.city import load_city
        q=self.proposal
        yield from commit_steps(self.scene,load_environment(self.scene),q['environment'],load_city(self.scene),q['city'],input_validator=q['validate'],prepared_environment=q['prepared'],cancelled=self._task.cancelled.is_set,progress=self._task.report)
        clear(self.scene);self.scene.bc_environment.message='경작 필지 변경 확정 · 기존 ID·참조 유지'

    def modal(self,context,event):
        if event.type=='ESC' and event.value=='PRESS':self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
        try:next(self._steps)
        except StopIteration:self.finish(context);return {'FINISHED'}
        except Exception as exc:self.finish(context,str(exc));return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def finish(self,context,error=''):
        _active.discard(self)
        if self._pool:self._pool.shutdown(wait=True,cancel_futures=True);self._pool=None
        if self._task:self._task.finish('CANCELLED' if self._task.cancelled.is_set() else 'FAILED' if error else 'SUCCESS',error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self.scene.bc_environment.busy=False
        if error:clear(self.scene);self.scene.bc_environment.message=error

    def cancel(self,context):
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self.finish(context)

CLASSES=(BC_OT_cultivation,)
