"""Responsive main-thread jobs with pure planning and transactional cancellation."""
from concurrent.futures import ThreadPoolExecutor, CancelledError
from copy import deepcopy
import time
import bpy
from bpy.props import BoolProperty,EnumProperty,StringProperty
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.adapters.assets import registry,source_snapshot_steps
from building_creator.blender.property_groups.settings import parameter_values,synchronize
from building_creator.application.services.building import BuildingService
from building_creator.application.services.transaction import BuildingTransaction,Cancelled
from building_creator.profiles.authoring import create_blueprint
from building_creator.operators.building import selected_id,authoring_scene
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import new_id,canonical_json

_active=set()
# Leave margin below the user's 100–150ms frame tolerance while avoiding a
# separate timer round-trip for every tiny observation/mutation batch.
_SLICE_SECONDS=.070


def generation_running(*,exclude_look=False,exclude_compositor=False):
    if not exclude_compositor:
        from building_creator.blender.compositor_runtime import busy as compositor_busy
        if compositor_busy():return True
    from building_creator.operators.bridges import _active as bridge_jobs
    if bridge_jobs:return True
    from building_creator.operators.water_network import _active as water_jobs
    if water_jobs:return True
    if not exclude_look:
        from building_creator.blender.look_runtime import _drafts as look_drafts
        if look_drafts:return True
    from building_creator.operators.utility_connections import _active as utility_jobs
    if utility_jobs:return True
    from building_creator.operators.road_crossings import _active as crossing_jobs
    from building_creator.operators.facilities import _active as facility_jobs
    from building_creator.operators.yards import _active as yard_jobs
    if crossing_jobs or facility_jobs or yard_jobs:return True
    from building_creator.operators.parcel_movement import _active as movement_jobs
    if movement_jobs:return True
    from building_creator.operators.fences import _active as fence_jobs
    if fence_jobs:return True
    from building_creator.operators.road_junctions import _active as junction_jobs
    if junction_jobs:return True
    from building_creator.operators.roads import _active as road_jobs
    if road_jobs:return True
    from building_creator.operators.vegetation import _active as vegetation_jobs
    if vegetation_jobs:return True
    from building_creator.operators.city_jobs import running
    from building_creator.operators.environment import _active as environment_jobs
    from building_creator.operators.village import _active as village_jobs
    from building_creator.operators.ground import _active as ground_jobs
    from building_creator.operators.regions import _active as region_jobs
    from building_creator.operators.parcels import _active as parcel_jobs
    from building_creator.operators.parcel_layout import _active as layout_jobs
    return bool(layout_jobs) or bool(parcel_jobs) or bool(_active) or running() or bool(environment_jobs) or bool(village_jobs) or bool(ground_jobs) or bool(region_jobs)


def cancel_all():
    for operator in tuple(_active):
        operator.cancel(bpy.context)


def _verify_previous(blueprint,previous,bindings,diagnostics,task):
    issues=reconcile(previous,bindings)
    if previous.input_hash!=blueprint.hash:
        issues.append(('BC.RECONCILIATION.SOURCE_MISMATCH',None,blueprint.hash,previous.input_hash))
    for code,cid,expected,actual in issues:
        diagnostics.report(code,task.context.child(component_id=cid),expected=expected,actual=actual)
    if issues:raise ValueError('Resolve external edits or missing bindings first / 외부 편집 또는 누락을 먼저 해결하세요')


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


