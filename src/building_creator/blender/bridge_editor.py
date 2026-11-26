"""Native capture and fresh guards around bpy-free bridge preparation."""
from copy import deepcopy
from building_creator.core.frames import point,edited_point
from building_creator.application.commands.bridges import PARAMETERS
from building_creator.core.values import digest

FIELDS=('region','bridge_action','bridge_id','bridge_kind','bridge_start','bridge_end','bridge_road_a_id','bridge_road_a_end','bridge_road_b_id','bridge_road_b_end','bridge_reset','bridge_coedit_roads',*('bridge_'+k for k in PARAMETERS))
_loaded={}
_companions={}


def set_companions(scene,bridge_id='',kind='',edits=None):
    """Bridges to re-lay together with the next edit of `bridge_id` as `kind` (cleared when empty)."""
    if edits:_companions[scene.as_pointer()]={'bridge_id':bridge_id,'kind':kind,'edits':deepcopy(edits)}
    else:_companions.pop(scene.as_pointer(),None)


def inputs(scene):
    s=scene.bc_environment
    return tuple(tuple(getattr(s,k)) if k in ('bridge_start','bridge_end') else getattr(s,k) for k in FIELDS)+(tuple((v.identity,v.selected) for v in s.bridge_waters),)


def choices(scene,preserve=True):
    from building_creator.blender.adapters.environment import load_environment
    s=scene.bc_environment;env=load_environment(scene);selected={v.identity for v in s.bridge_waters if v.selected} if preserve else set();s.bridge_waters.clear()
    if env is None:return
    for category in ('water_edges','water_nodes'):
        for identity,record in sorted(env.data.get(category,{}).items()):
            if record.get('region_id')!=s.region:continue
            row=s.bridge_waters.add();row.identity=identity;row.selected=identity in selected
            p=record['position'] if category=='water_nodes' else env.data['water_nodes'][record['source_id']]['position'];label=record.get('role',record.get('kind',''))
            row.title=label+' ('+', '.join(format(v,'.1f') for v in p)+') · '+identity[-6:]


def load(scene):
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.blender.road_runtime import raw
    s=scene.bc_environment;env=load_environment(scene);b=env.data.get('bridges',{}).get(s.bridge_id) if env else None
    _companions.pop(scene.as_pointer(),None)
    if not b or b['region_id']!=s.region:raise ValueError('기존 교량과 소유 구역을 명시적으로 선택하세요.')
    frame=env.data['frames'][b['frame_id']];s.bridge_kind=b['kind'];s.bridge_start,s.bridge_end=[point(frame,p) for p in b['points']]
    for key in PARAMETERS:setattr(s,'bridge_'+key,b[key]+frame['origin'][2] if key=='deck_height' else b[key])
    for prefix,ref in zip(('bridge_road_a','bridge_road_b'),b['road_endpoints']):
        setattr(s,prefix+'_id',ref['road_id']);setattr(s,prefix+'_end','START' if env.data['roads'][ref['road_id']]['point_ids'][0]==ref['point_id'] else 'END')
    choices(scene,False)
    for row in s.bridge_waters:row.selected=row.identity in b['water_ids']
    s.bridge_reset=False;s.bridge_coedit_roads=False
    _loaded[scene.as_pointer()]={'raw':raw(scene),'record':deepcopy(b),'display':dict(zip(FIELDS,inputs(scene)))}


