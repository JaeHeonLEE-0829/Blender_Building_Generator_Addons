"""Explicit polygon boundary previews and combined atomic publication."""
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city

_active=set()
_drafts={}


def inputs(scene):
    s=scene.bc_environment
    return (s.region_selection_id,s.parcel_selection_id,s.parcel_operation,s.parcel_shape,s.parcel_name,tuple(s.parcel_center),s.parcel_width,s.parcel_depth,s.parcel_top_width,s.parcel_yaw,s.parcel_polygon,s.parcel_index,tuple(s.parcel_position),s.parcel_merge_selection_id,s.parcel_cut_edge_a,s.parcel_cut_edge_b,s.parcel_cut_t_a,s.parcel_cut_t_b,s.frontage_road_id,s.frontage_first,s.frontage_last,s.frontage_side,s.frontage_offset,s.frontage_count,s.frontage_width,s.frontage_depth,s.frontage_setback,s.frontage_gap,s.frontage_boundary,s.frontage_entry,s.parcel_joint_ids,s.water_edge_id)


def state(scene):return tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))


def cancel_all():
    for job in tuple(_active):job.cancel(bpy.context)
    _drafts.clear()
    from building_creator.operators.environment import _previews
    for key in list(_previews):
        if _previews[key].get('owner')=='PARCEL':_previews.pop(key)
    clear_handler()


class BC_OT_parcel(bpy.types.Operator):
    bl_idname='building_creator.parcel_boundary'
    bl_label='필지 편집'
    bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('PREVIEW','APPLY','CANCEL')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self._scene=context.scene;self._timer=None;self._guard=None;self._steps=None;self._task=None
        try:
            from building_creator.operators.environment import _previews,_preview
            key=self._scene.as_pointer()
            if self.action=='CANCEL':
                _drafts.pop(key,None)
                if _previews.get(key,{}).get('owner')=='PARCEL':_previews.pop(key)
                clear_handler()
                self._scene.bc_environment.message='필지 미리보기 취소 · 원래 장면 유지'
                return {'FINISHED'}
            if self.action=='PREVIEW':
                if key in _previews and _previews[key].get('owner')!='PARCEL':raise ValueError('다른 미리보기를 먼저 확정하거나 취소하세요.')
                _drafts.pop(key,None);_previews.pop(key,None)
                proposal=None
            if self.action=='APPLY':
                draft=_drafts.get(key)
                if not draft or (draft['before']!=state(self._scene) or draft['inputs']!=inputs(self._scene)):raise ValueError('장면 문서가 변경됐습니다. 필지 미리보기를 다시 만드세요.')
                proposal=draft['proposal']
                if proposal.get('blocked'):raise ValueError('부적합 후보가 있습니다. 전체 신규 생성을 차단합니다. 입력을 수정하고 다시 미리보기하세요.')
                proposal['validate']()
            self._proposal=proposal;self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'필지 '+self.action,runtime.diagnostics())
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
        if self.action=='PREVIEW':
            from building_creator.blender.parcel_runtime import proposal_steps,preview
            p=yield from proposal_steps(self._scene,self._task.cancelled.is_set)
            if self._task.cancelled.is_set():
                from building_creator.application.services.transaction import Cancelled
                raise Cancelled('필지 미리보기 취소')
            preview(self._scene,p)
            _drafts[self._scene.as_pointer()]={'before':state(self._scene),'proposal':p,'inputs':inputs(self._scene)}
            return
        from building_creator.blender.village_runtime import commit_steps
        p=self._proposal
        source=p['source_environment'] if 'source_environment' in p else load_environment(self._scene)
        source_city=p['source_city'] if 'source_city' in p else load_city(self._scene)
        yield from commit_steps(self._scene,source,p['environment'],source_city,p['city'],
            material_sources=p.get('material_sources'),input_validator=p.get('validate'),accepted_copies=p.get('accepted'),
            cancelled=self._task.cancelled.is_set,progress=self._task.report,prepared_environment=p.get('preparation'))
        if p['report'][0]['after']:
            s=self._scene.bc_environment;s.parcel_selection_id=p['report'][0]['parcel_id']
            s.parcel_index=min(s.parcel_index,len(p['report'][0]['after']['polygon']))
            from building_creator.blender.property_groups.environment import parcel_point_changed
            parcel_point_changed(s,bpy.context)
        _drafts.pop(self._scene.as_pointer(),None)
        from building_creator.operators.environment import _previews
        if _previews.get(self._scene.as_pointer(),{}).get('owner')=='PARCEL':_previews.pop(self._scene.as_pointer())
        clear_handler()

    def modal(self,context,event):
        from building_creator.ui.preset_browser import captures_event
        if event.type!='TIMER' and captures_event(context,event):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS':self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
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
            if _previews.get(self._scene.as_pointer(),{}).get('owner')=='PARCEL':_previews.pop(self._scene.as_pointer())
            clear_handler()
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self._scene.bc_environment.busy=False;self._scene.bc_environment.message=error or (('필지 미리보기 · 대상·ID·차단 이유를 확인하고 확정 또는 취소하세요.' if self.action=='PREVIEW' else '필지 반영 완료') if outcome=='SUCCESS' else '필지 원복')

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


class BC_OT_parcel_joint(bpy.types.Operator):
    bl_idname='building_creator.parcel_joint_target'
    bl_label='공유 담장 공동 대응 대상'
    bl_options={'INTERNAL'}
    parcel_id:bpy.props.StringProperty()
    action:bpy.props.EnumProperty(items=[('TOGGLE','선택/제외',''),('CLEAR','목록 비우기','')],default='TOGGLE')
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        import json
        s=context.scene.bc_environment
        if s.busy or generation_running():return {'CANCELLED'}
        try:
            values=json.loads(s.parcel_joint_ids)
            if self.action=='CLEAR':values=[]
            elif self.parcel_id in values:values.remove(self.parcel_id)
            else:
                from building_creator.core.shared_boundary_topology import joint_neighbors
                e=load_environment(context.scene);sources=[s.parcel_selection_id]+([s.parcel_merge_selection_id] if s.parcel_operation=='MERGE' else [])
                if e is None or self.parcel_id not in joint_neighbors(e.data,sources):raise ValueError('선택한 필지는 현재 공유 담장의 공동 대상이 아닙니다. 입력을 다시 확인하세요.')
                values.append(self.parcel_id)
            s.parcel_joint_ids=json.dumps(sorted(set(values)))
            _drafts.pop(context.scene.as_pointer(),None)
            from building_creator.operators.environment import _previews
            if _previews.get(context.scene.as_pointer(),{}).get('owner')=='PARCEL':_previews.pop(context.scene.as_pointer())
            clear_handler();return {'FINISHED'}
        except (ValueError,TypeError) as exc:self.report({'WARNING'},str(exc));return {'CANCELLED'}


CLASSES=(BC_OT_parcel,BC_OT_parcel_joint)
