"""UI input capture, bpy-free worker preparation and fresh native guards."""
from copy import deepcopy
from building_creator.core.frames import point
from building_creator.core.values import digest

FIELDS=('region','water_mode','water_node_action','water_edge_action','water_node_id','water_edge_id','water_source_id','water_target_id','water_role','water_position','water_kind','water_width','water_depth','water_bank_width','water_wet_width','water_flow_speed','water_index')
_loaded={}


def inputs(scene):
    s=scene.bc_environment
    return tuple(tuple(getattr(s,k)) if k=='water_position' else getattr(s,k) for k in FIELDS)


def load(scene):
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.blender.road_runtime import raw
    env=load_environment(scene);s=scene.bc_environment
    if env is None:raise ValueError('기존 환경을 먼저 선택하세요.')
    category='water_nodes' if s.water_mode=='NODE' else 'water_edges';identity=s.water_node_id if s.water_mode=='NODE' else s.water_edge_id;record=env.data.get(category,{}).get(identity)
    if not record or record['region_id']!=s.region:raise ValueError('읽을 기존 수계와 소유 구역을 명시적으로 선택하세요.')
    original=None
    if s.water_mode=='NODE':s.water_role=record['role'];original=record['position']
    else:
        for name in ('kind','width','depth','bank_width','wet_width','flow_speed'):setattr(s,'water_'+name,record[name])
        s.water_source_id=record['source_id'];s.water_target_id=record['target_id']
        if 0<s.water_index<=len(record['control_points']):original=record['control_points'][s.water_index-1]
    if original is not None:s.water_position=point(env.data['frames'][record['frame_id']],original)
    _loaded[scene.as_pointer()]={'raw':raw(scene),'category':category,'identity':identity,'record':deepcopy(record),'point_index':s.water_index,'local_position':deepcopy(original),'display':dict(zip(FIELDS,inputs(scene)))}


def capture(scene):
    from building_creator.blender.adapters.environment import load_environment,load_environment_plan
    from building_creator.blender.adapters.city import load_city
    from building_creator.blender.road_runtime import raw,observed
    env,city=load_environment(scene),load_city(scene);s=scene.bc_environment
    if env is None or city is None or env.read_only or city.read_only:raise ValueError('편집 가능한 기존 환경·도시를 먼저 선택하세요.')
    region=env.data['regions'].get(s.region)
    if not region:raise ValueError('기존 소유 구역을 명시적으로 선택하세요.')
    signature=raw(scene);settings=inputs(scene);request=dict(zip(FIELDS,settings));check={'road_id':'','after':{'region_id':s.region},'references':[],'region_ids':[s.region]}
    observed(scene,env,city,check)
    if s.water_mode=='NODE' and s.water_node_action!='CREATE' and s.water_node!=s.water_node_id:raise ValueError('소유 구역의 기존 연결점을 다시 명시적으로 선택하세요.')
    if s.water_mode=='EDGE':
        if s.water_edge_action!='CREATE' and s.water_edge!=s.water_edge_id:raise ValueError('소유 구역의 기존 구간을 다시 명시적으로 선택하세요.')
        if s.water_edge_action=='CREATE' and (s.water_source!=s.water_source_id or s.water_target!=s.water_target_id):raise ValueError('소유 구역의 두 연결점을 명시적으로 선택하세요.')
    frame=env.data['frames'][region['frame_id']];request['local_position']=point(frame,s.water_position,inverse=True)
    loaded=_loaded.get(scene.as_pointer());identity=s.water_node_id if s.water_mode=='NODE' else s.water_edge_id;category='water_nodes' if s.water_mode=='NODE' else 'water_edges'
    if loaded and loaded['raw']==signature and loaded['category']==category and loaded['identity']==identity:
        record=loaded['record'];display=loaded['display']
        if loaded['local_position'] is not None and (category=='water_nodes' or s.water_index==loaded['point_index']):
            # RNA displays float32; edit only the world axes the user changed.
            # Re-inverting the rounded, unchanged world XY moves authored points.
            import math
            local=loaded['local_position'];world=point(frame,local);shown=display['water_position'];current=tuple(s.water_position)
            dx,dy=(0. if current[i]==shown[i] else current[i]-world[i] for i in (0,1))
            c,sine=math.cos(frame['yaw']),math.sin(frame['yaw'])
            request['local_position']=[local[0]+c*dx+sine*dy,local[1]-sine*dx+c*dy,local[2] if current[2]==shown[2] else current[2]-frame['origin'][2]]
        for name in ('width','depth','bank_width','wet_width','flow_speed'):
            key='water_'+name
            if name in record and request[key]==display[key]:request[key]=record[name]
    old=load_environment_plan(scene)
    if old is None:raise ValueError('기존 환경의 실현 계획을 먼저 복구하세요. 새 계획으로 추측해 대체하지 않습니다.')
    return env,city,old,request,signature,settings


