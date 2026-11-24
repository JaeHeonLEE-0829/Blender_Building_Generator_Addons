"""Joint fence inputs use the existing environment realization transaction."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.fence_runtime import raw,inputs,prepare
from building_creator.core.frames import point
from building_creator.core.parcels import root

def proposal(scene):
    from building_creator.application.commands.shared_fences import propose
    from building_creator.blender.ground_sources import surface
    env=load_environment(scene);city=load_city(scene);s=scene.bc_environment
    if env is None or env.read_only or city is None:raise ValueError('편집 가능한 기존 환경·도시가 필요합니다.')
    p=env.data.get('parcels',{}).get(s.fence_parcel_id)
    if p is None:raise ValueError('첫째 필지를 명시적으로 선택하세요.')
    signature=raw(scene);settings=inputs(scene);plan=load_environment_plan(scene);sampler=surface(scene,env,root(env.data,p['ground_id']),plan=plan)[0];frame=env.data['frames'][p['frame_id']]
    def sample(q):
        world=point(frame,q);return sampler(*world[:2])-frame['origin'][2]
    import json
    selected=json.loads(s.fence_shared_confirm_ids)
    if not isinstance(selected,list) or any(type(v) is not str for v in selected):raise ValueError('공유 담장 공동 확인 대상이 올바르지 않습니다.')
    if s.fence_action=='RESTORE':
        from building_creator.application.commands.fences import restore
        return prepare(scene,restore(env,city,s.fence_parcel_id,s.fence_retired_id,confirmed_parcels=selected),signature,settings)
    result=propose(env,city,s.fence_parcel_id,s.fence_edge,s.fence_shared_parcel_id,s.fence_shared_edge,s.fence_action,fence_id=s.fence_shared_id,kit=s.fence_kit,material=s.fence_material,height=s.fence_height,inset=s.fence_shared_inset,mode=s.fence_mode,omitted=s.fence_omitted,gate_kind=s.fence_gate,sample=sample,joint_parcel_ids=selected)
    return prepare(scene,result,signature,settings)

def load(scene):
    env=load_environment(scene);s=scene.bc_environment
    if not s.fence_shared_id:
        s.fence_action='CREATE';s.fence_gate='NONE';s.message='두 필지·양쪽 경계 구간을 확인하세요. 이격 양수는 첫째 필지 방향입니다.';return
    f=env.data.get('fences',{}).get(s.fence_shared_id)
    if not f or not f.get('shared'):raise ValueError('기존 공유 담장을 명시적으로 선택하세요.')
    from building_creator.core.shared_boundary_spans import extended,validate as validate_span
    if extended(f):
        rows=validate_span(env.data,f);eid,edge=next(iter(f['edges'].items()));by_id={m['member_id']:m for m in f['shared']['members']}
        a=next(m for m in f['shared']['members'] if m['parcel_id']==f['parcel_id'] and m['points']==edge['points'])
        b=by_id[next(r['member_id'] for r in rows if r['side']!=f['shared']['spine']['normal_sign'])]
    else:a,b=f['shared']['members']
    s.fence_shared_confirm_ids='[]';s.fence_parcel_id=a['parcel_id'];s.fence_shared_parcel_id=b['parcel_id']
    s.fence_edge=env.data['parcels'][a['parcel_id']]['point_ids'].index(a['points'][0]);s.fence_shared_edge=env.data['parcels'][b['parcel_id']]['point_ids'].index(b['points'][0])
    e=next(iter(f['edges'].values()))
    for key in ('kit','material','height','mode','omitted'):setattr(s,'fence_'+key,e[key])
    s.fence_shared_inset=e['inset'];s.fence_gate='NONE';s.fence_action='EDIT';s.message='공유 담장·양쪽 경계 값 읽기 · '+('모든 소속 필지를 명시적으로 확인하세요.' if extended(f) else '두 대상만 공동 편집합니다.')