def capture(scene):
    from building_creator.blender.adapters.environment import load_environment,load_environment_plan
    from building_creator.blender.adapters.city import load_city
    from building_creator.blender.road_runtime import raw,observed
    env,city=load_environment(scene),load_city(scene);s=scene.bc_environment
    if env is None or city is None or env.read_only or city.read_only:raise ValueError('편집 가능한 환경·도시가 필요합니다.')
    region=env.data['regions'].get(s.region)
    if region is None:raise ValueError('기존 소유 구역을 선택하세요.')
    if s.bridge_action!='CREATE' and s.bridge!=s.bridge_id:raise ValueError('해당 구역의 기존 교량을 명시적으로 다시 선택하세요.')
    observed(scene,env,city,{'road_id':'','after':{'region_id':s.region},'references':[],'region_ids':[s.region]})
    signature=raw(scene);settings=inputs(scene);request=dict(zip(FIELDS,settings));frame=env.data['frames'][region['frame_id']]
    request.update(local_points=[point(frame,getattr(s,key),inverse=True) for key in ('bridge_start','bridge_end')],water_ids=[v.identity for v in s.bridge_waters if v.selected]);request['bridge_deck_height']-=frame['origin'][2]
    refs=[]
    for prefix in ('bridge_road_a','bridge_road_b'):
        rid=getattr(s,prefix+'_id');road=env.data['roads'].get(rid);end=getattr(s,prefix+'_end');refs.append({'road_id':rid,'point_id':road['point_ids'][0 if end=='START' else -1] if road and road.get('point_ids') else ''})
    request['road_endpoints']=refs if s.bridge_kind=='ROAD' else []
    # The whole footbridge deck is walkway. The guided card hides the sidewalk field for it,
    # so a value left over from another bridge must not block the edit.
    if s.bridge_kind=='PEDESTRIAN':request['bridge_sidewalk']=0.
    pending=_companions.get(scene.as_pointer())
    request['companions']=deepcopy(pending['edits']) if pending and s.bridge_action=='EDIT' and pending['bridge_id']==s.bridge_id and pending['kind']==s.bridge_kind else None
    loaded=_loaded.get(scene.as_pointer())
    if loaded and loaded['raw']==signature and loaded['record']['bridge_id']==s.bridge_id:
        b,display=loaded['record'],loaded['display']
        for i,key in enumerate(('bridge_start','bridge_end')):request['local_points'][i]=edited_point(frame,b['points'][i],display[key],getattr(s,key))
        for key in PARAMETERS:
            field='bridge_'+key
            if getattr(s,field)==display[field]:request[field]=b[key]
    old=load_environment_plan(scene)
    if old is None:raise ValueError('원래 환경 실현 계획을 먼저 복구하세요. 새 계획으로 추측하지 않습니다.')
    return env,city,old,request,signature,settings


def refit(env,request):
    """Arguments that lay a free bridge again where only its width was changed, else None.

    A wider deck no longer fits between the landings its record holds: its square toe stands
    in the road it meets. Left where it was, the edit is refused for overlapping that road.
    The bridge is therefore planned again on its own line at the new width, as it would be
    placed new. Every other value the user did not touch follows that plan; one they changed
    is kept as they set it. `note` says what was done where the asked width did not fit as asked.
    """
    import math
    from building_creator.application.services.auto_merge import solve_bridge_resize
    r=request;b=env.data.get('bridges',{}).get(r['bridge_id'])
    if r['bridge_action']!='EDIT' or b is None or b['kind'] not in ('PEDESTRIAN','VEHICLE') or r['bridge_kind']!=b['kind'] or r.get('companions'):return None
    if all(abs(r['bridge_'+k]-b[k])<=1e-6 for k in ('width','sidewalk')):return None
    # Landings the user moved by hand are theirs; only an untouched line is planned again.
    if any(math.dist(p,q)>1e-3 for p,q in zip(r['local_points'],b['points'])):return None
    plan=solve_bridge_resize(env,b['bridge_id'],width=r['bridge_width'],sidewalk=r['bridge_sidewalk'])
    frame=env.data['frames'][b['frame_id']]
    planned={'deck_thickness':plan['deck_thickness'],'deck_height':plan['deck_height']-frame['origin'][2],'approach_length':plan['approach_length'],
             'pier_spacing':plan['pier_spacing'],'pier_size':plan['pier_size'],'channel_clearance':plan['channel_clearance']}
    values={k:v for k,v in planned.items() if abs(r['bridge_'+k]-b[k])<=1e-6}
    values.update(points=[point(frame,p,inverse=True) for p in (plan['world_start'],plan['world_end'])],width=plan['width'],sidewalk=plan['sidewalk'],water_ids=plan['water_ids'],reset=True)
    if plan.get('companions'):values['companions']=plan['companions']
    values['note']=plan.get('note','')
    return values


