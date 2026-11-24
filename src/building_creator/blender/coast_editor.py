"""Coast UI values and previews using existing plans and transaction receipts."""
from copy import deepcopy
from building_creator.application.commands.coasts import FIELDS
from building_creator.core.values import digest

_loaded={}


def raw(scene):return tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan','bc_city_plan'))


def inputs(scene):return (scene.bc_environment.coast_id,*(getattr(scene.bc_environment,'coast_'+k) for k in FIELDS))


def available(scene):
    if scene is None or not scene.get('bc_environment_document'):return False
    from building_creator.blender.display_environment import load_environment
    try:env=load_environment(scene)
    except Exception:return False
    if env is None or env.read_only:return False
    return bool(env.data.get('coasts')) or any(r.get('kind')=='SEA' for r in env.data.get('regions',{}).values())


def load(scene):
    from building_creator.blender.adapters.environment import load_environment
    env=load_environment(scene);record=env.data.get('coasts',{}).get(scene.bc_environment.coast_id) if env else None
    if not record:raise ValueError('읽을 기존 해안을 명시적으로 선택하세요.')
    for k in FIELDS:setattr(scene.bc_environment,'coast_'+k,record[k])
    _loaded[scene.as_pointer()]={'raw':raw(scene),'inputs':inputs(scene),'record':deepcopy(record)}


def capture(scene):
    from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
    from building_creator.blender.adapters.city import load_city
    from building_creator.validation.reconciliation import reconcile
    env=load_environment(scene);city=load_city(scene);plan=load_environment_plan(scene);settings=inputs(scene);loaded=_loaded.get(scene.as_pointer())
    if env is None or city is None or env.read_only or city.read_only or plan is None:raise ValueError('편집 가능한 기존 환경·도시·실현 계획이 필요합니다.')
    if not loaded or loaded['raw']!=raw(scene) or loaded['inputs'][0]!=settings[0]:raise ValueError('현재 해안의 원본 값을 먼저 읽으세요.')
    bindings=EnvironmentAdapter(scene).bindings(env.building_id)
    if reconcile(plan,bindings):raise ValueError('기존 환경의 실제 사용자 편집·누락을 먼저 보존하세요.')
    changes={k:loaded['record'][k] if settings[i+1]==loaded['inputs'][i+1] else settings[i+1] for i,k in enumerate(FIELDS)}
    return env,city,plan,settings,raw(scene),digest(bindings),changes


def prepare(env,city,old,settings,signature,observation,changes):
    from building_creator.application.commands.coasts import edit
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.application.services.prepared_environment import PreparedEnvironment
    cid=settings[0];record=env.data['coasts'][cid]
    q={'blocked':False,'environment':env,'city':city,'before':signature,'settings':settings,'observation':observation,
       'report':{'coast_id':cid,'ground_id':record['ground_id'],'region_id':record['region_id'],'before':deepcopy(record),'requested':changes,'reasons':[],'changed_components':[]}}
    try:
        desired=edit(env,cid,**changes);plan,planner=prepare_environment(desired,env,old)
        changed=[e.component_id for e in plan.components if e.component_id not in old.component_index or e.hash!=old.component_index[e.component_id].hash]
        allowed=('coast:'+cid,'terrain:'+record['ground_id']+':')
        if set(old.component_index)!=set(plan.component_index) or any(not plan.component_index[k].component['semantic'].startswith(allowed) for k in changed):raise ValueError('선택하지 않은 환경의 ID·형상이 달라집니다. 자동 변경하지 않습니다.')
        q.update(environment=desired,plan=plan,prepared=PreparedEnvironment.capture(env,desired,old,plan,planner));q['report'].update(after=deepcopy(desired.data['coasts'][cid]),changed_components=changed)
    except ValueError as exc:q['blocked']=True;q['report']['reasons'].append(str(exc));q['plan']=old
    return q


