"""Existing parcel settings, prepared plans and native environment guards."""
from copy import deepcopy
from building_creator.application.commands.cultivation import FIELDS,BOUNDARY_FIELDS,boundary,DEFAULTS
from building_creator.core.cultivation import record,known,follows,ROW_VERSION
from building_creator.core.values import digest
from building_creator.blender.coast_editor import raw

_loaded={}


def inputs(scene):return (scene.bc_environment.cultivation_id,*(getattr(scene.bc_environment,'cultivation_'+k) for k in FIELDS),scene.bc_environment.cultivation_operation,scene.bc_environment.cultivation_history)


def available(scene):
    if scene is None or not scene.get('bc_environment_document'):return False
    from building_creator.blender.display_environment import load_environment
    try:env=load_environment(scene)
    except Exception:return False
    if env is None or env.read_only:return False
    return (any(r.get('kind')=='COUNTRYSIDE' for r in env.data.get('regions',{}).values()) or
            any(record(p) is not None for p in env.data.get('parcels',{}).values()))


def load(scene):
    from building_creator.blender.adapters.environment import load_environment
    e=load_environment(scene);pid=scene.bc_environment.cultivation_id;p=e.data.get('parcels',{}).get(pid) if e else None
    if p is None:raise ValueError('읽을 기존 필지를 명시적으로 선택하세요.')
    mode=scene.bc_environment.cultivation_operation
    if mode in ('EDIT','TO_GENERAL'):
        if not known(record(p)):raise ValueError('선택 필지에는 기존 경작 설정이 없습니다. 새 경작 지정 또는 보관 복원을 선택하세요.')
        values={**record(p),'row_yaw':record(p).get('row_yaw',0.) if record(p)['version']==ROW_VERSION else 0.,'follow_terrain':follows(p)}
    elif mode=='RESTORE':
        from building_creator.core.cultivation_use import selected
        values=selected(p,scene.bc_environment.cultivation_history);values['follow_terrain']=values['version'] in ('1.1.0',ROW_VERSION);values['row_yaw']=values.get('row_yaw',0.) if values['version']==ROW_VERSION else 0.
    else:values=deepcopy(DEFAULTS)
    values.update(boundary(p))
    for k in FIELDS:setattr(scene.bc_environment,'cultivation_'+k,str(values[k]) if k=='seed' else values[k])
    _loaded[scene.as_pointer()]={'raw':raw(scene),'inputs':inputs(scene),'values':deepcopy(values)}


def capture(scene):
    from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
    from building_creator.blender.adapters.city import load_city
    from building_creator.validation.reconciliation import reconcile
    e=load_environment(scene);city=load_city(scene);plan=load_environment_plan(scene);settings=inputs(scene);loaded=_loaded.get(scene.as_pointer())
    if e is None or city is None or e.read_only or city.read_only or plan is None:raise ValueError('편집 가능한 기존 환경·도시·실현 계획이 필요합니다.')
    if not loaded or loaded['raw']!=raw(scene) or loaded['inputs'][0]!=settings[0] or loaded['inputs'][len(FIELDS)+1:]!=settings[len(FIELDS)+1:]:raise ValueError('현재 필지·작업·보관 설정의 원본 값을 먼저 읽으세요.')
    bindings=EnvironmentAdapter(scene).bindings(e.building_id)
    if reconcile(plan,bindings):raise ValueError('기존 환경의 실제 사용자 편집·누락을 먼저 보존하세요.')
    changes={k:loaded['values'][k] if settings[i+1]==loaded['inputs'][i+1] else settings[i+1] for i,k in enumerate(FIELDS)}
    return e,city,plan,settings,raw(scene),digest(bindings),changes