def prepare(env,city,old,request):
    from building_creator.application.commands.bridges import propose
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.application.services.prepared_environment import PreparedEnvironment
    r=request;action=r['bridge_action'];identity='' if action=='CREATE' else r['bridge_id']
    args={'bridge_id':identity}
    if action in ('CREATE','EDIT'):
        args.update(kind=r['bridge_kind'],points=r['local_points'],road_endpoints=r['road_endpoints'],water_ids=r['water_ids'],reset=r['bridge_reset'],coedit_roads=r['bridge_coedit_roads'],**{k:r['bridge_'+k] for k in PARAMETERS})
        if action=='EDIT' and r.get('companions'):args['companions']=r['companions']
    elif action=='RESET_FOUNDATIONS':args['foundation_embed']=r['bridge_foundation_embed']
    note=''
    try:
        fitted=refit(env,r)
        if fitted:note=fitted.pop('note');args.update(fitted)
        q=propose(env,city,r['region'],action,**args)
    except ValueError as exc:
        before=deepcopy(env.data.get('bridges',{}).get(identity));q={'environment':env,'city':city,'blocked':True,'report':{'action':action,'bridge_id':identity,'before':before,'after':before,'affected_bridge_ids':[identity] if identity else [],'affected_part_ids':[],'affected_road_ids':[],'water_ids':r['water_ids'],'reasons':[str(exc)]}}
    q.update(candidate=q['environment'],plan=old);q['report'].update(changed_components=[],removed_components=[],note=note)
    if not q['blocked']:
        try:
            plan,planner=prepare_environment(q['environment'],env,old);q.update(plan=plan,prepared=PreparedEnvironment.capture(env,q['environment'],old,plan,planner))
        except ValueError as exc:q['blocked']=True;q['environment']=env;q['report']['reasons'].append(str(exc))
    return q


