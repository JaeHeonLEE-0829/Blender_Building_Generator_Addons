"""Cancellable village publication using the existing combined transaction."""
from concurrent.futures import ThreadPoolExecutor
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment_plan
from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
from building_creator.blender.adapters.city import create_source,discard_source,load_city
from building_creator.blender.adapters.execution import BlenderExecutionAdapter
from building_creator.application.services.environment_city import execute_steps
from building_creator.application.services.building import BuildingService
from building_creator.application.services.transaction import BuildingTransaction,Cancelled
from building_creator.blender.environment_runtime import prepare_environment,remember
from building_creator.blender.resource_ownership import owned_steps,current_owns

RESOURCE_TYPES=('scenes','objects','collections','meshes','curves','materials','node_groups','images','worlds','cameras','lights','texts')


def inventory():
    return {kind:{x.as_pointer() for x in getattr(bpy.data,kind)} for kind in RESOURCE_TYPES}

def verify_capture(scene,environment,city,*,vegetation_copy_check=None,village_id=None):
    """Saving authority must not silently omit an unaccepted native edit."""
    from building_creator.blender.adapters.environment import EnvironmentAdapter
    from building_creator.blender.adapters.city import CityAdapter,source_scene
    from building_creator.blender.adapters.execution import load_plan,load_blueprint
    from building_creator.validation.reconciliation import reconcile
    from building_creator.application.commands.village import SOURCE_RECORD
    from building_creator.blender.persistence.village_textures import verify_guard
    for vid,village in environment.data.get('villages',{}).items():
        if vid!=village_id:continue
        record=village.get('extensions',{}).get(SOURCE_RECORD,{})
        if isinstance(record,dict) and record.get('texture_guard') is not None:verify_guard(vid,record)
    plan=load_environment_plan(scene)
    if plan is None or reconcile(plan,EnvironmentAdapter(scene).bindings(environment.building_id)):raise ValueError('실제 환경의 직접 수정을 먼저 보존/수락하세요. 마을 묶음에 조용히 생략하지 않습니다.')
    from building_creator.blender.vegetation_capture import verify as verify_vegetation_resources
    covered=()
    if vegetation_copy_check:
        vegetation_copy_check();covered=vegetation_copy_check.covered_group_keys
    verify_vegetation_resources(scene,plan,environment,covered)
    if reconcile(city.plan(environment.data['frames']),CityAdapter(scene).bindings(city.building_id)):raise ValueError('실제 건물 배치 수정·분리를 먼저 보존하세요.')
    for bid in city.data['designs']:
        bp,plan,source=load_blueprint(bid),load_plan(bid),source_scene(bid)
        if bp is None or plan is None or source is None or plan.input_hash!=bp.hash or reconcile(plan,BlenderExecutionAdapter(source).bindings(bid)):raise ValueError('실제 건물 설계의 직접 수정을 먼저 보존하세요: '+bid)


def validate_new_ground(scene,previous,desired):
    """Inspect unmanaged surfaces too; absence of a document is never absence of ground."""
    from building_creator.blender.ground import decide
    from building_creator.core.environment import world_geometry
    old_ids=set(previous.data['grounds']) if previous else set()
    added=set(desired.data['grounds'])-old_ids
    if not added:return
    settings=scene.bc_environment
    if settings.ground_requested and settings.ground is None:
        raise ValueError('지정한 지면 참조가 끊어졌습니다. 새 바닥으로 대체하지 않습니다.')
    world=world_geometry(desired)
    for gid in added:
        ground=world['grounds'][gid]
        if ground['kind']!='TERRAIN':continue
        x0,y0,x1,y1=ground['bounds']
        polygon=ground.get('world_polygon',[(x0,y0),(x1,y0),(x1,y1),(x0,y1)])
        decision,_=decide(scene,polygon,settings.ground)
        if decision['action']!='CREATE':
            raise ValueError('기존 지면을 보존합니다: '+', '.join(decision['labels'])+
                ' · 자체 지형은 겹치지 않는 위치에 추가하거나 기존 지면 연결·편집 지형 적용 모드를 명시적으로 선택하세요.')


