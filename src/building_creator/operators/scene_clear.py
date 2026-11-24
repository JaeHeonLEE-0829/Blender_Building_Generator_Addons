"""Explicit, monitored scene reset with transaction rollback and native Undo."""
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.scene_clear import SceneClearAdapter,targets
from building_creator.application.commands.scene_clear import clear_plans
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.core.values import new_id
from building_creator.operators import jobs

class BC_OT_clear_scene(bpy.types.Operator):
    bl_idname='building_creator.clear_scene'
    bl_label='현재 장면 전체 초기화 / Clear generated buildings'
    bl_description='현재 장면의 관리 건물·조경·도시 배치를 제거합니다. 분리한 부품과 직접 만든 오브젝트, 다른 장면, 저장 프리셋은 보존하며 Ctrl+Z로 복구할 수 있습니다'
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return not jobs.generation_running() and not context.scene.bc_city.active and not (
            context.scene.get('bc_preview') or context.scene.get('bc_city_design_id'))

    def invoke(self,context,event):
        self._count=len(targets(context.scene))
        return context.window_manager.invoke_props_dialog(self,width=470,confirm_text='이 장면 초기화')

    def draw(self,context):
        box=self.layout.box()
        box.label(text='현재 장면: '+context.scene.name,icon='ERROR')
        box.label(text=f'관리 오브젝트 {len(targets(context.scene))}개를 장면에서 제거합니다.')
        box.label(text='잠금·직접 수정한 관리 부품도 대상에 포함됩니다.')
        self.layout.label(text='분리한 부품 · 직접 만든 오브젝트 · 다른 장면은 보존합니다.')
        self.layout.label(text='도시 목록과 편집 설정 초기화 · 저장한 전체 프리셋은 보존')
        self.layout.label(text='Ctrl+Z로 복구할 수 있습니다. 진행 중 Esc는 전체 작업을 취소합니다.')

    def execute(self,context):
        if not self.poll(context):return {'CANCELLED'}
        self._scene=context.scene;self._steps=None;self._timer=None;self._task=None;self._guard=None
        try:
            adapter=SceneClearAdapter(self._scene)
            if not adapter.members and not adapter.city and not self._scene.bc_settings.building_id:
                self.report({'INFO'},'초기화할 건물이 없습니다 / No generated buildings');return {'CANCELLED'}
            owner=new_id('bldg');document,before,after,changes=clear_plans(owner,adapter.members)
            diag=runtime.diagnostics();ctx=diag.operation(owner)
            self._task=runtime.monitor.begin(ctx,'현재 장면 초기화 / Clear generated buildings',diag)
            self._guard=runtime.MutationGuard();self._guard.__enter__()
            self._steps=BuildingTransaction(adapter,diag).execute_steps(document,before,after,changes,ctx,
                cancelled=self._task.cancelled.is_set,progress=self._task.report)
            self._timer=context.window_manager.event_timer_add(.03,window=context.window)
            jobs._active.add(self);context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.report({'ERROR'},str(exc));self._finish(context);return {'CANCELLED'}

    def _finish(self,context):
        jobs._active.discard(self);self._steps=None
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        for window in context.window_manager.windows:
            for area in window.screen.areas:area.tag_redraw()

    def _fail(self,exc):
        receipt=getattr(exc,'receipt',{})
        state='CANCELLED' if receipt.get('outcome')=='CANCELLED' else 'ROLLED_BACK' if receipt.get('rollback',{}).get('succeeded') else 'FAILED'
        self._task.finish(state,str(exc))
        if state!='CANCELLED':self.report({'ERROR'},str(exc))

    def modal(self,context,event):
        if self._steps is None:return {'CANCELLED'}
        if event.type=='ESC' or context.scene!=self._scene:self._task.request_cancel()
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
        try:next(self._steps)
        except StopIteration:
            self._task.finish('SUCCESS');self._finish(context);return {'FINISHED'}
        except Exception as exc:
            self._fail(exc);self._finish(context);return {'CANCELLED'}
        for area in context.screen.areas:area.tag_redraw()
        return {'RUNNING_MODAL'}

    def cancel(self,context):
        if not self._task:return
        self._task.request_cancel()
        try:
            while self._steps is not None:next(self._steps)
        except StopIteration:self._task.finish('CANCELLED')
        except Exception as exc:self._fail(exc)
        finally:self._finish(context)
