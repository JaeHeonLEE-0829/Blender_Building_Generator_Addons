"""Pure plan caches keyed by document identity; no retained Blender references."""
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.application.services.cache import ComponentCache

_generators = {}
# All eight environment regions active by default.
_development_regions=frozenset({'VALLEY','SEA','MOUNTAIN','COUNTRYSIDE','COMMERCIAL','GREEN','INDUSTRIAL'})
tile_cache=ComponentCache()


def generator(environment_id):
    return _generators.setdefault(environment_id, EnvironmentGenerator(tile_cache,_development_regions=_development_regions))


def clear():
    _generators.clear()


def prepare_environment(document,previous=None,previous_plan=None):
    planner=EnvironmentGenerator(tile_cache,_development_regions=_development_regions)
    if previous:planner.seed(previous,previous_plan)
    return planner.generate(document),planner


def remember(document,planner):
    _generators[document.building_id]=planner


def prepare_linked(old,old_city,city,info,previous_plan,follow=False,parcel_id=None):
    """Worker input is copied documents and immutable plans only."""
    from building_creator.application.commands.environment import connect_placement
    from building_creator.application.services.environment_city import prepare
    env = old
    for pid, p in city.data['placements'].items():
        before = old_city.data['placements'].get(pid)
        if p != before and (p.get('environment_id') == old.building_id or before is None):
            site = env.data['sites'].get(p.get('site_id'))
            if before is None and site is None:
                from building_creator.core.environment import contains
                from building_creator.core.city import corners
                points = corners(p,info[p['design_id']],extra=3.)
                if parcel_id:
                    from building_creator.core.parcels import available
                    parcel=available(env.data,parcel_id)
                    candidates=[parcel['ground_id']]
                else:
                    candidates = [gid for gid,g in env.data['grounds'].items() if g['kind']=='TERRAIN'
                                  and (not p.get('frame_id') or g['frame_id']==p['frame_id'])
                                  and all(contains(g['bounds'],*v[:2]) for v in points)]
                if len(candidates)!=1:
                    raise ValueError('배치할 지면을 선택하세요. 범위 밖이면 환경 확장 또는 다른 지면 연결이 필요합니다.')
                site = {'ground_id':candidates[0], 'margin':3.,**({'parcel_id':parcel_id} if parcel_id else {})}
            if site is None:
                raise ValueError('대지 연결이 끊어졌습니다. 다시 연결하세요.')
            env, city = connect_placement(env, city, pid, info[p['design_id']], site['ground_id'],
                                          margin=site.get('margin', 3.), follow=follow,parcel_id=site.get('parcel_id'))
    # Removing a building retains the ground and the authored site, clears only occupancy.
    removed = set(old_city.data['placements'])-set(city.data['placements'])
    if removed:
        def release(d):
            for site in d['sites'].values():
                if site.get('placement_id') in removed:
                    site['placement_id'] = None
        env = env.edited(release)
    # Same process-local development capability as the ordinary environment
    # planner. It is never stored in a document or enabled by registration.
    planner=EnvironmentGenerator(tile_cache,_development_regions=_development_regions);planner.seed(old,previous_plan)
    plan = planner.generate(env)
    return env,city,plan,prepare(old,env,old_city,city,previous_plan,plan),planner


def commit_linked_steps(scene,old_city,city,follow=False,*,threaded=False,cancelled=lambda:False,progress=None):
    from concurrent.futures import ThreadPoolExecutor
    from building_creator.blender import runtime
    from building_creator.blender.adapters.environment import load_environment,load_environment_plan
    from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
    from building_creator.application.services.environment_city import execute_steps
    from building_creator.application.services.city import CityService
    from building_creator.application.services.transaction import Cancelled
    from building_creator.blender.adapters.city import CityAdapter
    from building_creator.operators.city import shapes
    old=load_environment(scene)
    if old is None:return False
    issues=CityService(CityAdapter(scene),runtime.diagnostics()).health(old_city)
    if issues:raise ValueError('도시 배치의 외부 변경을 먼저 확인하세요: '+str(issues[:3]))
    yield
    # Fork/import sources already exist, but their design registration is part
    # of this transaction. Inspect the proposed authoritative design set too.
    info=shapes(scene,city);previous_plan=load_environment_plan(scene)
    parcel_id=scene.bc_environment.parcel_selection_id if scene.bc_environment.use_parcel else None
    args=(old,old_city,city,info,previous_plan,follow or scene.bc_city.follow_terrain,parcel_id)
    if threaded:
        pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-placement-plan')
        try:
            future=pool.submit(prepare_linked,*args)
            while not future.done():
                if cancelled():raise Cancelled('배치 변경 취소')
                yield 'WAIT'
            env,city,plan,prepared,planner=future.result()
        finally:pool.shutdown(wait=False,cancel_futures=True)
    else:env,city,plan,prepared,planner=prepare_linked(*args)
    if cancelled():raise Cancelled('배치 변경 취소')
    yield from execute_steps(EnvironmentCityAdapter(scene,city.building_id),runtime.diagnostics(),
        old,env,old_city,city,previous_plan,plan,cancelled=cancelled,progress=progress,prepared=prepared)
    _generators[env.building_id]=planner
    return True


