"""One ChangeSet and rollback boundary for placement/plot/terrain changes."""
from building_creator.core.values import digest
from building_creator.core.contracts.generation import GenerationPlan, PlanDiffService, ChangeSet
from building_creator.application.services.transaction import BuildingTransaction


class EnvironmentCityDocument:
    def __init__(self, environment, city):
        self.environment, self.city = environment, city
        self.building_id = environment.building_id
        self.hash = digest([environment.hash, city.hash])


def combined_plan(document, environment_plan, city_plan):
    return GenerationPlan(document.building_id, document.hash,
                          environment_plan.components+city_plan.components)


def prepare(old_env,env,old_city,city,old_plan,plan):
    if city.data['version']=='1.2.0':
        from building_creator.core.frames import resolve
        for pid,p in city.data['placements'].items():
            if p['environment_id']!=env.building_id:
                raise ValueError('배치의 환경 문서 참조가 일치하지 않습니다: '+pid)
            frame=resolve(env.data.get('frames'),p['frame_id'])
            if frame['owner_id']!=p['owner_id']:raise ValueError('배치·좌표계 소유권이 다릅니다: '+pid)
            if p.get('site_id'):
                site=env.data['sites'].get(p['site_id'])
                if not site or site['placement_id']!=pid or site['frame_id']!=p['frame_id'] or site['owner_id']!=p['owner_id']:
                    raise ValueError('배치의 접지 대지 참조가 일치하지 않습니다: '+pid)
    doc = EnvironmentCityDocument(env, city)
    desired = combined_plan(doc, plan, city.plan(env.data.get('frames')))
    previous = None
    if old_env or old_city:
        components = (old_plan.components if old_plan else ())+(old_city.plan(old_env.data.get('frames') if old_env else None).components if old_city else ())
        previous = GenerationPlan(env.building_id, '', components)
    changes = PlanDiffService().diff(previous, desired)
    # Sources must be available before instance placement (stable component IDs are unordered).
    changes = ChangeSet(changes.building_id, changes.before_hash, changes.after_hash,
                        tuple(sorted(changes.changes, key=lambda c: 0 if (c.after or c.before).geometry_value('kind')=='CITY_DESIGN' else 2 if (c.after or c.before).geometry_value('kind')=='ENV_GROUND_LINK' else 1)))
    return doc,previous,desired,changes


def execute_steps(adapter, diagnostics, old_env, env, old_city, city, old_plan, plan, cancelled=lambda:False, progress=None,prepared=None):
    doc,previous,desired,changes=prepared or prepare(old_env,env,old_city,city,old_plan,plan)
    adapter.environment_plan = plan
    adapter.environment.ground_document=env;adapter.environment.ground_plan=plan
    adapter.configure_changes(changes)
    yield from BuildingTransaction(adapter, diagnostics).execute_steps(doc, previous, desired, changes,
        diagnostics.operation(), cancelled=cancelled, progress=progress)

