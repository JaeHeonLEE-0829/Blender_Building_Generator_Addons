"""Modal generation keeps pure planning off the UI thread and batches scene writes."""
from concurrent.futures import ThreadPoolExecutor
import bpy
from bpy.props import BoolProperty
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.adapters.assets import registry,source_snapshots
from building_creator.blender.property_groups.settings import parameter_values,synchronize
from building_creator.application.services.building import BuildingService
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.profiles.authoring import create_blueprint
from building_creator.operators.building import selected_id,authoring_scene

_active=set()


def cancel_all():
    for operator in tuple(_active):
        operator.cancel(bpy.context)


class BC_OT_generate(bpy.types.Operator):
    bl_idname='building_creator.generate'
    bl_label='Generate building / 건물 생성'
    bl_options={'REGISTER','UNDO','BLOCKING'}
    new_building: BoolProperty(default=False,options={'SKIP_SAVE'})

    def execute(self,context):
        if _active:
            self.report({'WARNING'},'Building generation is already running / 건물 생성이 이미 진행 중입니다')
            return {'CANCELLED'}
        bid=selected_id(context); self._scene=authoring_scene(context,bid)
        if self._scene is not context.scene:
            context.window.scene=self._scene
        settings=self._scene.bc_settings
        self._diag=runtime.diagnostics(); self._cancelled=False; self._steps=None; self._guard=None
        self._pool=None; self._timer=None
        try:
            if self.new_building:
                blueprint=create_blueprint(settings.profile,seed=settings.seed); self._previous=None
            else:
                bid=selected_id(context); blueprint=load_blueprint(bid); self._previous=load_plan(bid)
                if blueprint is None or self._previous is None:
                    raise ValueError('No editable building')
                svc=runtime.service(self._scene)
                if svc.health(blueprint,self._previous):
                    raise ValueError('Resolve external edits or missing bindings first')
                blueprint=blueprint.edited(lambda d:d['parameters'].update(parameter_values(settings,d['parameters'])))
            self._context=self._diag.job(self._diag.operation(blueprint.building_id))
            assets=registry()
            pure=BuildingService(None,self._diag,assets=assets,asset_realizations=source_snapshots(assets))
            self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-plan')
            self._future=self._pool.submit(pure.prepare,blueprint,self._previous)
            self._timer=context.window_manager.event_timer_add(.03,window=context.window)
            context.window_manager.modal_handler_add(self)
            _active.add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self._finish(context)
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}

    def modal(self,context,event):
        if context.scene != self._scene:
            self.cancel(context)
            return {'CANCELLED'}
        if event.type=='ESC':
            self._cancelled=True
            if self._steps is None:
                self._future.cancel(); self._finish(context)
                return {'CANCELLED'}
        if event.type!='TIMER':
            return {'RUNNING_MODAL'}
        try:
            if self._steps is None:
                if not self._future.done():
                    return {'RUNNING_MODAL'}
                self._blueprint,plan,changes=self._future.result()
                self._guard=runtime.MutationGuard(); self._guard.__enter__()
                transaction=BuildingTransaction(BlenderExecutionAdapter(context.scene),self._diag)
                self._steps=transaction.execute_steps(self._blueprint,self._previous,plan,changes,self._context,
                                                      cancelled=lambda:self._cancelled)
            progress=next(self._steps)
            context.scene.bc_settings.last_message=f"{progress['applied']} / {progress['requested']}"
        except StopIteration:
            synchronize(context.scene.bc_settings,self._blueprint)
            self._finish(context); return {'FINISHED'}
        except Exception as exc:
            self._diag.report('BC.GEN.OPERATION_FAILED',getattr(exc,'diagnostic_context',self._context),
                              actual=type(exc).__name__,cause=getattr(exc,'diagnostic_id',None),details={'message':str(exc)})
            self.report({'ERROR'},str(exc)); self._finish(context); return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _finish(self,context):
        _active.discard(self)
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer); self._timer=None
        if self._pool is not None:
            self._pool.shutdown(wait=False,cancel_futures=True); self._pool=None
        if self._guard is not None:
            self._guard.__exit__(None,None,None); self._guard=None

    def cancel(self,context):
        self._cancelled=True
        try:
            if self._steps is not None:
                try:
                    while True:
                        next(self._steps)
                except StopIteration:
                    return
                except Exception as exc:
                    self._diag.report('BC.GEN.CANCELLED',self._context,actual=type(exc).__name__,severity='WARNING')
            else:
                self._future.cancel()
        finally:
            self._finish(context)