def validate(scene,q,*,check_inputs=True,input_reader=None,subject="해안"):
    reader=input_reader or inputs
    from building_creator.blender.adapters.environment import load_environment,EnvironmentAdapter,load_environment_plan
    from building_creator.validation.reconciliation import reconcile
    if raw(scene)!=q['before'] or check_inputs and reader(scene)!=q['settings']:raise ValueError('문서·입력이 변경됐습니다. '+subject+' 미리보기를 다시 확인하세요.')
    env=load_environment(scene);bindings=EnvironmentAdapter(scene).bindings(env.building_id)
    if digest(bindings)!=q['observation'] or reconcile(load_environment_plan(scene),bindings):raise ValueError('미리보기 이후 실제 환경이 편집됐습니다. 사용자 수정을 보존합니다.')


def guard(scene,q,*,input_reader=None,native_contacts=None,subject="해안"):
    reader=input_reader or inputs
    from building_creator.blender.adapters.environment import load_environment,EnvironmentAdapter,facts
    from building_creator.blender.adapters.restoration import value
    from building_creator.blender.road_runtime import observed
    from building_creator.blender.coast_runtime import contacts as coast_contacts
    contacts=native_contacts or coast_contacts
    env=load_environment(scene);changed=set(q['report']['changed_components'])
    check={'road_id':'','after':{'region_id':q['report']['region_id']},'region_ids':[q['report']['region_id']],'references':[]}
    initial={o.as_pointer():(facts(o),value(dict(o.items()))) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized'}
    def before():
        validate(scene,q,input_reader=reader,subject=subject);observed(scene,env,q['city'],check,changed)
        if initial!={o.as_pointer():(facts(o),value(dict(o.items()))) for o in EnvironmentAdapter(scene).objects(env.building_id)}:raise ValueError(subject+' 미리보기 이후 사용자 속성·연결이 바뀌었습니다.')
    def after(adapter):
        from building_creator.blender.road_crossing_runtime import verified_mesh
        if raw(scene)!=q['before'] or reader(scene)!=q['settings']:raise ValueError(subject+' 적용 중 원본 문서·입력이 바뀌었습니다.')
        accepted={o['bc_environment_component']:digest(facts(o)) for o in adapter.touched if o.get('bc_environment_component') in changed}
        for entry in q['plan'].components:
            matches=[o for o in adapter.objects(env.building_id) if o not in adapter.pending_delete and o.get('bc_environment_component')==entry.component_id]
            if entry.component_id in changed:verified_mesh(scene,q['environment'],entry,accepted,subject=subject+' 결과')
            elif len(matches)!=1 or (facts(matches[0]),value(dict(matches[0].items())))!=initial.get(matches[0].as_pointer()):raise ValueError('유지할 기존 환경이 변경됐습니다: '+entry.component_id)
        for obj in adapter.objects(env.building_id):
            if obj in adapter.pending_delete or obj.as_pointer() not in initial:continue
            old=initial[obj.as_pointer()][1];now=value(dict(obj.items()))
            if {k:v for k,v in old.items() if k not in managed}!={k:v for k,v in now.items() if k not in managed}:raise ValueError(subject+' 적용 중 사용자 속성·부착물이 바뀌었습니다: '+obj.name)
        contacts(scene,q['environment'],q['plan'],accepted=accepted)
    before.after_apply=after
    return before


def preview(scene,q):
    import bpy
    from building_creator.operators import environment
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.core.frames import point
    env=load_environment(scene);r=q['report'];before=r['before'];after=r.get('after',dict(before,**r['requested']));frame=env.data['frames'][before['frame_id']]
    value={'owner':'COAST','document':q['environment'],'blockout_plan':q['plan']}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        def lines(record):
            a,b=record['shoreline'];length=__import__('math').dist(a,b);sign=1 if record['land_side']=='LEFT' else -1;n=[-(b[1]-a[1])/length*sign,(b[0]-a[0])/length*sign]
            return [point(frame,[p[0]+n[0]*distance,p[1]+n[1]*distance,record['level']+.02]) for distance in (0.,record['beach_width'],-record['shallow_width']) for p in (a,b)]
        value['original_batch']=batch_for_shader(shader,'LINES',{'pos':lines(before)});value['batch']=batch_for_shader(shader,'LINES',{'pos':lines(after)})
        if q['blocked']:value['invalid_batch']=value['batch']
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:area.tag_redraw()