def prepare(env,city,old,request):
    """Worker boundary. Copied documents, scalars and immutable plans only."""
    from building_creator.application.commands.water_network import node,edge
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.application.services.prepared_environment import PreparedEnvironment
    r=request
    try:
        if r['water_mode']=='NODE':
            action=r['water_node_action'];q=node(env,city,r['region'],action,node_id='' if action=='CREATE' else r['water_node_id'],position=r['local_position'] if action in ('CREATE','EDIT') else None,role=r['water_role'] if action in ('CREATE','EDIT') else None)
        else:
            action=r['water_edge_action'];args={'edge_id':'' if action=='CREATE' else r['water_edge_id'],'source_id':r['water_source_id'],'target_id':r['water_target_id'],'index':r['water_index']-1,'position':r['local_position']}
            if action in ('CREATE','EDIT'):args.update({name:r['water_'+name] for name in ('kind','width','depth','bank_width','wet_width','flow_speed')})
            q=edge(env,city,action,**args)
    except ValueError as exc:
        # Retain a blocked preview with explicit IDs even when a protection
        # rejects the command before a candidate document can be constructed.
        category='water_nodes' if r['water_mode']=='NODE' else 'water_edges';identity=r['water_node_id'] if category=='water_nodes' else r['water_edge_id'];before=deepcopy(env.data.get(category,{}).get(identity));after=deepcopy(before)
        nodes=[identity] if category=='water_nodes' and before else [];edges=[identity] if category=='water_edges' and before else [];points=[]
        if category=='water_nodes':
            edges=sorted(eid for eid,e in env.data.get('water_edges',{}).items() if identity in (e['source_id'],e['target_id']))
            if after and action=='EDIT':after['position']=list(r['local_position'])
        elif before:
            nodes=sorted({before['source_id'],before['target_id']});i=r['water_index']-1
            if 0<=i<len(before['point_ids']):
                points=[before['point_ids'][i]]
                if action=='MOVE_POINT':after['control_points'][i]=list(r['local_position'])
        q={'blocked':True,'environment':env,'city':city,'report':{'action':r['water_mode']+'_'+action,'node_id':identity if category=='water_nodes' else '','edge_id':identity if category=='water_edges' else '','before':before,'after':after,'affected_node_ids':nodes,'affected_edge_ids':edges,'affected_point_ids':points,'reasons':[str(exc)]}}
    from building_creator.core.water_network import report as graph_report
    q['report']['network_before']=graph_report(env.data)
    from building_creator.application.commands.water_network import level_impact
    levels=level_impact(env.data,q['report'])
    if levels is not None:q['report']['level_impact']=levels
    q.update(plan=old,candidate=q['environment']);q['report'].update(changed_components=[],removed_components=[])
    if not q['blocked']:
        try:
            plan,planner=prepare_environment(q['environment'],env,old);q.update(plan=plan,prepared=PreparedEnvironment.capture(env,q['environment'],old,plan,planner))
        except ValueError as exc:q['blocked']=True;q['environment']=env;q['report']['reasons'].append(str(exc))
    return q


