"""Explicit parcel yard previews and combined atomic publication."""
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city

_active=set()
_drafts={}


def inputs(scene):
    from building_creator.blender.yard_runtime import inputs as read
    return read(scene)


def state(scene):return tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))


def cancel_all():
    for job in tuple(_active):job.cancel(bpy.context)
    _drafts.clear()
    from building_creator.operators.environment import _previews
    for key in list(_previews):
        if _previews[key].get('owner')=='YARD':_previews.pop(key)
    clear_handler()


class BC_OT_yard(bpy.types.Operator):
    bl_idname='building_creator.yard_edit'
    bl_label='마당 포장 편집'
    bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('PREVIEW','APPLY','CANCEL','LOAD')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self._scene=context.scene;self._timer=None;self._guard=None;self._steps=None;self._task=None
        try:
            from building_creator.operators.environment import _previews,_preview
            key=self._scene.as_pointer()
            if self.action=='LOAD':
                from building_creator.core.yards import selected
                from building_creator.core.industrial_clearance import KEY,zones
                from building_creator.core.frames import point
                import math
                s=self._scene.bc_environment;env=load_environment(self._scene);p=env.data['parcels'][s.yard_parcel_id];y=selected(p.get('yard'),s.yard_selection_id);v=y.get('extensions',{}).get(KEY)
                zones(v);frame=env.data['frames'][p['frame_id']]
                s.industrial_site_id=v['site_id'];s.industrial_gate_id=v['gate_id'];s.industrial_turn_center=point(frame,v['turn_center'])[:2];s.industrial_loading_center=point(frame,v['loading_center'])[:2]
                s.industrial_turn_radius=v['turn_radius'];s.industrial_loading_length=v['loading_length'];s.industrial_loading_width=v['loading_width'];s.industrial_loading_yaw=math.degrees(v['loading_yaw']+frame['yaw']);s.message='선택 마당의 운용 공간 입력을 불러왔습니다. 문서·형상은 유지합니다.'
                from building_creator.core.industrial_service import record
                connection=record(v)
                if connection:
                    s.service_entry_side=connection['entry_side'];s.service_loading_side=connection['loading_side'];s.service_entry_radius=connection['entry_radius'];s.service_loading_radius=connection['loading_radius'];s.service_margin=connection['margin']
                    s.service_loading_motion=connection['loading_motion'] if connection['version']=='1.1.0' else 'FORWARD'
                return {'FINISHED'}
            if self.action=='CANCEL':
                _drafts.pop(key,None)
                if _previews.get(key,{}).get('owner')=='YARD':_previews.pop(key)
                clear_handler()
                self._scene.bc_environment.message='마당 포장 미리보기 취소 · 원래 장면 유지'
                return {'FINISHED'}
            if self.action=='PREVIEW':
                if key in _previews and _previews[key].get('owner')!='YARD':raise ValueError('다른 미리보기를 먼저 확정하거나 취소하세요.')
                from building_creator.blender.yard_runtime import proposal as propose,preview
                _drafts.pop(key,None);_previews.pop(key,None)
                proposal=propose(self._scene)
                preview(self._scene,proposal)
                _drafts[key]={'before':state(self._scene),'proposal':proposal,'inputs':inputs(self._scene)}
                self._scene.bc_environment.message='마당 포장 미리보기 · 대상 마당·경계·재질을 확인하고 확정 또는 취소하세요.'
                return {'FINISHED'}
            if self.action=='APPLY':
                draft=_drafts.get(key)
                if not draft or (draft['before']!=state(self._scene) or draft['inputs']!=inputs(self._scene)):raise ValueError('장면 문서가 변경됐습니다. 마당 포장 미리보기를 다시 만드세요.')
                proposal=draft['proposal'];proposal['validate']()
            self._proposal=proposal;self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'마당 포장 '+self.action,runtime.diagnostics())
            self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._run()
            self._scene.bc_environment.busy=True;_active.add(self)
            if bpy.app.background:
                for _ in self._steps:pass
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window)
            context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:
            self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}

    def _run(self):
        from building_creator.blender.village_runtime import commit_steps
        p=self._proposal
        yield from commit_steps(self._scene,load_environment(self._scene),p['environment'],load_city(self._scene),p['city'],
            material_sources=p.get('material_sources'),input_validator=p.get('validate'),accepted_copies=p.get('accepted'),
            cancelled=self._task.cancelled.is_set,progress=self._task.report)
        _drafts.pop(self._scene.as_pointer(),None)
        from building_creator.operators.environment import _previews
        if _previews.get(self._scene.as_pointer(),{}).get('owner')=='YARD':_previews.pop(self._scene.as_pointer())
        clear_handler()

    def modal(self,context,event):
        if event.type=='ESC' and event.value=='PRESS':self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER':return {'PASS_THROUGH'}
        try:next(self._steps)
        except StopIteration:self._finish(context,'SUCCESS');return {'FINISHED'}
        except Exception as exc:
            self._finish(context,'CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc));return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _finish(self,context,outcome,error=''):
        _active.discard(self)
        if outcome!='SUCCESS':
            _drafts.pop(self._scene.as_pointer(),None)
            from building_creator.operators.environment import _previews
            if _previews.get(self._scene.as_pointer(),{}).get('owner')=='YARD':_previews.pop(self._scene.as_pointer())
            clear_handler()
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self._scene.bc_environment.busy=False;self._scene.bc_environment.message=error or ('마당 포장 반영 완료' if outcome=='SUCCESS' else '마당 포장 원복')

    def cancel(self,context):
        if not getattr(self,'_scene',None):return
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED')


def clear_handler():
    from building_creator.operators import environment
    if not environment._previews and environment._handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(environment._handler,'WINDOW');environment._handler=None
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type=='VIEW_3D':area.tag_redraw()


CLASSES=(BC_OT_yard,)
