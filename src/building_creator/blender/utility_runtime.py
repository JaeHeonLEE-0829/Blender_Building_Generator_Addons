"""Observe exact existing poles/curves, preview and atomically publish links."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import raw,observed
from building_creator.blender.utility_contacts import contacts,verify_existing
from building_creator.blender.adapters.restoration import value

FIELDS=('utility_action','utility_selection_id','utility_source_id','utility_target_id','utility_sag','utility_ground_clearance','utility_road_clearance','utility_cross_village','utility_retired_id')
MANAGED={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
def inputs(scene):return tuple(getattr(scene.bc_environment,k) for k in FIELDS)

def proposal(scene):
    from building_creator.application.commands.utility_connections import propose
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.blender.road_crossing_runtime import verified_mesh
    env,city=load_environment(scene),load_city(scene);s=scene.bc_environment
    if env is None or city is None:raise ValueError('기존 환경·도시 문서가 필요합니다.')
    signature=raw(scene);settings=inputs(scene);old=load_environment_plan(scene)
    q=propose(env,city,s.utility_action,span_id=s.utility_retired_id if s.utility_action=='RESTORE' else s.utility_selection_id,source_id=s.utility_source_id,target_id=s.utility_target_id,sag=s.utility_sag,clearance={'ground':s.utility_ground_clearance,'road':s.utility_road_clearance},allow_cross_village=s.utility_cross_village);r=q['report'];q.update(plan=old,before=signature);r.update(changed_components=[],removed_components=[])
    if q['blocked']:return q
    plan,_=prepare_environment(q['environment'],env,old);changed={e.component_id for e in plan.components if e.component_id not in old.component_index or e.hash!=old.component_index[e.component_id].hash};removed=set(old.component_index)-set(plan.component_index);allowed={'wire:'+wid for v in (r['before'],r['after']) if v for wid in (x['wire_id'] for x in v['channels'].values())}
    outside={cid:(plan.component_index.get(cid) or old.component_index[cid]).component['semantic'] for cid in changed|removed if (plan.component_index.get(cid) or old.component_index[cid]).component['semantic'] not in allowed}
    if outside:raise ValueError('명시한 전선 범위 밖의 기존 형상이 달라집니다: '+str(outside))
    refs={v['facility_id'] for v in r['references']};poles=[e for e in old.components if e.component['semantic'] in {'facility:'+fid for fid in refs}];protected={e.component_id for e in poles}
    roads=sorted({env.data['facilities'][fid]['surface_binding']['road_id'] for fid in refs if env.data['facilities'][fid].get('surface_binding')});check={'road_id':'','road_ids':roads,'region_ids':sorted({ref['region_id'] for ref in r['references']}),'after':{'region_id':r['references'][0]['region_id']},'references':[]}
    def verify_poles():
        for e in poles:verified_mesh(scene,env,e,subject='전선 끝 전신주')
    verify_poles();observed(scene,env,city,check,changed|removed|protected)
    for obj in EnvironmentAdapter(scene).objects(env.building_id):
        if obj.get('bc_environment_component') in changed|removed and obj.children:raise ValueError('변경할 실제 전선의 사용자 부착물을 먼저 보존하세요: '+str(obj.get('bc_environment_component')))
        if obj.get('bc_environment_component') in removed and (obj.children or set(obj.keys())-MANAGED):raise ValueError('삭제할 실제 전선의 사용자 속성·부착물을 먼저 보존하세요: '+str(obj.get('bc_environment_component')))
    def state():return {o.as_pointer():(o.data.as_pointer(),facts(o),value(dict(o.items())),tuple(map(tuple,o.matrix_world))) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    native=state()
    try:contacts(scene,q['environment'],plan,planned=True)
    except ValueError as exc:
        q.update(environment=env,blocked=True);r['reasons'].append(str(exc));return q
    def validate():
        if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('전선 미리보기 이후 문서·입력이 달라졌습니다. 다시 미리보기하세요.')
        verify_poles();observed(scene,env,city,check,changed|removed|protected)
        if native!=state():raise ValueError('전선 미리보기 이후 실제 환경·잠금·사용자 속성이 달라졌습니다.')
        contacts(scene,q['environment'],plan,planned=True)
    def after_apply(adapter):
        if raw(scene)!=signature:raise ValueError('전선 적용 중 문서가 달라졌습니다.')
        verify_poles()
        for e in plan.components:
            if e.geometry_value('kind') in ('ENV_EXTERNAL','ENV_GROUND_LINK'):continue
            matches=[o for o in adapter.objects(env.building_id) if o not in adapter.pending_delete and o.get('bc_environment_component')==e.component_id]
            if len(matches)!=1:raise ValueError('전선 적용 결과의 누락·중복입니다: '+e.component_id)
            obj=matches[0];before=native.get(obj.as_pointer())
            if e.component_id not in changed:
                if before!=(obj.data.as_pointer(),facts(obj),value(dict(obj.items())),tuple(map(tuple,obj.matrix_world))):raise ValueError('전선 적용 중 유지할 기존 자원이 달라졌습니다: '+e.component_id)
            else:
                verify_existing(obj,e.payload['geometry'])
                if before and {k:v for k,v in before[2].items() if k not in MANAGED}!={k:v for k,v in value(dict(obj.items())).items() if k not in MANAGED}:raise ValueError('전선 적용 중 기존 사용자 속성이 달라졌습니다: '+e.component_id)
    validate.after_apply=after_apply;q.update(validate=validate,plan=plan);r.update(changed_components=sorted(changed),removed_components=sorted(removed));return q

def preview(scene,q):
    import bpy
    from building_creator.operators import environment
    from building_creator.core.utility_connections import layout
    from building_creator.core.frames import point
    value={'owner':'UTILITY','document':q['environment'],'blockout_plan':q['plan']}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        lines=[]
        for span in (q['report']['before'],q['report']['after']):
            if not span:continue
            try:curves=layout(q['environment'].data,span)
            except ValueError:continue  # The panel retains the explicit reason.
            for c in curves:
                for a,b in zip(c['points'],c['points'][1:]):lines.extend(point(c['frame'],p) for p in (a,b))
        value['batch']=batch_for_shader(gpu.shader.from_builtin('UNIFORM_COLOR'),'LINES',{'pos':lines})
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:area.tag_redraw()
