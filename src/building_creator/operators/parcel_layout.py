"""Cancellable preview/atomic commit of the existing environment/city pair."""
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city

_active=set();_drafts={}

def clear(scene):
    from building_creator.operators.environment import _previews
    _drafts.pop(scene.as_pointer(),None)
    if _previews.get(scene.as_pointer(),{}).get('owner')=='LAYOUT':_previews.pop(scene.as_pointer())
    from building_creator.operators.parcels import clear_handler
    clear_handler()

def cancel_all():
    for op in tuple(_active):op.cancel(bpy.context)
    for scene in bpy.data.scenes:clear(scene)

class BC_OT_layout_selection(bpy.types.Operator):
    bl_idname='building_creator.parcel_layout_selection';bl_label='자동배치 대상 선택'
    action:bpy.props.EnumProperty(items=[(v,v,'') for v in ('SYNC','ALL','NONE','REMOVE_PRESET')]);index:bpy.props.IntProperty(default=-1)
    def execute(self,context):
        s=context.scene.bc_environment
        if s.busy:return {'CANCELLED'}
        if self.action=='REMOVE_PRESET':
            if 0<=self.index<len(s.layout_presets):s.layout_presets.remove(self.index)
        else:
            e=load_environment(context.scene)
            if not e:return {'CANCELLED'}
            for pid,p in e.data.get('parcels',{}).items():
                item=next((x for x in s.layout_targets if x.parcel_id==pid),None)
                if item is None:item=s.layout_targets.add();item.parcel_id=pid
                item.label=p['name']+' · '+pid[-8:]
            for item in s.layout_targets:
                if item.parcel_id not in e.data.get('parcels',{}):item.label='참조 누락 · '+item.parcel_id[-8:]
                if self.action in ('ALL','NONE'):item.selected=self.action=='ALL'
        return {'FINISHED'}

class BC_OT_parcel_layout(bpy.types.Operator):
    bl_idname='building_creator.parcel_layout';bl_label='필지 건물 자동배치';bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(v,v,'') for v in ('PREVIEW','APPLY','CANCEL')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self._scene=context.scene;self._timer=None;self._task=None;self._guard=None;self._steps=None
        try:
            if self.action=='CANCEL':clear(self._scene);self._scene.bc_environment.message='자동배치 미리보기 취소 · 원래 장면 유지';return {'FINISHED'}
            from building_creator.operators.environment import _previews
            existing=_previews.get(self._scene.as_pointer())
            if existing and existing.get('owner')!='LAYOUT':raise ValueError('다른 미리보기를 먼저 확정하거나 취소하세요.')
            from building_creator.blender.parcel_layout import inputs,raw
            if self.action=='APPLY':
                p=_drafts.get(self._scene.as_pointer())
                if not p or p['before']!=raw(self._scene) or p['inputs']!=inputs(self._scene):raise ValueError('입력이 변경됐습니다. 자동배치를 다시 미리보기하세요.')
                if p['blocked']:raise ValueError('부적합 필지가 있어 전체 자동배치를 차단합니다. 후보를 조용히 생략하지 않습니다.')
                p['validate']();self._proposal=p
            else:clear(self._scene)
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'필지 자동배치 '+self.action,runtime.diagnostics())
            self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._run();self._scene.bc_environment.busy=True;_active.add(self)
            if bpy.app.background:
                from building_creator.blender.village_runtime import inventory
                for _ in self._steps:pass
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}
    def _run(self):
        from building_creator.blender.parcel_layout import proposal_steps,draw_preview
        if self.action=='PREVIEW':
            p=yield from proposal_steps(self._scene,self._task.cancelled.is_set)
            if self._task.cancelled.is_set():raise RuntimeError('자동배치 미리보기 취소')
            _drafts[self._scene.as_pointer()]=p;draw_preview(self._scene,p)
        else:
            from building_creator.blender.village_runtime import commit_steps
            p=self._proposal
            yield from commit_steps(self._scene,load_environment(self._scene),p['environment'],load_city(self._scene),p['city'],p['blueprints'],input_validator=p['validate'],texture_package=p.get('texture_packages'),cancelled=self._task.cancelled.is_set,progress=self._task.report)
            clear(self._scene)
    def modal(self,context,event):
        from building_creator.ui.preset_browser import captures_event
        if event.type!='TIMER' and captures_event(context,event):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS':self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
        try:next(self._steps)
        except StopIteration:self._finish(context,'SUCCESS');return {'FINISHED'}
        except Exception as exc:self._finish(context,'CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc));return {'CANCELLED'}
        return {'RUNNING_MODAL'}
    def _finish(self,context,outcome,error=''):
        _active.discard(self)
        if outcome!='SUCCESS':clear(self._scene)
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self._scene.bc_environment.busy=False;self._scene.bc_environment.message=error or ('자동배치 후보·차단 이유를 확인하고 확정 또는 취소하세요.' if self.action=='PREVIEW' else '자동배치 완료')
    def cancel(self,context):
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED')

CLASSES=(BC_OT_layout_selection,BC_OT_parcel_layout)