def finalize(scene,env,city,old,request,signature,settings,q):
    from building_creator.blender.road_runtime import raw,observed
    from building_creator.blender.adapters.environment import EnvironmentAdapter,facts
    from building_creator.blender.adapters.restoration import value
    from building_creator.blender.bridge_runtime import contacts
    from building_creator.core.environment import bounds_of,intersects
    from building_creator.core.roads import influence_bounds
    if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('교량 준비 중 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
    r=q['report'];check={'road_id':'','after':{'region_id':request['region']},'references':[],'region_ids':[request['region']]};plan=q['plan'];changed={e.component_id for e in plan.components if e.component_id not in old.component_index or e.hash!=old.component_index[e.component_id].hash};removed=set(old.component_index)-set(plan.component_index)
    try:
        observed(scene,env,city,check)
        if q['blocked']:return q
        areas=[influence_bounds(road) for c in r.get('changed_roads',[]) for road in (c['before'],c['after'])];gid=env.data['regions'][request['region']]['ground_id']
        for cid in changed|removed:
            e=plan.component_index.get(cid) or old.component_index[cid];g=e.payload['geometry'];semantic=e.component['semantic']
            if g.get('bridge_id') in r['affected_bridge_ids'] or semantic in ['road:'+rid for rid in r['affected_road_ids']]:continue
            if semantic.startswith('terrain:'+gid+':') and areas and any(intersects(bounds_of(g['vertices']),box) for box in areas):continue
            raise ValueError('명시한 교량·공동 도로 영향 밖의 형상이 변경됩니다: '+cid)
        observed(scene,env,city,check,changed|removed)
        managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
        for obj in EnvironmentAdapter(scene).objects(env.building_id):
            if obj.get('bc_environment_component') in removed and set(obj.keys())-managed:raise ValueError('삭제할 교량 실제 사용자 속성·부착물을 먼저 보존하세요: '+obj.name)
        contacts(scene,q['environment'],plan,planned=True)
    except ValueError as exc:q['blocked']=True;q['environment']=env;r['reasons'].append(str(exc));return q
    def native():return {o.as_pointer():(facts(o),value(dict(o.items()))) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    initial=native()
    def validate():
        if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('교량 미리보기 이후 문서·입력이 변경됐습니다.')
        observed(scene,env,city,check,changed|removed)
        if native()!=initial:raise ValueError('교량 미리보기 이후 실제 환경·사용자 속성이 변경됐습니다.')
        contacts(scene,q['environment'],plan,planned=True)
    def after_apply(adapter):
        from building_creator.blender.road_crossing_runtime import verified_mesh
        if raw(scene)!=signature:raise ValueError('교량 적용 중 원본 문서가 변경됐습니다.')
        accepted={o['bc_environment_component']:digest(facts(o)) for o in adapter.touched if o.get('bc_environment_component') in changed}
        for e in plan.components:
            matches=[o for o in adapter.objects(env.building_id) if o not in adapter.pending_delete and o.get('bc_environment_component')==e.component_id]
            if e.component_id in changed:verified_mesh(scene,q['environment'],e,accepted,subject='교량·진입')
            elif e.geometry_value('kind') not in ('ENV_EXTERNAL','ENV_GROUND_LINK'):
                if len(matches)!=1 or (facts(matches[0]),value(dict(matches[0].items())))!=initial.get(matches[0].as_pointer()):raise ValueError('유지할 기존 환경이 변경됐습니다: '+e.component_id)
        for obj in adapter.objects(env.building_id):
            if obj in adapter.pending_delete or obj.as_pointer() not in initial:continue
            before=initial[obj.as_pointer()][1];now=value(dict(obj.items()))
            if {k:v for k,v in before.items() if k not in managed}!={k:v for k,v in now.items() if k not in managed}:raise ValueError('기존 환경의 사용자 속성·부착물이 변경됐습니다: '+obj.name)
        contacts(scene,q['environment'],plan,accepted=accepted)
    validate.after_apply=after_apply;q['validate']=validate;r.update(changed_components=sorted(changed),removed_components=sorted(removed));return q


def preview(scene,q):
    import bpy
    from building_creator.operators import environment
    from building_creator.core.bridges import shape,validate_record
    old=__import__('building_creator.blender.adapters.environment',fromlist=['load_environment']).load_environment(scene);r=q['report'];lines=[];original=[]
    for key,target in (('before',original),('after',lines)):
        b=r.get(key)
        if not b:continue
        try:
            validate_record(b,require_foundations=False);spec=shape(b);frame=old.data['frames'][b['frame_id']]
            for a,c in zip(spec['path'],spec['path'][1:]):
                for side in (-1,1):target.extend(point(frame,[p[0]+side*spec['normal'][0]*spec['total_width']/2,p[1]+side*spec['normal'][1]*spec['total_width']/2,p[2]+.1]) for p in (a,c))
            for p in spec['path']:target.extend(point(frame,[p[0]+side*spec['normal'][0]*spec['total_width']/2,p[1]+side*spec['normal'][1]*spec['total_width']/2,p[2]+.1]) for side in (-1,1))
            for support in spec['supports']:
                bottom=b.get('foundations',{}).get(support['part_id'],{}).get('bottom',support['top'])
                for a,c in zip(support['polygon'],support['polygon'][1:]+support['polygon'][:1]):
                    target.extend(point(frame,[*p,support['top']+.1]) for p in (a,c));target.extend(point(frame,[*a,z]) for z in (bottom,support['top']+.1))
        except (ValueError,KeyError,TypeError,ZeroDivisionError):continue
    value={'owner':'BRIDGE','document':q['candidate'],'blockout_plan':q['plan']}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');value['batch']=batch_for_shader(shader,'LINES',{'pos':lines});value['original_batch']=batch_for_shader(shader,'LINES',{'pos':original})
        if q['blocked']:value['invalid_batch']=value['batch']
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:area.tag_redraw()
