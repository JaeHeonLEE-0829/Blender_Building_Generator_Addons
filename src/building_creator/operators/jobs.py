"""Responsive main-thread jobs with pure planning and transactional cancellation."""
from concurrent.futures import ThreadPoolExecutor, CancelledError
import time
import bpy
from bpy.props import BoolProperty
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.adapters.assets import registry,source_snapshot_steps
from building_creator.blender.property_groups.settings import parameter_values,synchronize
from building_creator.application.services.building import BuildingService
from building_creator.application.services.transaction import BuildingTransaction,Cancelled
from building_creator.profiles.authoring import create_blueprint
from building_creator.operators.building import selected_id,authoring_scene
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import new_id

_active=set()


def generation_running():
    return bool(_active)


def cancel_all():
    for operator in tuple(_active):
        operator.cancel(bpy.context)


class BC_OT_job_status(bpy.types.Operator):
    """Keep the existing command available through the current task monitor."""
    bl_idname='building_creator.job_status'
    bl_label='Generation progress / 생성 진행도'
    bl_options={'INTERNAL'}

    def invoke(self,context,event):
        return context.window_manager.invoke_popup(self,width=420)

    def draw(self,context):
        from building_creator.ui.panels.tasks import draw_summary
        draw_summary(self.layout,context)

    def execute(self,context):
        return {'FINISHED'}


class BC_OT_cancel_job(bpy.types.Operator):
    bl_idname='building_creator.cancel_job'
    bl_label='Cancel generation / 생성 취소'

    def execute(self,context):
        runtime.monitor.cancel()
        return {'FINISHED'}


def _prepare(profile,seed,bid,blueprint,previous,assets,snapshots,diagnostics,task):
    """Only copied values enter the worker; no Blender objects or operator references."""
    if task.cancelled.is_set():
        raise Cancelled('Operation cancelled')
    if blueprint is None:
        task.report('INPUT')
        blueprint=create_blueprint(profile,seed=seed,building_id=bid)
    pure=BuildingService(None,diagnostics,assets=assets,asset_realizations=snapshots)
    return pure.prepare(blueprint,previous,progress=task.report,cancelled=task.cancelled.is_set)