def commit_linked(scene,old_city,city,follow=False):
    from building_creator.blender import runtime
    steps=commit_linked_steps(scene,old_city,city,follow)
    with runtime.MutationGuard():
        while True:
            try:next(steps)
            except StopIteration as done:return done.value


def update_design_steps(building_adapter, old_blueprint, blueprint, previous, plan, pool, task, context,*,validate=None):
    """Update all affected environments before publishing a changed source shape."""
    import bpy
    from building_creator.core.city import footprint, collisions
    from building_creator.core.contracts.generation import GenerationPlan
    from building_creator.blender import runtime, city_catalog
    from building_creator.blender.adapters.city import load_city,frames
    from building_creator.blender.adapters.environment import load_environment, load_environment_plan, EnvironmentAdapter
    from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
    from building_creator.blender.adapters.linked_design import LinkedDesignAdapter
    from building_creator.application.services.linked_design import prepare
    from building_creator.application.services.transaction import BuildingTransaction, Cancelled
    from building_creator.validation.reconciliation import reconcile
    if old_blueprint is None or footprint(old_blueprint.parameters) == footprint(blueprint.parameters):
        return False
    scenes, inputs = [], []
    shape = footprint(blueprint.to_dict()['parameters'])
    for scene in bpy.data.scenes:
        city = load_city(scene)
        if not city or blueprint.building_id not in city.data['designs']: continue
        info = city_catalog.design_shapes(scene); info[blueprint.building_id] = shape
        world=city.world_placements(frames(scene))
        for pid, p in world.items():
            if p['design_id'] == blueprint.building_id:
                hits = collisions(p, shape, world, info, exclude=pid)
                if hits: raise ValueError('설계 변경이 다른 건물과 겹칩니다: '+pid+' / '+', '.join(hits))
        env = load_environment(scene)
        if env is None: continue
        saved = load_environment_plan(scene)
        bindings = yield from EnvironmentAdapter(scene).bindings_steps(env.building_id)
        if reconcile(saved, bindings): raise ValueError('대지의 외부 변경을 먼저 확인하세요: '+scene.name)
        scenes.append(scene); inputs.append((env, city, saved, info))
    if not scenes: return False
    task.report('PLAN', label='공유 설계의 모든 대지·진입로')
    future = pool.submit(prepare, blueprint, previous, plan, inputs)
    while not future.done():
        if task.cancelled.is_set(): raise Cancelled('설계와 대지 갱신 취소')
        yield
    doc, before, after, changes, plans, old_plans, planners = future.result()
    adapters = []
    for scene, target, combined in zip(scenes, doc.environments, plans[1:]):
        a = EnvironmentCityAdapter(scene, target.city.building_id)
        a.environment_plan = GenerationPlan(target.environment.building_id, target.environment.hash,
            tuple(c for c in combined.components if c.payload['geometry']['kind'].startswith('ENV_')))
        a.environment.ground_document = target.environment
        a.environment.ground_plan = a.environment_plan
        adapters.append(a)
    adapter = LinkedDesignAdapter(building_adapter, adapters, doc, plans, old_plans, changes)
    yield from BuildingTransaction(adapter, runtime.diagnostics()).execute_steps(
        doc, before, after, changes, context, cancelled=task.cancelled.is_set, progress=task.report,validate=validate)
    for target, planner in zip(doc.environments, planners): remember(target.environment, planner)
    return True
