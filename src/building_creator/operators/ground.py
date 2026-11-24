"""Explicit editable ground copy, preview, publication and edit acceptance."""
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city

_active=set()
_drafts={}


def state(scene):return tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))


def cancel_all():
    for job in tuple(_active):job.cancel(bpy.context)
    _drafts.clear()
    from building_creator.operators.environment import _previews
    for key in list(_previews):
        if _previews[key].get('owner')=='GROUND':_previews.pop(key)


class BC_OT_ground(bpy.types.Operator):
    bl_idname='building_creator.ground_copy'
    bl_label='외부 지면의 편집용 복사본'
    bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('PREVIEW','CONFORM','APPLY','CANCEL','ACCEPT','RESOURCES')])
    offset:bpy.props.FloatVectorProperty(name='복사본 이동 (m)',size=3,subtype='TRANSLATION')
    include_resources:bpy.props.BoolProperty(name='정적 재질·이미지의 독립 저장 원본 포함',default=True,description='Blender5.2 정적 셰이더와 실제 RGBA 이미지·UV를 문서에 보존합니다. 지원하지 않는 의존성은 이유를 표시하고 차단합니다.')

    def invoke(self,context,event):
        if self.action=='PREVIEW':
            self._scene=context.scene;self._task=None;self._steps=None;self._timer=None;self._guard=None
            return context.window_manager.invoke_props_dialog(self,width=460)
        return self.execute(context)

    def draw(self,context):
        self.layout.label(text='지정한 외부 지면의 현재 평가 결과를 독립 복사합니다.')
        self.layout.label(text='원본 메시·변환·재질·연결·표시는 유지합니다.')
        self.layout.prop(self,'offset');self.layout.label(text='같은 위치에서 겹치면 원본 표시는 사용자가 직접 조정하세요.')
        self.layout.prop(self,'include_resources')

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self._scene=context.scene;self._timer=None;self._guard=None;self._steps=None;self._task=None
        try:
            from building_creator.operators.environment import _previews,_preview
            key=self._scene.as_pointer()
            if self.action=='CANCEL':
                _drafts.pop(key,None)
                if _previews.get(key,{}).get('owner')=='GROUND':_previews.pop(key)
                return {'FINISHED'}
            if self.action in ('PREVIEW','CONFORM'):
                if key in _previews and _previews[key].get('owner')!='GROUND':raise ValueError('다른 미리보기를 먼저 확정하거나 취소하세요.')
                from building_creator.blender.ground_runtime import copy_proposal,conform_proposal
                proposal=conform_proposal(self._scene,self._scene.bc_environment.ground) if self.action=='CONFORM' else copy_proposal(self._scene,self._scene.bc_environment.ground,tuple(self.offset),include_resources=self.include_resources)
                _preview(self._scene,proposal['environment']);_previews[key]['owner']='GROUND'
                _previews[key]['affected_bounds']=proposal.get('affected_bounds',[])
                _drafts[key]={'before':state(self._scene),'proposal':proposal}
                if self.action=='CONFORM':
                    r=proposal['report'];self._scene.bc_environment.message='보호 경계 지형 전환 미리보기 · 높이·건물·도로·식생 유지\n지형: '+r['ground_id']+'\n'+'\n'.join('대지: '+key for key in r['site_ids'])+'\n'+'\n'.join('변경 지형 ID: '+key for key in r['changed_components'])
                else:self._scene.bc_environment.message='편집용 복사 미리보기 · 원본 유지 · 확정 또는 취소하세요.'
                return {'FINISHED'}
            if self.action=='APPLY':
                draft=_drafts.get(key)
                if not draft or draft['before']!=state(self._scene):raise ValueError('장면 문서가 변경됐습니다. 지면 복사 미리보기를 다시 만드세요.')
                proposal=draft['proposal'];proposal['validate']()
            else:
                from building_creator.blender.ground_runtime import accept_proposal
                proposal=accept_proposal(self._scene,context.active_object,capture_resources=self.action=='RESOURCES')
            self._proposal=proposal;self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'편집용 지면 '+self.action,runtime.diagnostics())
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
        if _previews.get(self._scene.as_pointer(),{}).get('owner')=='GROUND':_previews.pop(self._scene.as_pointer())
        if p.get('ground_id'):
            from building_creator.blender.adapters.environment import load_environment_plan
            cid=next(e.component_id for e in load_environment_plan(self._scene).components if e.geometry_value('ground_id')==p['ground_id'])
            obj=next(o for o in self._scene.objects if o.get('bc_environment_component')==cid)
            self._scene.bc_environment.ground=obj
            self._scene.bc_environment.village='SCENE'
            for other in self._scene.objects:other.select_set(other==obj)
            self._scene.view_layers[0].objects.active=obj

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
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self._scene.bc_environment.busy=False;self._scene.bc_environment.message=error or ('편집용 지면 반영 완료' if outcome=='SUCCESS' else '지면 작업 원복')

    def cancel(self,context):
        if not getattr(self,'_scene',None):return
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED')


CLASSES=(BC_OT_ground,)