def finalize(scene,env,city,old,request,signature,settings,q):
    from building_creator.blender.adapters.environment import EnvironmentAdapter,facts
    from building_creator.blender.road_runtime import raw,observed
    from building_creator.blender.adapters.restoration import value
    from building_creator.blender.water_runtime import contacts
    if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('수계 준비 중 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
    r=q['report'];check={'road_id':'','after':{'region_id':request['region']},'references':[],'region_ids':[request['region']]};plan=q['plan'];changed=set();removed=set()
    try:
        observed(scene,env,city,check)
        if q['blocked']:return q
        changed={e.component_id for e in plan.components if e.component_id not in old.component_index or e.hash!=old.component_index[e.component_id].hash};removed=set(old.component_index)-set(plan.component_index)
        gids={env.data['regions'][request['region']]['ground_id']};allowed=set(r['affected_node_ids'])|set(r['affected_edge_ids'])
        for cid in changed|removed:
            e=plan.component_index.get(cid) or old.component_index[cid];g=e.payload['geometry'];semantic=e.component['semantic']
            if g.get('water_identity') in allowed:continue
            if any(semantic.startswith('terrain:'+gid+':') for gid in gids):continue
            raise ValueError('명시한 수계·지형 밖의 형상이 달라집니다. 자동 변경하지 않습니다: '+cid)
        observed(scene,env,city,check,changed|removed)
        managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_water_surface','bc_locked','bc_detached'}
        for obj in EnvironmentAdapter(scene).objects(env.building_id):
            if obj.get('bc_environment_component') in removed and set(obj.keys())-managed:raise ValueError('삭제할 수계의 실제 사용자 속성·부착물을 먼저 보존하세요: '+obj.name)
        contacts(scene,q['environment'],plan,planned=True)
    except ValueError as exc:q['blocked']=True;q['environment']=env;r['reasons'].append(str(exc));return q
    def native():return {o.as_pointer():(facts(o),value(dict(o.items()))) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    initial=native()
    def validate():
        if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('수계 미리보기 이후 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
        observed(scene,env,city,check,changed|removed)
        if initial!=native():raise ValueError('수계 미리보기 이후 실제 환경·사용자 속성이 변경됐습니다.')
        contacts(scene,q['environment'],plan,planned=True)
    def after_apply(adapter):
        from building_creator.blender.road_crossing_runtime import verified_mesh
        from building_creator.blender.water_runtime import verify_mesh
        if raw(scene)!=signature:raise ValueError('수계 적용 중 원본 문서가 변경됐습니다.')
        accepted={o['bc_environment_component']:digest(facts(o)) for o in adapter.touched if o.get('bc_environment_component') in changed}
        for e in plan.components:
            matches=[o for o in adapter.objects(env.building_id) if o not in adapter.pending_delete and o.get('bc_environment_component')==e.component_id]
            if e.component_id in changed:
                if e.geometry_value('water_identity'):verify_mesh(scene,q['environment'],e,accepted)
                else:verified_mesh(scene,q['environment'],e,accepted,subject='수계 지면')
            elif e.geometry_value('kind') not in ('ENV_EXTERNAL','ENV_GROUND_LINK'):
                if len(matches)!=1 or (facts(matches[0]),value(dict(matches[0].items())))!=initial.get(matches[0].as_pointer()):raise ValueError('유지할 기존 환경이 변경됐습니다: '+e.component_id)
        for obj in adapter.objects(env.building_id):
            if obj in adapter.pending_delete or obj.as_pointer() not in initial:continue
            before=initial[obj.as_pointer()][1];now=value(dict(obj.items()))
            if {k:v for k,v in before.items() if k not in managed}!={k:v for k,v in now.items() if k not in managed}:raise ValueError('수계 적용 중 기존 사용자 속성·부착물이 변경됐습니다: '+obj.name)
        contacts(scene,q['environment'],plan,accepted=accepted)
    validate.after_apply=after_apply;q['validate']=validate;r.update(changed_components=sorted(changed),removed_components=sorted(removed));return q


def preview(scene,q):
    import bpy
    from building_creator.operators import environment
    from building_creator.core.water_surface import layout
    from building_creator.blender.adapters.environment import load_environment
    old=load_environment(scene);candidate=q['candidate'];report=q['report'];lines=[];original=[]
    def boundaries(document,target):
        try:surfaces=layout(document.data)
        except (ValueError,KeyError):return
        for s in surfaces.values():
            if s['identity'] not in set(report['affected_node_ids']+report['affected_edge_ids']):continue
            frame=document.data['frames'][s['frame_id']];level=max(v[2] for v in s['water_vertices'])+.1
            for a,b in zip(s['outline'],s['outline'][1:]+s['outline'][:1]):target.extend(point(frame,[*p,level]) for p in (a,b))
    boundaries(old,original);boundaries(candidate,lines)
    if q['blocked'] and report.get('after') and report.get('edge_id'):
        from building_creator.core.water_network import route
        edge=report['after']
        try:
            frame=old.data['frames'][edge['frame_id']];path=route(candidate.data,edge)
            for a,b in zip(path,path[1:]):lines.extend(point(frame,p) for p in (a,b))
        except (ValueError,KeyError):pass
    if report.get('after') and report.get('node_id'):
        n=report['after'];frame=old.data['frames'][n['frame_id']];p=n['position']
        for axis in (0,1):
            for delta in (-.5,.5):v=list(p);v[axis]+=delta;lines.append(point(frame,v))
    value={'owner':'WATER','document':candidate,'blockout_plan':q['plan']}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');value['batch']=batch_for_shader(shader,'LINES',{'pos':lines});value['original_batch']=batch_for_shader(shader,'LINES',{'pos':original})
        if q['blocked']:value['invalid_batch']=value['batch']
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:area.tag_redraw()
