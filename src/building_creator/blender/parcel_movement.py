"""Observe and verify existing movement, then publish through the combined adapter."""
import math
from building_creator.blender.road_runtime import raw,observed,planned_surface
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,root_for,roots
from building_creator.core.frames import point
from building_creator.core.parcels import root
from building_creator.core.values import digest

FIELDS=('move_mode','move_placement_id','move_parcel_id','move_delta','move_follow')
_envelope_cache={}

def _cached_envelope(bid):
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import envelope
    plan=load_plan(bid)
    key=(bid,plan.input_hash)
    cached=_envelope_cache.get(key)
    if cached is None:
        if len(_envelope_cache)>=128:_envelope_cache.clear()
        cached=envelope(plan)
        _envelope_cache[key]=cached
    return cached

def inputs(scene):
    s=scene.bc_environment
    return (s.move_mode,s.move_placement_id,s.move_parcel_id,tuple(s.move_delta),s.move_follow,s.reconnect_road_id,s.reconnect_segment_id,s.reconnect_site_id,s.reconnect_gate_id,s.reconnect_along,s.move_group_ids,s.access_action,s.access_index,tuple(s.access_position),s.access_vehicle_width,s.access_vehicle_transition,s.access_vehicle_end,s.access_surface_action,s.access_entry_radius,s.access_entry_arrival)

