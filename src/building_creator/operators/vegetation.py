"""Preview/commit one point-edit gesture through the combined transaction."""
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city

_active=set();_drafts={};_incoming={}

def cancel_all():
    from building_creator.operators.vegetation_brush import cancel_all as cancel_brush
    cancel_brush()
    for op in tuple(_active):op.cancel(bpy.context)
    _drafts.clear();_incoming.clear()

class BC_OT_vegetation(bpy.types.Operator):
    bl_idname='building_creator.vegetation';bl_label='식생 한 획 편집';bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(v,v,'') for v in ('PREVIEW','APPLY','CANCEL','STROKE','LOCK','UNLOCK','EDIT','PICK')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self.scene=context.scene;self._task=None;self._guard=None;self._timer=None;self._steps=None
        try:
            from building_creator.blender import vegetation_runtime as vr
            if self.action=='CANCEL':_drafts.pop(self.scene.as_pointer(),None);self.scene.bc_environment.message='식생 미리보기 취소 · 문서·자원 유지';return {'FINISHED'}
            if self.action=='PICK':vr.pick(self.scene,self.scene.cursor.location);return {'FINISHED'}
            if self.action=='PREVIEW':
                _drafts[self.scene.as_pointer()]=vr.proposal(self.scene,[list(self.scene.cursor.location)])
                self.scene.bc_environment.message=vr.message(_drafts[self.scene.as_pointer()]['report']);return {'FINISHED'}
            if self.action=='APPLY':
                p=_drafts.get(self.scene.as_pointer())
                if not p or p['before']!=vr.signature(self.scene):raise ValueError('식생 미리보기가 없거나 변경됐습니다. 다시 확인하세요.')
            elif self.action=='STROKE':p=_incoming.pop(self.scene.as_pointer())
            else:p=vr.proposal(self.scene,[list(self.scene.cursor.location)],self.action,entity_id=self.scene.bc_environment.veg_selected)
            p['validate']();self._proposal=p
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'식생 '+p['report']['action'],runtime.diagnostics())
            self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._run();self.scene.bc_environment.busy=True;_active.add(self)
            if bpy.app.background:
                for _ in self._steps:pass
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}
    def _run(self):
        from building_creator.blender.village_runtime import commit_steps
        p=self._proposal
        yield from commit_steps(self.scene,load_environment(self.scene),p['environment'],load_city(self.scene),p['city'],input_validator=p['validate'],cancelled=self._task.cancelled.is_set,progress=self._task.report)
        _drafts.pop(self.scene.as_pointer(),None)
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
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self.scene.bc_environment.busy=False
        if outcome=='SUCCESS' and getattr(self,'_proposal',{}).get('report',{}).get('action')=='EDIT':
            from building_creator.blender.vegetation_runtime import refresh_pick
            refresh_pick(self.scene)
        if outcome!='SUCCESS':_drafts.pop(self.scene.as_pointer(),None)
        from building_creator.blender.vegetation_runtime import message
        self.scene.bc_environment.message=error or message(self._proposal['report'])
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:
                if a.type=='VIEW_3D':a.tag_redraw()
    def cancel(self,context):
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED','식생 획 취소 · 문서·자원 복원')

CLASSES=(BC_OT_vegetation,)