def _prepare(profile,seed,bid,blueprint,previous,assets,snapshots,diagnostics,task,cache,values,preview_mode,bindings,
             target_profile='',preset=None,kit_component='',kit_module='',edit_payload=''):
    """Only copied values enter the worker; no Blender objects or operator references."""
    if task.cancelled.is_set():
        raise Cancelled('Operation cancelled')
    if blueprint is None:
        task.report('INPUT')
        blueprint=create_blueprint(profile,seed=seed,building_id=bid)
    else:
        task.report('PREFLIGHT')
        _verify_previous(blueprint,previous,bindings,diagnostics,task)
        if not edit_payload and not target_profile and preset is None and not kit_component and preview_mode=='NONE':
            from building_creator.application.services.appearance import prepare_values
            task.report('MATERIALS')
            refresh=prepare_values(blueprint,previous,values)
            if refresh is not None:
                if task.cancelled.is_set():raise Cancelled('Operation cancelled')
                return refresh
        if edit_payload:
            from building_creator.core.blueprint.model import BuildingBlueprint
            candidate=BuildingBlueprint.loads(edit_payload)
            if candidate.read_only or candidate.building_id!=blueprint.building_id:raise ValueError('명시적 부품 편집의 원본 설계가 다릅니다.')
            blueprint=candidate
        else:blueprint=blueprint.edited(lambda d:d['parameters'].update(values))
        if target_profile:
            from building_creator.application.commands.designs import switch_profile
            blueprint=switch_profile(blueprint,target_profile)
        elif preset is not None:
            from building_creator.application.commands.designs import apply_preset
            blueprint=apply_preset(blueprint,preset)
        if kit_component:
            from building_creator.profiles.architecture import replace_window
            blueprint=replace_window(blueprint,kit_component,kit_module)
    pure=BuildingService(None,diagnostics,assets=assets,asset_realizations=snapshots,cache=cache)
    result=pure.prepare(blueprint,previous,progress=task.report,cancelled=task.cancelled.is_set)
    if preview_mode=='SANDBOX':
        from building_creator.application.services.preview import isolate_plan
        return isolate_plan(result[0],result[1])
    return result