def proposal(scene,*,mode=None,placement_id=None,parcel_id=None,delta=None,follow=None):
    from building_creator.operators.city import shapes
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import placed
    from building_creator.core.regions import overlap
    from building_creator.application.commands.parcel_movement import propose
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.blender import environment_observations as observations
    from building_creator.core.fences import layout,access,sample_points
    from building_creator.core.vegetation import layout_conflicts
    from copy import deepcopy
    env,city=load_environment(scene),load_city(scene);s=scene.bc_environment
    if env is None or city is None:raise ValueError('기존 환경·도시 문서가 필요합니다.')
    signature=raw(scene);settings=inputs(scene);info=deepcopy(shapes(scene,city))
    for bid,shape in info.items():shape['body']=_cached_envelope(bid)
    if (mode or s.move_mode)=='ACCESS_SURFACE':
        from building_creator.application.commands.access_surface import propose as paving
        # Explicit UI millimetres: canonicalise RNA float transport at the
        # input boundary, never geometric/contact verification tolerances.
        from building_creator.assets.industrial_vehicle import resolve as vehicle_asset
        entry={'version':'1.0.0','asset_binding':vehicle_asset()['binding'],'radius':round(s.access_entry_radius,3),'arrival':s.access_entry_arrival} if s.access_surface_action=='SET' else None
        p=paving(env,city,s.move_parcel_id,s.reconnect_site_id,s.reconnect_gate_id,width=round(s.access_vehicle_width,3),transition=round(s.access_vehicle_transition,3),end_index=s.access_vehicle_end-1,shapes=info,entry_action=s.access_surface_action,entry=entry)
    elif (mode or s.move_mode)=='ACCESS':
        from building_creator.application.commands.access import propose as edit_access
        p=edit_access(env,city,s.move_parcel_id,s.reconnect_site_id,s.access_action,s.access_index-1,list(s.access_position),info)
    elif (mode or s.move_mode)=='RECONNECT':
        from building_creator.application.commands.frontage_reconnection import propose as reconnect
        p=reconnect(env,city,s.move_parcel_id,s.reconnect_road_id,s.reconnect_segment_id,s.reconnect_site_id,s.reconnect_along,info,s.reconnect_gate_id)
    else:
        import json
        p=propose(env,city,mode or s.move_mode,placement_id if placement_id is not None else s.move_placement_id,parcel_id if parcel_id is not None else s.move_parcel_id,list(delta) if delta is not None else list(s.move_delta),info,s.move_follow if follow is None else follow,parcel_ids=json.loads(s.move_group_ids) if (mode or s.move_mode)=='GROUP' else ())
    p['before']=signature;r=p['report'];old_plan=load_environment_plan(scene)
    if p['blocked']:return p
    try:
        item=env.data['parcels'][r['parcel_id']];references=[{'parcel_id':pid} for pid in r.get('parcel_ids',[r['parcel_id']])]
        for fid in r['revalidated_fences']:
            f=env.data['fences'][fid]
            references.extend({'parcel_id':m['parcel_id']} for m in f.get('shared',{}).get('members',[]))
        check_report={'road_id':'','road_ids':r['road_ids'],'after':item,'references':references}
        plan,_=prepare_environment(p['environment'],env,old_plan)
        changed={e.component_id for e in plan.components if e.component_id not in old_plan.component_index or e.hash!=old_plan.component_index[e.component_id].hash};removed=set(old_plan.component_index)-set(plan.component_index)
        if removed:raise ValueError('이동이 기존 환경 ID를 제거합니다: '+str(sorted(removed)))
        allowed={'site:'+sid for sid in r['site_ids']}|({'parcel:'+pid for pid in r.get('parcel_ids',[r['parcel_id']])} if r['action'] in ('PARCEL','GROUP') else set())
        from building_creator.core.fence_topology import identities as fence_identities
        from building_creator.core.fences import layout as fence_layout
        fence_semantics=set();protected_fences=set()
        for fid in set(r['fence_ids']+r['revalidated_fences']):
            f=env.data['fences'][fid];protected_fences.update(fence_identities(f,fence_layout(env.data,f)))
        for fid in r['fence_ids']:
            f=p['environment'].data['fences'][fid];fence_semantics.update(fence_identities(f,fence_layout(p['environment'].data,f)))
        gids={root(env.data,env.data['sites'][sid]['ground_id']) for sid in r['site_ids']}
        for cid in changed:
            e=plan.component_index[cid];sem=e.component['semantic']
            if sem in allowed or any(sem.startswith('terrain:'+gid+':') or sem=='mesh:'+gid for gid in gids):continue
            if r['action'] in ('PARCEL','GROUP') and sem in fence_semantics:continue
            if r['action'] in ('PARCEL','GROUP') and sem in {'yard:'+y['yard_id'] for y in r.get('yards',[]) if y['moved']}:continue
            raise ValueError('이동 범위 밖의 형상이 달라집니다: '+sem)
        old_scatter={e.component_id:e for e in old_plan.components if '"kind":"ENV_SCATTER"' in e.canonical_payload and e.geometry_value('kind')=='ENV_SCATTER'}
        new_scatter={e.component_id:e for e in plan.components if '"kind":"ENV_SCATTER"' in e.canonical_payload and e.geometry_value('kind')=='ENV_SCATTER'}
        if set(old_scatter)!=set(new_scatter) or any(
            old_e.hash!=new_scatter[cid].hash and old_e.payload['geometry']!=new_scatter[cid].payload['geometry']
            for cid,old_e in old_scatter.items()):
            raise ValueError('기존 식생의 위치·변형·크기·회전을 보존할 수 없습니다. 명시적으로 식생을 먼저 편집하세요.')
        protected={e.component_id for e in old_plan.components if e.component['semantic'] in {'site:'+sid for sid in r['site_ids']} or e.component['semantic'] in protected_fences}
        observed(scene,env,city,check_report,changed|protected)
        def native_digests():
            return {o.as_pointer():o.get('bc_environment_realized') if observations.trusted(env.building_id,o) else digest(facts(o)) for o in EnvironmentAdapter(scene).objects(env.building_id)}
        before_native=native_digests()
        def environment_properties():
            from building_creator.blender.adapters.restoration import value
            return {o.as_pointer():value(dict(o.items())) for o in EnvironmentAdapter(scene).objects(env.building_id)}
        properties_before=environment_properties()
        def root_state(obj):
            from building_creator.blender.adapters.restoration import value
            return (tuple(v for row in obj.matrix_world for v in row),{k:value(v) for k,v in obj.items()},obj.empty_display_size,obj.instance_collection.as_pointer() if obj.instance_collection else None)
        root_before={o['bc_city_placement_id']:root_state(o) for o in roots(scene)}
        from mathutils import Matrix,Euler,Vector
        current_world=city.world_placements(env.data['frames'])
        for obj in roots(scene):
            pose=current_world[obj['bc_city_placement_id']]
            expected=Matrix.LocRotScale(Vector(pose['position']),Euler((0,0,pose['yaw']),'XYZ'),Vector((1,1,1)))
            if tuple(v for row in obj.matrix_world for v in row)!=tuple(v for row in expected for v in row):raise ValueError('실제 건물의 미세 직접 변환을 먼저 보존하세요: '+obj['bc_city_placement_id'])
        for pid in r['placement_ids']:
            obj=root_for(scene,pid)
            if obj is None or obj.get('bc_locked') or obj.get('bc_detached') or obj.parent or obj.constraints or obj.animation_data or abs(obj.empty_display_size-.2)>1e-6:raise ValueError('기존 건물의 누락·잠금·분리·사용자 변환 연결/표시를 먼저 보존하세요: '+pid)
            # A source-contained yard cannot be left behind by moving a collection
            # instance. Refuse rather than silently move independently authored plants.
            if r['action']=='HOUSE' and any(e.component.get('component_type')=='VEGETATION' and (e.payload['geometry'].get('vertices') or e.payload['geometry'].get('points')) for e in load_plan(city.data['placements'][pid]['design_id']).components):raise ValueError('설계 내부 조경을 분리하지 않고 집만 이동할 수 없습니다: '+pid)
        if r['action']=='ACCESS_SURFACE':
            for pid in r['fixed_placement_ids']:
                obj=root_for(scene,pid)
                if obj is None or obj.get('bc_locked') or obj.get('bc_detached'):raise ValueError('차량 진입 대상 건물의 실제 누락·잠금·분리를 먼저 보존하세요: '+pid)
        obstacles=[]
        for pid,pose in city.data['placements'].items():
            if pid in r['placement_ids']:continue
            obstacles.append((pid,[point(env.data['frames'][pose['frame_id']],q) for q in placed(info[pose['design_id']]['body'],pose['position'][:2],pose['yaw'])]))
        for row in r['bodies']:
            world=[point(env.data['frames'][item['frame_id']],q) for q in row['body']]
            for pid,poly in obstacles:
                if overlap(world,poly)>1e-7:raise ValueError('기존 건물의 실제 형상·출입 여유와 충돌합니다: '+row['placement_id']+' / '+pid)
            for fid,f in p['environment'].data.get('fences',{}).items():
                parts=layout(p['environment'].data,f);access(p['environment'].data,f,parts)
                for part in parts:
                    poly=[point(env.data['frames'][f['frame_id']],q) for q in part.get('clearance_polygon',part['footprint'])]
                    if overlap(world,poly)>1e-7:raise ValueError('실제 건물·출입 여유와 담장·대문이 충돌합니다: '+row['placement_id']+' / '+fid+' / '+part['part_id'])
        layout_conflicts(env,old_plan,r['bodies'])
        if any(v['reasons'] for v in r['bodies']):raise ValueError(' / '.join(x for v in r['bodies'] for x in v['reasons']))
        def contacts(document,desired_plan,actual=False,verified=None):
            from building_creator.blender.fence_runtime import contacts as actual_contacts
            samples={}
            for fid in set(r['fence_ids']+r['revalidated_fences']):
                f=document.data['fences'][fid]
                if actual:actual_contacts(scene,document,desired_plan,f,accepted=verified);continue
                gid=root(document.data,f['ground_id'])
                if gid not in samples:samples[gid]=planned_surface(scene,document,desired_plan,gid)
                sample=samples[gid];frame=document.data['frames'][f['frame_id']]
                for part in layout(document.data,f):
                    sample.covered([point(frame,q) for q in part['footprint']]);queries=sample_points(part)
                    z=[sample(*point(frame,q)[:2])-frame['origin'][2] for q in queries]
                    if any(abs(a-b)>.001 for a,b in zip(z,f['samples'][part['part_id']],strict=True)):raise ValueError('담장·대문의 보호 접지 높이를 유지할 수 없습니다: '+fid+' / '+part['part_id'])
        contacts(p['environment'],plan)
        from building_creator.blender.yard_runtime import contacts as yard_contacts
        yard_contacts(scene,p['environment'],plan,planned=True)
        def protected_surfaces(sample=None):
            from building_creator.blender.road_runtime import protected_contacts
            from types import SimpleNamespace
            protected_env=env if r['action'] in ('RECONNECT','ACCESS','ACCESS_SURFACE') else SimpleNamespace(data={**env.data,'sites':{sid:v for sid,v in env.data['sites'].items() if sid not in r['site_ids']}})
            for gid in gids:
                old_surface=planned_surface(scene,env,old_plan,gid)
                new_surface=sample if sample is not None else planned_surface(scene,p['environment'],plan,gid)
                neighbors=set(env.data['parcels'])-set(r['parcel_ids']) if r['action']=='GROUP' else ()
                protected_contacts(protected_env,p['environment'],{'road_id':'','road_ids':[],'after':{**item,'ground_id':gid}},old_surface,new_surface,protected_parcels=neighbors)
                if r['action'] not in ('RECONNECT','PARCEL','GROUP'):continue
                from building_creator.core.fences import rectangle
                from building_creator.core.environment import segment_distance
                for sid in r['site_ids']:
                    site=p['environment'].data['sites'][sid]
                    if r['action']!='RECONNECT':
                        from building_creator.core.road_frontage import KEY,CURVED_VERSION
                        front=p['environment'].data['parcels'][site['parcel_id']].get('extensions',{}).get(KEY,{})
                        if front.get('version')!=CURVED_VERSION or not front.get('entry_target',{}).get('external_prefix'):continue
                    frame=p['environment'].data['frames'][site['frame_id']];a,b=[point(frame,v) for v in site['access'][:2]]
                    poly=rectangle(a,b,.95);new_surface.covered(poly)
                    for x,y in new_surface.contact_points(poly):
                        _,t=segment_distance(x,y,a,b);level=a[2]+t*(b[2]-a[2]);gap=level-new_surface(x,y)
                        if gap<-.011 or gap>.6:raise ValueError('외부 연결 통로의 기존 지면 돌출/하부 여유 0–0.6m를 보존할 수 없습니다: '+sid)
        protected_surfaces()
        from building_creator.blender.access_runtime import safety as access_safety
        access_safety(scene,env,p['environment'],plan,r)
        r['changed_components']=sorted(changed);r['references']=references
        def validate():
            if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('이동 미리보기 이후 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
            observed(scene,env,city,check_report,changed|protected)
            if root_before!={o['bc_city_placement_id']:root_state(o) for o in roots(scene)}:raise ValueError('미리보기 이후 실제 건물 변환·속성·부착물이 변경됐습니다.')
            if before_native!=native_digests():raise ValueError('미리보기 이후 실제 지면·담장·필지 속성이 변경됐습니다.')
            if properties_before!=environment_properties():raise ValueError('미리보기 이후 실제 환경의 사용자 속성·부착물이 변경됐습니다.')
        def after_apply(adapter):
            from array import array
            from mathutils import Matrix,Euler,Vector
            if raw(scene)!=signature:raise ValueError('이동 적용 도중 문서가 변경됐습니다.')
            verified={}
            pending_ptrs={o.as_pointer() for o in adapter.pending_delete}
            env_objects=adapter.objects(env.building_id)
            by_cid={}
            for o in env_objects:
                if o.as_pointer() not in pending_ptrs:
                    by_cid.setdefault(o.get('bc_environment_component'),[]).append(o)
            for e in adapter.ground_plan.components:
                raw_payload=e.canonical_payload
                if ('"kind":"ENV_GROUND_LINK"' in raw_payload or '"kind":"ENV_EXTERNAL"' in raw_payload) and e.geometry_value('kind') in ('ENV_GROUND_LINK','ENV_EXTERNAL'):continue
                objs=by_cid.get(e.component_id,())
                if len(objs)!=1:raise ValueError('이동 결과 환경 오브젝트가 누락·중복됐습니다: '+e.component_id)
                obj=objs[0]
                if e.component_id not in changed:
                    actual=obj.get('bc_environment_realized') if observations.trusted(env.building_id,obj) else digest(facts(obj))
                    if actual!=before_native.get(obj.as_pointer()):raise ValueError('유지할 환경이 변경됐습니다: '+e.component_id)
                    continue
                g=e.payload['geometry']
                vertices=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',vertices);fr=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(fr['origin']))@Euler((0,0,fr['yaw']),'XYZ').to_matrix().to_4x4()
                if vertices.tobytes()!=array('f',[v for q in g['vertices'] for v in q]).tobytes() or [list(x.vertices) for x in obj.data.polygons]!=g['faces'] or tuple(v for row in obj.matrix_world for v in row)!=tuple(v for row in matrix for v in row):raise ValueError('실제 이동 형상이 계획과 다릅니다: '+e.component_id)
                # The adapter has not published its new observation hashes yet.
                # Only meshes just compared to exact planned bytes are eligible;
                # surface sampling still reads the actual evaluated Blender mesh.
                verified[e.component_id]=digest(facts(obj))
            world=p['city'].world_placements(p['environment'].data['frames'])
            for obj in roots(scene):
                pid=obj['bc_city_placement_id']
                if pid not in r['placement_ids']:
                    if root_state(obj)!=root_before[pid]:raise ValueError('다른 건물이 변경됐습니다: '+pid)
                    continue
                pose=world[pid];expected=Matrix.LocRotScale(Vector(pose['position']),Euler((0,0,pose['yaw']),'XYZ'),Vector((1,1,1)))
                if tuple(v for row in obj.matrix_world for v in row)!=tuple(v for row in expected for v in row):raise ValueError('실제 건물 이동이 계획과 다릅니다: '+pid)
                keys={'bc_city_plan_hash','bc_city_realized_hash'}
                if {k:v for k,v in root_state(obj)[1].items() if k not in keys}!={k:v for k,v in root_before[pid][1].items() if k not in keys}:raise ValueError('건물 사용자 속성이 변경됐습니다: '+pid)
            contacts(p['environment'],adapter.ground_plan,True,verified)
            yard_contacts(scene,p['environment'],adapter.ground_plan,accepted=verified)
            managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
            properties_current=environment_properties()
            for obj in env_objects:
                if obj.as_pointer() in pending_ptrs:continue
                original=properties_before.get(obj.as_pointer())
                if original is None:raise ValueError('기존 환경 오브젝트 ID가 조용히 교체됐습니다.')
                current=properties_current[obj.as_pointer()]
                if {k:v for k,v in original.items() if k not in managed}!={k:v for k,v in current.items() if k not in managed}:raise ValueError('환경 사용자 속성·부착물이 변경됐습니다: '+str(obj.get('bc_environment_component')))
            access_safety(scene,env,p['environment'],adapter.ground_plan,r,actual=True,accepted=verified)
            from building_creator.blender.ground_sources import surface
            for gid in gids:protected_surfaces(surface(scene,p['environment'],gid,plan=adapter.ground_plan,accepted=verified)[0])
        validate.after_apply=after_apply;p.update(validate=validate,plan=plan)
    except (ValueError,KeyError,TypeError) as exc:r['reasons'].append(str(exc));p['blocked']=True
    return p