def cleanup_new_unused(before):
    # IDs are removed only after explicitly created design scenes are discarded.
    # No source name is used as identity and existing orphan data is preserved.
    while True:
        removed=False
        for kind in RESOURCE_TYPES:
            # Native conductors use the Environment adapter's exact created-ID
            # set. Never sweep an unrelated newly orphaned user Curve here.
            if kind in ('scenes','objects','collections','texts','curves'):continue
            collection=getattr(bpy.data,kind)
            for value in list(collection):
                if value.as_pointer() not in before[kind] and value.users==0 and current_owns(kind,value):
                    collection.remove(value);removed=True
        if not removed:break


@owned_steps
def commit_steps(scene,old_environment,environment,old_city,city,blueprints=None,*,cancelled=lambda:False,progress=None,fault=lambda phase:None,
                 external_bindings=None,material_sources=None,input_validator=None,accepted_copies=None,resource_package=None,texture_package=None,prepared_environment=None):
    """Blueprint sources are unpublished scratch until the scene pair commits."""
    before=inventory();created=[];published=False;publications=[]
    source_validator=input_validator
    def validate_inputs():
        if source_validator:source_validator()
        for publication in publications:publication.verify()
    def validate_applied(adapter):
        check=getattr(source_validator,'after_apply',None)
        if check:check(adapter)
        elif source_validator:source_validator()
        for publication in publications:publication.verify()
    validate_inputs.after_apply=validate_applied
    if getattr(source_validator,'after_apply_steps',None):
        def validate_applied_steps(adapter):
            yield from source_validator.after_apply_steps(adapter)
            for publication in publications:publication.verify()
        validate_inputs.after_apply_steps=validate_applied_steps
    pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-village')
    blueprints=blueprints or {}
    try:
        removed=set(old_city.data['designs'])-set(city.data['designs']) if old_city else set()
        # A prepared publication without source/resource staging performs only
        # read-only checks before PRECOMMIT. Do not rescan every native source
        # at each empty staging checkpoint. The full fresh validator still runs
        # before the snapshot and again in adapter.begin after modal yields;
        # no observation or successful validation is cached across a yield.
        unstaged=prepared_environment is not None and not (blueprints or removed or resource_package or texture_package)
        if cancelled():raise Cancelled('마을 적용 준비 취소')
        if not unstaged:validate_inputs()
        from building_creator.blender.terrain_application import validate_proposal
        validate_proposal(scene,old_environment,environment,external_bindings,accepted_copies)
        validate_new_ground(scene,old_environment,environment)
        retirement_identity = frozenset()
        if removed:
            from building_creator.blender.source_retirement import prepare as prepare_retirement, identity
            from building_creator.blender.adapters.city import roots
            deleted_placements = old_city.data['placements'].keys() - city.data['placements'].keys()
            retiring_roots = [obj for obj in roots(scene) if obj.get('bc_city_id') == old_city.building_id
                              and obj['bc_city_placement_id'] in deleted_placements]
            retirement_identity = identity(prepare_retirement(removed, owner_scene=scene, deleting_roots=retiring_roots))
            from building_creator.blender.adapters.execution import load_blueprint,load_plan
            from building_creator.application.commands.designs import _protected
            from building_creator.blender.adapters.city import source_scene
            from building_creator.validation.reconciliation import reconcile
            for bid in removed:
                bp=load_blueprint(bid)
                if bp is None:raise ValueError('제거할 설계가 없습니다: '+bid)
                document=bp.to_dict()
                if any(_protected(c,document) for c in document['components'].values()):
                    raise ValueError('잠금·직접 수정·분리된 건물 부품을 먼저 보존하거나 해제하세요: '+bid)
                source=source_scene(bid)
                if source is None:raise ValueError('정리할 설계 원본이 없습니다: '+bid)
                if any(o.get('bc_locked') or o.get('bc_detached') for o in source.objects):
                    raise ValueError('보호된 실제 건물 부품을 먼저 보존하거나 해제하세요: '+bid)
                bindings=BlenderExecutionAdapter(source).bindings_steps(bid)
                while True:
                    if cancelled():raise Cancelled('마을 삭제 취소')
                    try:
                        count,total=next(bindings)
                        if progress:progress('PREFLIGHT',completed=count,total=total)
                        yield
                    except StopIteration as done:
                        plan=load_plan(bid)
                        if plan is None or reconcile(plan,done.value):
                            raise ValueError('실제 건물의 직접 편집을 먼저 보존하세요: '+bid)
                        break
        fault('BEFORE')
        if resource_package:
            from building_creator.blender.persistence.village_resources import Publication
            publication=Publication(resource_package);publications.append(publication);publication.publish()
            fault('RESOURCE')
            if cancelled():raise Cancelled('마을 조명 자원 복사 취소')
        if texture_package:
            from building_creator.blender.persistence.village_textures import Publication,PresetPublication
            packages=texture_package if isinstance(texture_package,list) else [texture_package]
            for package in packages:
                publication=(PresetPublication if package.get('kind')=='BUILDING_PRESET' else Publication)(package);publications.append(publication);publication.publish()
                fault('TEXTURE')
                if cancelled():raise Cancelled('마을 텍스처 자원 복사 취소')
        if not unstaged:validate_inputs()
        for bid,bp in blueprints.items():
            if cancelled():raise Cancelled('마을 가져오기 취소')
            bp_meta=bp.project('asset_bindings','extensions')
            if bp_meta['asset_bindings']:
                from building_creator.application.commands.village_assets import KEY
                if KEY not in bp_meta.get('extensions',{}):raise ValueError('사용자 에셋 원본의 명시적 독립 복사가 없습니다. 원본을 유지합니다.')
            future=pool.submit(BuildingService(None,runtime.diagnostics(),cache=runtime.plan_cache,reuse_village_kit=True).prepare,bp,cancelled=cancelled)
            while not future.done():
                if cancelled():raise Cancelled('마을 가져오기 취소')
                yield 'WAIT'
            compiled,plan,changes=future.result()
            validate_inputs()
            source=create_source(bid);created.append(bid)
            yield from BuildingTransaction(BlenderExecutionAdapter(source),runtime.diagnostics()).execute_steps(
                compiled,None,plan,changes,runtime.diagnostics().operation(bid),cancelled=cancelled,progress=progress)
            fault('SOURCE')
        if prepared_environment is not None:
            from building_creator.application.services.prepared_environment import PreparedEnvironment
            if not isinstance(prepared_environment,PreparedEnvironment):raise ValueError('검증된 환경 준비 결과가 필요합니다.')
            plan,planner=prepared_environment.resolve(old_environment,environment,load_environment_plan(scene))
        else:
            future=pool.submit(prepare_environment,environment,old_environment,load_environment_plan(scene))
            while not future.done():
                if cancelled():raise Cancelled('마을 가져오기 취소')
                yield 'WAIT'
            plan,planner=future.result()
        if cancelled():raise Cancelled('마을 가져오기 취소')
        fault('PRECOMMIT')
        validate_inputs()
        adapter=EnvironmentCityAdapter(scene,city.building_id)
        adapter.environment.external_bindings=external_bindings or {}
        adapter.environment.material_sources=material_sources or {}
        adapter.environment.input_validator=validate_inputs
        adapter.environment.accepted_copies=accepted_copies or {}
        adapter.city.allowed_design_removals=removed
        adapter.retiring_designs=removed
        adapter.retirement_identity=retirement_identity
        yield from execute_steps(adapter,runtime.diagnostics(),old_environment,environment,old_city,city,
            load_environment_plan(scene),plan,cancelled=cancelled,progress=progress)
        published=True;remember(environment,planner)
        from building_creator.blender import city_catalog
        city_catalog.invalidate()
        return plan
    finally:
        pool.shutdown(wait=False,cancel_futures=True)
        if not published:
            try:
                for bid in created:discard_source(bid)
                cleanup_new_unused(before)
            finally:
                for publication in reversed(publications):publication.rollback()