class BC_OT_generate(bpy.types.Operator):
    bl_idname='building_creator.generate'
    bl_label='Generate building / 건물 생성'
    bl_options={'REGISTER','UNDO'}
    new_building: BoolProperty(default=False,options={'SKIP_SAVE'})
    preview_mode: EnumProperty(items=[('NONE','Apply',''),('SANDBOX','Scene preview',''),
                                      ('PLAN','Change-count preview','')],default='NONE',options={'SKIP_SAVE'})
    target_profile: StringProperty(options={'SKIP_SAVE'})
    preset_file: StringProperty(options={'SKIP_SAVE'})
    expected_hash: StringProperty(options={'SKIP_SAVE'})
    target_building: StringProperty(options={'SKIP_SAVE'})
    create_profile: StringProperty(options={'SKIP_SAVE'})
    kit_component: StringProperty(options={'SKIP_SAVE','HIDDEN'})
    kit_module: StringProperty(options={'SKIP_SAVE','HIDDEN'})
    edit_payload: StringProperty(options={'SKIP_SAVE','HIDDEN'})

    def execute(self,context):
        if generation_running():
            self.report({'WARNING'},'Building generation is already running / 건물 생성이 진행 중입니다')
            return {'CANCELLED'}
        self._timer=None; self._pool=None; self._guard=None; self._future=None
        self._task=None; self._steps=None; self._last_redraw=0
        self._texture_publication=None;self._texture_published=False;self._texture_committed=False;self._preset_source=None
        self._preview_scene=None; self._entry_scene=context.scene; self._window=context.window
        try:
            bid=selected_id(context)
            if self.target_building and bid!=self.target_building:
                raise ValueError('Selected building changed before generation')
            self._scene=authoring_scene(context,bid)
            if self._scene is not context.scene:
                context.window.scene=self._scene
            settings=self._scene.bc_settings
            from building_creator.blender.design_edit_scope import require
            self._edit_scope=require(context,bid) if not self.new_building else None
            if self.edit_payload and (self.new_building or self.target_profile or self.preset_file or self.kit_component or not self.expected_hash):raise ValueError('명시적 부품 편집은 원본 해시와 단일 대상 설계를 지정해야 합니다.')
            self._profile,self._seed=(self.create_profile or settings.profile),settings.seed
            self._preset=None
            if self.target_profile or self.preset_file:
                if self.new_building or self.preview_mode!='NONE' or (self.target_profile and self.preset_file):
                    raise ValueError('Invalid design transition request')
                if self.preset_file:
                    from pathlib import Path
                    import hashlib
                    from building_creator.blender.persistence.presets import decode
                    path=Path(self.preset_file);raw=path.read_bytes();self._preset=decode(raw.decode('utf8'))
                    if self._preset.get('version') in ('1.1.0','1.2.0'):
                        from building_creator.application.commands.designs import validate_preset
                        from building_creator.blender.persistence.village_textures import prepare,PresetPublication
                        from building_creator.core.values import digest
                        source=validate_preset(self._preset)
                        resolved,package=prepare({source.building_id:source},new_id('ptx'),self._preset['texture_resources'],preset=True)
                        self._texture_publication=PresetPublication(package);self._preset_source=(path,hashlib.sha256(raw).hexdigest())
                        self._preset=deepcopy(self._preset);self._preset['version']='1.0.0';self._preset.pop('texture_resources')
                        self._preset['blueprint']=resolved[source.building_id].to_dict();self._preset['blueprint_hash']=digest(self._preset['blueprint'])
            self._bid=new_id('bldg') if self.new_building else bid
            self._diag=runtime.diagnostics()
            self._context=self._diag.job(self._diag.operation(self._bid))
            title=('새 건물 생성 / Create ' if self.new_building else '건물 수정 / Update ')+settings.profile
            if self.preview_mode!='NONE':
                if self.new_building:
                    raise ValueError('Preview requires an existing building')
                title=('장면 미리보기 / Scene preview ' if self.preview_mode=='SANDBOX' else
                       '변경량 미리보기 / Change preview ')+settings.profile
            self._task=runtime.monitor.begin(self._context,title,self._diag)
            self._guard=runtime.MutationGuard(); self._guard.__enter__()
            self._steps=self._run(settings)
            self._timer=context.window_manager.event_timer_add(.004,window=context.window)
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

    def _validate_preset_resources(self):
        if not self._preset_source:return
        import hashlib
        path,expected=self._preset_source
        try:actual=hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:raise ValueError('프리셋 원본이 변경·삭제됐습니다. 다시 선택하세요.') from exc
        if actual!=expected:raise ValueError('프리셋 원본이 변경·삭제됐습니다. 다시 선택하세요.')
        if self._texture_published:self._texture_publication.verify()

    def _run(self,settings):
        task=self._task
        task.report('INPUT')
        yield
        self._check_cancel()
        blueprint=None; previous=None; bindings=[]
        adapter=BlenderExecutionAdapter(self._scene)
        if not self.new_building:
            blueprint=load_blueprint(self._bid); previous=load_plan(self._bid)
            if blueprint is None or previous is None:
                raise ValueError('No editable building')
            if self.expected_hash and blueprint.hash!=self.expected_hash:
                raise ValueError('Building changed before transition')
            task.report('PREFLIGHT')
            steps=adapter.bindings_steps(self._bid,time_budget=_SLICE_SECONDS)
            while True:
                self._check_cancel()
                try:
                    completed,total=next(steps)
                    task.report('PREFLIGHT',completed,total)
                    yield
                except StopIteration as done:
                    bindings=done.value
                    break
        values=parameter_values(settings,blueprint.parameters) if blueprint is not None else {}
        refresh=None
        if (blueprint and not self.edit_payload and not self.target_profile and self._preset is None
                and not self.kit_component and self.preview_mode=='NONE'):
            from building_creator.application.services.appearance import prepare_values,VALUE_KEYS
            original=blueprint.parameters;changed={k for k,v in values.items() if original.get(k)!=v}
            if changed and changed<=VALUE_KEYS:
                task.report('MATERIALS');self._check_cancel()
                _verify_previous(blueprint,previous,bindings,self._diag,task)
                refresh=prepare_values(blueprint,previous,values)
        if refresh is not None:
            self._blueprint,plan,changes=refresh
            yield
        else:
            task.report('CAPTURE_ASSETS');yield
            self._check_cancel()
            assets=registry(); captures=source_snapshot_steps(assets)
            while True:
                self._check_cancel()
                try:
                    count=next(captures);task.report('CAPTURE_ASSETS',count);yield
                except StopIteration as done:
                    snapshots=done.value;break
            self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-plan')
            self._future=self._pool.submit(_prepare,self._profile,self._seed,self._bid,blueprint,previous,
                                           assets,snapshots,self._diag,task,runtime.plan_cache,values,self.preview_mode,bindings,
                                           self.target_profile,self._preset,self.kit_component,self.kit_module,self.edit_payload)
            while not self._future.done():
                self._check_cancel();yield
            self._check_cancel()
            self._blueprint,plan,changes=self._future.result()
        if self.preview_mode=='PLAN':
            counts={kind:sum(c.kind==kind for c in changes.changes) for kind in ('CREATE','UPDATE','DELETE')}
            settings.last_message=canonical_json(counts)
            task.finish('SUCCESS',settings.last_message)
            return
        if self.preview_mode=='SANDBOX':
            yield from self._run_preview(plan,changes)
            settings.last_message='미리보기 완료 · 원본 변경 없음 / Preview verified'
            task.finish('SUCCESS',settings.last_message)
            return
        from building_creator.blender.environment_runtime import update_design_steps
        if self._edit_scope is not None:
            from building_creator.blender.design_edit_scope import require
            if require(bpy.context,self._bid)!=self._edit_scope:raise ValueError('계획 중 선택·수정 범위·공유 배치가 변경됐습니다. 원본을 유지하고 다시 선택하세요.')
        self._validate_preset_resources()
        if self._texture_publication:
            self._texture_publication.publish();self._texture_published=True;self._validate_preset_resources()
        linked = yield from update_design_steps(adapter,blueprint,self._blueprint,previous,plan,
                                                self._pool,task,self._context,validate=self._validate_preset_resources if self._preset_source else None)
        if not linked:
            yield from BuildingTransaction(adapter,self._diag).execute_steps(
                self._blueprint,previous,plan,changes,self._context,
                cancelled=task.cancelled.is_set,progress=task.report,
                batch_size=256,time_budget=_SLICE_SECONDS,validate=self._validate_preset_resources if self._preset_source else None)
        self._texture_committed=True
        synchronize(settings,self._blueprint)
        from building_creator.blender.adapters.city import source_scene
        if source_scene(self._bid):
            from building_creator.blender import city_catalog
            city_catalog.invalidate()
            task.report('THUMBNAIL')
            if not task.cancelled.is_set():
                try:
                    from building_creator.blender import thumbnail_jobs
                    thumbnail_jobs.design(self._bid)
                except Exception as exc:
                    settings.last_message='설계 적용 완료 · 썸네일 갱신 실패: '+str(exc)
            city_catalog.invalidate()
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

    def _run_preview(self,plan,changes):
        from building_creator.blender.preview.sandbox import (
            PreviewAdapter,create_preview_scene,link_context_steps,clear_preview_steps)
        task=self._task
        task.report('PREVIEW_SETUP')
        yield
        self._check_cancel()
        scene=self._preview_scene=create_preview_scene(self._blueprint,self._scene,self._bid)
        try:
            for _ in link_context_steps(scene,self._scene):
                self._check_cancel()
                yield
            yield from BuildingTransaction(PreviewAdapter(scene),self._diag).execute_steps(
                self._blueprint,None,plan,changes,self._context.child(building_id=plan.building_id),
                cancelled=task.cancelled.is_set,progress=task.report)
        except Exception:
            task.report('PREVIEW_CLEANUP')
            yield from clear_preview_steps(only=scene)
            self._preview_scene=None
            raise
        # Publish only a verified result. The previous preview survives cancellation
        # or failure until this point, as do all shared unmanaged context objects.
        task.report('PREVIEW_CLEANUP')
        yield from clear_preview_steps(exclude=scene)
        self._window.scene=scene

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
            # Consume ready micro-steps together; future/journal waits yield to
            # Blender immediately. A timer split is not an artificial pause.
            while True:
                next(self._steps)
                if time.monotonic()-started>=_SLICE_SECONDS:break
                if self._future is not None and not self._future.done():break
                current=self._task.snapshot()['stage']
                # Public phase boundaries are cancellation points, including
                # EVALUATE and COMMIT after persistence. Never coalesce across one.
                if current in ('JOURNAL','SNAPSHOT'):break
                if current!=stage and current in ('INPUT','PREVIEW_SETUP','EVALUATE','RECONCILE','PERSIST','COMMIT','ROLLBACK'):break
                stage=current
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
        if self.preview_mode!='NONE' and self._entry_scene.name in bpy.data.scenes:
            self._window.scene=self._entry_scene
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
        if self._texture_publication and not self._texture_committed:
            from pathlib import Path
            from building_creator.application.commands.village_textures import slots
            root=self._texture_publication.root;current=load_blueprint(self._bid) if hasattr(self,'_bid') else None
            references=[parameters[key] for parameters,key in slots(current.to_dict())] if current else []
            references.extend(im.filepath for im in bpy.data.images if im.filepath)
            def belongs(value):
                try:return Path(bpy.path.abspath(value)).resolve().is_relative_to(root)
                except (OSError,ValueError):return False
            if not any(belongs(value) for value in references):self._texture_publication.rollback()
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