class BC_OT_generate(bpy.types.Operator):
    bl_idname='building_creator.generate'
    bl_label='Generate building / 건물 생성'
    bl_options={'REGISTER','UNDO'}
    new_building: BoolProperty(default=False,options={'SKIP_SAVE'})

    def execute(self,context):
        if _active:
            self.report({'WARNING'},'Building generation is already running / 건물 생성이 진행 중입니다')
            return {'CANCELLED'}
        self._timer=None; self._pool=None; self._guard=None; self._future=None
        self._task=None; self._steps=None; self._last_redraw=0
        try:
            bid=selected_id(context)
            self._scene=authoring_scene(context,bid)
            if self._scene is not context.scene:
                context.window.scene=self._scene
            settings=self._scene.bc_settings
            self._profile,self._seed=settings.profile,settings.seed
            self._bid=new_id('bldg') if self.new_building else bid
            self._diag=runtime.diagnostics()
            self._context=self._diag.job(self._diag.operation(self._bid))
            title=('새 건물 생성 / Create ' if self.new_building else '건물 수정 / Update ')+settings.profile
            self._task=runtime.monitor.begin(self._context,title,self._diag)
            self._guard=runtime.MutationGuard(); self._guard.__enter__()
            self._steps=self._run(settings)
            self._timer=context.window_manager.event_timer_add(.03,window=context.window)
            context.window_manager.modal_handler_add(self)
            _active.add(self)
            self._redraw(context,force=True)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self._failed(exc)
            self._finish(context)
            return {'CANCELLED'}

    def _check_cancel(self):
        if self._task.cancelled.is_set():
            raise Cancelled('Operation cancelled')

    def _run(self,settings):
        task=self._task
        task.report('INPUT')
        yield
        self._check_cancel()
        blueprint=None; previous=None
        adapter=BlenderExecutionAdapter(self._scene)
        if not self.new_building:
            blueprint=load_blueprint(self._bid); previous=load_plan(self._bid)
            if blueprint is None or previous is None:
                raise ValueError('No editable building')
            task.report('PREFLIGHT')
            steps=adapter.bindings_steps(self._bid)
            while True:
                self._check_cancel()
                try:
                    completed,total=next(steps)
                    task.report('PREFLIGHT',completed,total)
                    yield
                except StopIteration as done:
                    bindings=done.value
                    break
            issues=reconcile(previous,bindings)
            if previous.input_hash!=blueprint.hash:
                issues.append(('BC.RECONCILIATION.SOURCE_MISMATCH',None,blueprint.hash,previous.input_hash))
            for code,cid,expected,actual in issues:
                self._diag.report(code,self._context.child(component_id=cid),expected=expected,actual=actual)
            if issues:
                raise ValueError('Resolve external edits or missing bindings first / 외부 편집 또는 누락을 먼저 해결하세요')
            blueprint=blueprint.edited(lambda d:d['parameters'].update(parameter_values(settings,d['parameters'])))
        task.report('CAPTURE_ASSETS')
        yield
        self._check_cancel()
        assets=registry(); captures=source_snapshot_steps(assets)
        while True:
            self._check_cancel()
            try:
                count=next(captures)
                task.report('CAPTURE_ASSETS',count)
                yield
            except StopIteration as done:
                snapshots=done.value
                break
        self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-plan')
        self._future=self._pool.submit(_prepare,self._profile,self._seed,self._bid,blueprint,previous,
                                       assets,snapshots,self._diag,task)
        while not self._future.done():
            yield
        self._check_cancel()
        self._blueprint,plan,changes=self._future.result()
        yield from BuildingTransaction(adapter,self._diag).execute_steps(
            self._blueprint,previous,plan,changes,self._context,
            cancelled=task.cancelled.is_set,progress=task.report)
        synchronize(settings,self._blueprint)
        if self.new_building:
            root=next((o for o in self._scene.objects if o.get('bc_building_id')==self._bid
                       and o.get('bc_semantic')=='BUILDING.MASSING'),None)
            if root is not None:
                for obj in self._scene.objects:
                    if obj.select_get():
                        obj.select_set(False)
                root.select_set(True)
                self._scene.view_layers[0].objects.active=root
        task.finish('SUCCESS')
        settings.last_message='생성 완료 · 검증 및 저장 완료 / Generated, verified and saved'

    def modal(self,context,event):
        if self._steps is None:
            return {'CANCELLED'}
        if context.scene!=self._scene:
            self.cancel(context)
            return {'CANCELLED'}
        if event.type=='ESC':
            self._task.request_cancel()
            return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:
            return {'PASS_THROUGH'}
        started=time.monotonic()
        stage=self._task.snapshot()['stage']
        try:
            next(self._steps)
        except StopIteration:
            self._finish(context)
            return {'FINISHED'}
        except Exception as exc:
            self._failed(exc)
            self._finish(context)
            return {'CANCELLED'}
        finally:
            self._task.slow_call(stage,time.monotonic()-started)
        self._redraw(context)
        return {'RUNNING_MODAL'}

    def _failed(self,exc):
        receipt=getattr(exc,'receipt',{})
        cancelled=isinstance(exc,(Cancelled,CancelledError)) or receipt.get('outcome')=='CANCELLED'
        if self._task is not None:
            state='CANCELLED' if cancelled else ('ROLLED_BACK' if receipt.get('outcome')=='ROLLED_BACK' else 'FAILED')
            self._task.finish(state,str(exc))
        if not cancelled:
            if hasattr(self,'_context'):
                self._diag.report('BC.GEN.OPERATION_FAILED',getattr(exc,'diagnostic_context',self._context),
                    actual=type(exc).__name__,cause=getattr(exc,'diagnostic_id',None),details={'message':str(exc)})
            self.report({'ERROR'},str(exc))

    def _redraw(self,context,force=False):
        now=time.monotonic()
        if force or now-self._last_redraw>=.15:
            self._last_redraw=now
            if self._task is not None:
                task=self._task.snapshot()
                settings=self._scene.bc_settings
                settings.job_running=generation_running()
                settings.job_status=task['state']+' · '+task['stage']
                total=task.get('total'); done=task.get('completed')
                settings.job_progress=min(1,done/total) if total and done is not None else float(task['state']=='SUCCESS')
            for window in context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type=='VIEW_3D':
                        area.tag_redraw()

    def _finish(self,context):
        _active.discard(self)
        self._steps=None
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer); self._timer=None
        if self._pool is not None:
            self._pool.shutdown(wait=False,cancel_futures=True); self._pool=None
        if self._guard is not None:
            self._guard.__exit__(None,None,None); self._guard=None
        self._redraw(context,force=True)

    def cancel(self,context):
        """Load/unregister must finish rollback before Blender releases the scene."""
        if self._task is None:
            return
        self._task.request_cancel()
        try:
            if self._future is not None and not self._future.done():
                self._task.finish('CANCELLED','계획 계산 취소 · 장면 변경 없음')
                return
            if self._steps is not None:
                while True:
                    next(self._steps)
        except StopIteration:
            pass
        except Exception as exc:
            self._failed(exc)
        finally:
            self._finish(context)