def prepare(env,city,old,settings,signature,observation,changes):
    from building_creator.application.commands.cultivation import edit,set_use
    from building_creator.core.cultivation import EDIT_FIELDS
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.application.services.prepared_environment import PreparedEnvironment
    pid=settings[0];parcel=env.data['parcels'][pid]
    q={'blocked':False,'environment':env,'city':city,'before':signature,'settings':settings,'observation':observation,'original_plan':old,
       'report':{'parcel_id':pid,'operation':settings[-2],'history_id':settings[-1],**{k:parcel[k] for k in ('ground_id','region_id','owner_id','frame_id')},'before':deepcopy(parcel),'requested':changes,'reasons':[],'changed_components':[],'point_ids':list(parcel['point_ids'])}}
    try:
        changes=dict(changes)
        if type(changes['seed']) is not int:
            try:changes['seed']=int(changes['seed'],10)
            except (ValueError,TypeError):raise ValueError('작물 시드는 완전한 십진 정수로 입력하세요. 원래64비트 시드를 줄이지 않습니다.')
        mode=settings[-2]
        if mode=='EDIT':desired=edit(env,pid,**changes)
        else:desired=set_use(env,pid,mode,history_id=settings[-1],settings={k:changes[k] for k in EDIT_FIELDS})
        plan,planner=prepare_environment(desired,env,old)
        changed=[e.component_id for e in plan.components if e.component_id not in old.component_index or e.hash!=old.component_index[e.component_id].hash]
        removed=[cid for cid in old.component_index if cid not in plan.component_index];created=[cid for cid in plan.component_index if cid not in old.component_index]
        allowed={'parcel:'+pid,'cultivation:'+pid}
        if any(plan.component_index[k].component['semantic'] not in allowed for k in changed) or any(old.component_index[k].component['semantic']!='cultivation:'+pid for k in removed) or any(plan.component_index[k].component['semantic']!='cultivation:'+pid for k in created):raise ValueError('선택하지 않은 지형·건물·식생·도로·필지의 형상이 달라집니다. 자동 변경하지 않습니다.')
        q.update(environment=desired,plan=plan,prepared=PreparedEnvironment.capture(env,desired,old,plan,planner));q['report'].update(after=deepcopy(desired.data['parcels'][pid]),changed_components=changed+removed,created_components=created,removed_components=removed)
    except ValueError as exc:q['blocked']=True;q['report']['reasons'].append(str(exc));q['plan']=old
    return q


def validate(scene,q):
    from building_creator.blender.coast_editor import validate as validate_environment
    return validate_environment(scene,q,input_reader=inputs,subject='경작 필지')


def guard(scene,q):
    from building_creator.blender.coast_editor import guard as environment_guard
    from building_creator.blender.cultivation_runtime import contacts
    base=environment_guard(scene,q,input_reader=inputs,native_contacts=contacts,subject='경작 필지')
    def protect_retirement():
        from building_creator.blender.environment_materials import cultivation_retirement_candidates
        removed=set(q['report'].get('removed_components',()))
        cultivation_retirement_candidates([o for o in scene.objects if o.get('bc_environment_component') in removed])
    def before():
        base();protect_retirement()
        if q['report']['operation'] in ('CREATE','RESTORE'):
            from building_creator.blender.cultivation_runtime import obstacles
            obstacles(scene,q['environment'],q['plan'],q['report']['parcel_id'])
    def after(adapter):base.after_apply(adapter);protect_retirement()
    before.after_apply=after
    return before


def preview(scene,q):
    import bpy
    from building_creator.operators import environment
    from building_creator.core.frames import point
    before=q['report']['before'];after=q['report'].get('after',before);frame=q['environment'].data['frames'][before['frame_id']]
    value={'owner':'CULTIVATION','document':q['environment'],'blockout_plan':q['plan']}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        def lines(p,plan):
            v=record(p);result=[]
            if v is None:
                entry=next(e for e in plan.components if e.component['semantic']=='parcel:'+q['report']['parcel_id']);g=entry.payload['geometry']
                return [point(frame,g['vertices'][i+j]) for i in range(0,len(g['vertices']),4) for j in (0,1)]
            entry=next(e for e in plan.components if e.component['semantic']=='cultivation:'+q['report']['parcel_id'])
            if follows(p):
                g=entry.payload['geometry']
                return [point(frame,[a[0],a[1],a[2]+offset]) for offset in (0,v['dike_height'],v['crop_height']) for segment in g['boundary_segments'] for a in segment]
            for level in (v['level']+.04,v['level']+v['dike_height'],v['level']+v['crop_height']):
                loop=[point(frame,[*xy,level]) for xy in p['polygon']]
                result.extend(x for a,b in zip(loop,loop[1:]+loop[:1]) for x in (a,b))
            return result
        value['original_batch']=batch_for_shader(shader,'LINES',{'pos':lines(before,q['original_plan'])});value['batch']=batch_for_shader(shader,'LINES',{'pos':lines(after,q['plan'])})
        if q['blocked']:value['invalid_batch']=value['batch']
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for w in bpy.context.window_manager.windows:
        for area in w.screen.areas:area.tag_redraw()
