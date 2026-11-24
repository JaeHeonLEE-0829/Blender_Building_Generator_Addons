"""Prepare designs off-thread; realize incrementally with the existing task monitor."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import time
import bpy
from bpy.props import StringProperty,EnumProperty
from building_creator.blender import runtime,city_catalog
from building_creator.blender.adapters.city import (
    CityAdapter,load_city,source_scene,source_collection,create_source,discard_source,root_for)
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.property_groups.settings import synchronize
from building_creator.application.services.city import CityService
from building_creator.application.services.building import BuildingService
from building_creator.application.services.transaction import BuildingTransaction,Cancelled
from building_creator.application.commands.designs import validate_preset,_rebase
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent,PlanDiffService
from building_creator.core.city import CityDocument,placement
from building_creator.core.values import new_id

_active=set()


def running():
    from building_creator.operators.city import _changing
    return bool(_active or _changing)


def cancel_all():
    for job in tuple(_active):
        job.cancel(bpy.context)
    from building_creator.operators.city import _changing
    for job in tuple(_changing):job.cancel(bpy.context)


def fork_plan(bp,plan,bid):
    document=_rebase(bp.to_dict(),bid)
    clone=BuildingBlueprint(document)
    by_slot={c.get('slot_key',cid):c for cid,c in document['components'].items()}
    result=[]
    for old in plan.components:
        component=old.payload['component']
        fresh=by_slot[component.get('slot_key',old.component_id)]
        result.append(PlannedComponent.create(fresh,deepcopy(old.payload['geometry'])))
    cloned=GenerationPlan(bid,clone.hash,tuple(result))
    return clone,cloned,PlanDiffService().diff(None,cloned)


def commit_city(scene,old,new,accepted_placements=()):
    from building_creator.blender.adapters.environment import load_environment
    if old and load_environment(scene):
        from building_creator.blender.environment_runtime import commit_linked
        if accepted_placements:
            raise ValueError('연결된 대지는 도시 이동 도구로 변경하세요. 외부 변환을 먼저 되돌리세요.')
        if commit_linked(scene,old,new):
            if old.data['designs']!=new.data['designs']: city_catalog.invalidate()
            return
    with runtime.MutationGuard():
        receipt=CityService(CityAdapter(scene),runtime.diagnostics()).execute(
            old,new,accepted_placements=accepted_placements)
    if old is None or old.data['designs']!=new.data['designs']:
        city_catalog.invalidate()
    return receipt


class BC_OT_city_prepare(bpy.types.Operator):
    bl_idname='building_creator.city_prepare'
    bl_label='도시 설계 준비 / Prepare city design'
    bl_options={'REGISTER','UNDO'}
    mode: EnumProperty(items=[(k,k,'') for k in ('REGISTER','PRESET','FORK')])
    design_id: StringProperty()
    catalog_key: StringProperty()
    placement_id: StringProperty()

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():
            self.report({'WARNING'},'다른 생성 작업이 진행 중입니다'); return {'CANCELLED'}
        if self.mode=='PRESET':
            item=city_catalog.entries(context.scene).get(self.catalog_key)
            if item and item['ready'] and not item['missing']:
                context.scene.bc_city.catalog=item['design_id']
                if self.placement_id:
                    return bpy.ops.building_creator.city_change(action='REPLACE',
                        placement_id=self.placement_id,design_id=item['design_id'])
                return {'FINISHED'}
        self._scene=context.scene; self._timer=None; self._pool=None; self._guard=None
        self._created=None; self._published=False; self._steps=None; self._task=None
        self._texture_publication=None;self._texture_published=False;self._preset_source=None
        try:
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(self.design_id or None),
                                            '도시 설계 준비 / Prepare city design',runtime.diagnostics())
            self._guard=runtime.MutationGuard(); self._guard.__enter__()
            self._steps=self._run()
            self._timer=context.window_manager.event_timer_add(.03,window=context.window)
            context.window_manager.modal_handler_add(self); _active.add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self._fail(exc); self._finish(context); return {'CANCELLED'}

    def _run(self):
        self._task.report('INPUT'); yield
        if self.mode in ('REGISTER','FORK'):
            bp=load_blueprint(self.design_id); plan=load_plan(self.design_id)
            if bp is None or plan is None: raise ValueError('Select an existing building')
            adapter=BlenderExecutionAdapter(self._scene)
            steps=adapter.bindings_steps(bp.building_id)
            while True:
                self._check()
                try:
                    count,total=next(steps); self._task.report('PREFLIGHT',count,total); yield
                except StopIteration as done:
                    from building_creator.validation.reconciliation import reconcile
                    if reconcile(plan,done.value):
                        raise ValueError('Resolve source edits before adding/forking / 원본의 사용자 편집을 먼저 확인하세요')
                    break
            name=bp.to_dict()['metadata']['display_name']
            current_city=load_city(self._scene)
            if self.mode=='REGISTER' and current_city and self.design_id in current_city.data['designs']:
                name=current_city.data['designs'][self.design_id]['name']
            if self.mode=='FORK':
                bid=new_id('bldg')
                original_plan=plan
                bp,plan,changes=fork_plan(bp,plan,bid)
                name+=' · 개별'
            else:
                bid=bp.building_id
        else:
            from building_creator.blender.persistence import presets
            from building_creator.blender.adapters.assets import registry,source_snapshot_steps
            item=city_catalog.entries(self._scene).get(self.catalog_key)
            if not item or item['missing'] or not item.get('path'):
                raise ValueError('Preset is unavailable or has missing references')
            from pathlib import Path
            import hashlib
            path=Path(item['path']);data=path.read_bytes();preset=presets.decode(data.decode('utf8'));name=preset['name']
            self._preset_source=(path,hashlib.sha256(data).hexdigest())
            source=validate_preset(preset)
            if preset.get('version') in ('1.1.0','1.2.0'):
                from building_creator.blender.persistence.village_textures import prepare,PresetPublication
                resolved,package=prepare({source.building_id:source},new_id('ptx'),preset['texture_resources'],preset=True)
                source=resolved[source.building_id];self._texture_publication=PresetPublication(package)
            bid=new_id('bldg'); bp=BuildingBlueprint(_rebase(source.to_dict(),bid))
            assets=registry(); steps=source_snapshot_steps(assets)
            while True:
                self._check()
                try: next(steps); self._task.report('CAPTURE_ASSETS'); yield
                except StopIteration as done: snapshots=done.value; break
            self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-city-plan')
            future=self._pool.submit(BuildingService(None,runtime.diagnostics(),assets=assets,
                asset_realizations=snapshots,cache=runtime.plan_cache).prepare,bp,
                progress=self._task.report,cancelled=self._task.cancelled.is_set)
            while not future.done():
                self._check(); yield
            bp,plan,changes=future.result()
        self._check()
        if self._texture_publication:
            self._texture_publication.publish();self._texture_published=True;self._check()
        if self.mode!='REGISTER':
            library=create_source(bid); self._created=bid
            adapter=BlenderExecutionAdapter(library)
            if self.mode=='FORK':
                from building_creator.blender.adapters.city import CloneDesignAdapter
                adapter=CloneDesignAdapter(library,self.design_id,original_plan,plan)
            yield from BuildingTransaction(adapter,runtime.diagnostics()).execute_steps(
                bp,None,plan,changes,self._task.context.child(building_id=bid),
                cancelled=self._task.cancelled.is_set,progress=self._task.report)
        self._check()
        old=load_city(self._scene)
        city=old or CityDocument()
        def add(d):
            d['designs'][bid]={**d['designs'].get(bid,{}),'design_id':bid,'name':name}
            if d['version']=='1.2.0' and 'owner_id' not in d['designs'][bid]:
                from building_creator.blender.adapters.environment import load_environment
                environment=load_environment(self._scene)
                d['designs'][bid]['owner_id']=(d['placements'][self.placement_id]['owner_id'] if self.placement_id else environment.building_id)
            if self.mode=='PRESET':
                d['designs'][bid].update(preset_key=self.catalog_key,
                    preset_hash=preset['blueprint_hash'],prepared_hash=bp.hash)
            if self.mode=='REGISTER' and not source_scene(bid):
                p=placement(bid,clearance=self._scene.bc_city.clearance)
                if d['version']=='1.2.0':
                    from building_creator.operators.city import bind_world_placement
                    p=bind_world_placement(self._scene,p)
                d['placements'][p['placement_id']]=p
            if self.placement_id:
                d['placements'][self.placement_id]['design_id']=bid
        desired=city.edited(add)
        if self.placement_id and self.mode=='PRESET':
            from building_creator.core.city import footprint,collisions
            from building_creator.operators.city import shapes
            candidate=desired.data['placements'][self.placement_id]
            info=shapes(self._scene); info[bid]=footprint(bp.to_dict()['parameters'])
            from building_creator.blender.adapters.city import frames
            world=desired.world_placements(frames(self._scene))
            overlap=collisions(world[self.placement_id],info[bid],old.world_placements(frames(self._scene)),info,exclude=self.placement_id)
            if overlap and self._scene.bc_city.block_overlap:
                raise ValueError('교체한 설계의 점유 영역이 다른 건물과 겹칩니다')
        self._task.report('PUBLISH'); yield
        self._check()
        commit_city(self._scene,old,desired); self._published=True
        self._scene.bc_city.catalog=bid
        if self.mode=='REGISTER' and not (old and bid in old.data['designs']):
            from building_creator.operators.city import select_root
            pid=next((pid for pid,p in desired.data['placements'].items() if p['design_id']==bid),None)
            if pid: select_root(bpy.context,pid)
        if self.mode=='FORK':
            synchronize(self._scene.bc_settings,bp)
            self._scene.bc_city.editing_placement=self.placement_id
            self._scene.bc_city.edit_scope='ONE'
        # Rendering is a bounded, optional presentation step after the atomic publish.
        self._task.report('THUMBNAIL'); yield
        if not self._task.cancelled.is_set():
            try:
                from building_creator.blender import thumbnail_jobs
                thumbnail_jobs.design(bid)
            except Exception as exc: self._scene.bc_city.message='썸네일 생성 실패: '+str(exc)
        city_catalog.invalidate()
        self._task.finish('SUCCESS')
        self._scene.bc_city.message='준비 완료 · 클릭하여 배치 / Ready to place'

    def _check(self):
        if self._task.cancelled.is_set(): raise Cancelled('City preparation cancelled')
        if self._preset_source:
            import hashlib
            path,expected=self._preset_source
            try:actual=hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError as exc:raise ValueError('프리셋 원본이 변경·삭제됐습니다. 다시 선택하세요.') from exc
            if actual!=expected:raise ValueError('프리셋 원본이 변경·삭제됐습니다. 다시 선택하세요.')
        if self._texture_published:self._texture_publication.verify()

    def modal(self,context,event):
        if event.type=='ESC' and not self._published:
            self._task.request_cancel()
            from building_creator.operators.city import cancel_all
            cancel_all()
            return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:
            return {'PASS_THROUGH'}
        start=time.monotonic()
        try: next(self._steps)
        except StopIteration:
            self._finish(context); return {'FINISHED'}
        except Exception as exc:
            self._fail(exc); self._finish(context); return {'CANCELLED'}
        finally:
            self._task.slow_call('CITY',time.monotonic()-start)
        for area in context.screen.areas:
            if area.type=='VIEW_3D': area.tag_redraw()
        return {'RUNNING_MODAL'}

    def _fail(self,exc):
        cancelled=isinstance(exc,Cancelled) or getattr(exc,'receipt',{}).get('outcome')=='CANCELLED'
        self._task.finish('CANCELLED' if cancelled else 'FAILED',str(exc))
        self._scene.bc_city.message=str(exc)
        if not cancelled: self.report({'ERROR'},str(exc))

    def _finish(self,context):
        _active.discard(self)
        if self._created and not self._published: discard_source(self._created)
        if self._texture_publication and not self._published:self._texture_publication.rollback()
        if self._timer: context.window_manager.event_timer_remove(self._timer); self._timer=None
        if self._pool: self._pool.shutdown(wait=False,cancel_futures=True)
        if self._guard: self._guard.__exit__(None,None,None); self._guard=None
        self._steps=None; city_catalog.invalidate()
        # This operator has its own Blender undo step. Do not let a concurrently
        # running placement preview enter that snapshot; the next timer redraws it.
        from building_creator.operators.city import _placing
        for placement_operator in tuple(_placing):
            if placement_operator._scene==self._scene:
                placement_operator._remove_ghost()
                self._scene.bc_city.active=False

    def cancel(self,context):
        if self._task: self._task.request_cancel()
        try:
            if self._steps:
                while True: next(self._steps)
        except StopIteration: pass
        except Exception as exc: self._fail(exc)
        finally: self._finish(context)


CLASSES=(BC_OT_city_prepare,)
