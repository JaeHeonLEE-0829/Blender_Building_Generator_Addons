"""Observed support capture, reconciliation, and atomic yard proposals."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.core.frames import point
from building_creator.core.parcels import root
from building_creator.core.yards import known,patches

FIELDS=('yard_parcel_id','yard_selection_id','yard_action','yard_polygon','yard_index','yard_position','yard_material','industrial_site_id','industrial_gate_id','industrial_turn_center','industrial_turn_radius','industrial_loading_center','industrial_loading_length','industrial_loading_width','industrial_loading_yaw','service_entry_side','service_loading_side','service_entry_radius','service_loading_radius','service_margin','service_loading_motion')
def inputs(scene):return tuple(tuple(v) if hasattr(v,'to_list') else v for v in (getattr(scene.bc_environment,k) for k in FIELDS))


def service_contacts(scene,document,*,ctx=None):
    from building_creator.core.industrial_clearance import KEY,validate_yard,hits
    from building_creator.blender.facility_runtime import user_obstacles
    from building_creator.blender.adapters.city import roots
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import envelope
    from mathutils import Vector
    targets=[(p,y) for p in document.data['parcels'].values() for y in patches(p.get('yard')) if KEY in y.get('extensions',{})]
    if not targets:return
    if ctx is not None:
        obstacles=ctx.user_obstacles
        buildings=[(pid,world) for pid,world,_ in ctx.building_envelopes[0]]
    else:
        obstacles=user_obstacles(scene);bodies={};buildings=[]
        for obj in roots(scene):
            bid=obj['bc_city_design_id']
            if bid not in bodies:bodies[bid]=envelope(load_plan(bid))
            buildings.append((obj['bc_city_placement_id'],[list(obj.matrix_world@Vector([*v,0])) for v in bodies[bid]]))
    for p,yard in targets:
        result=validate_yard(yard,yard['extensions'][KEY]);frame=document.data['frames'][p['frame_id']];levels=[q[2] for tri in yard['surface'] for q in tri];low=min(levels)+.025;high=max(levels)+.025+result['height']
        for label,poly,z0,z1 in obstacles:
            if z1-frame['origin'][2]<low or z0-frame['origin'][2]>high:continue
            local=[point(frame,q,inverse=True)[:2] for q in poly]
            if hits(result,local):raise ValueError('실제 사용자 자원이 차량 회차·하역 상부 여유를 막습니다: '+yard['yard_id']+' / '+label)
        for pid,poly in buildings:
            if hits(result,[point(frame,q,inverse=True)[:2] for q in poly]):raise ValueError('실제 건물 형상·부품 여유가 차량 운용 공간과 충돌합니다: '+yard['yard_id']+' / '+pid)

def contacts(scene,document,plan,*,planned=False,accepted=None,ctx=None):
    from building_creator.blender.ground_sources import surface
    from building_creator.blender.road_runtime import planned_surface
    from building_creator.core.ground_surface import barycentric
    from building_creator.core.frames import forward_projection
    cache={};frame_projs={}
    for pid,p in document.data.get('parcels',{}).items():
        y=p.get('yard')
        if not known(y):continue
        gid=root(document.data,p['ground_id']);frame_id=p['frame_id']
        proj=frame_projs.get(frame_id)
        if proj is None:proj=forward_projection(document.data['frames'][frame_id]);frame_projs[frame_id]=proj
        if gid not in cache:cache[gid]=planned_surface(scene,document,plan,gid) if planned else surface(scene,document,gid,plan=plan,accepted=accepted,ctx=ctx)[0]
        sample=cache[gid]
        for patch in patches(y):
            for triangle in patch['surface']:
                world=[proj(v) for v in triangle];sample.covered(world)
                for x,z in sample.contact_points(world):
                    weights=barycentric(x,z,*world)
                    if weights is None:continue
                    level=sum(v[2]*w for v,w in zip(world,weights))
                    if abs(level-sample(x,z))>.001:raise ValueError('소속 마당의 실제 지면 접지를 유지할 수 없습니다: '+pid+' / '+patch['yard_id'])

def proposal(scene):
    import json
    from building_creator.blender.road_runtime import raw,observed
    from building_creator.blender.ground_sources import surface
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.application.commands.yards import propose
    from building_creator.core.environment import polygon_distance
    from building_creator.core.vegetation import plant_radius
    env,city=load_environment(scene),load_city(scene);s=scene.bc_environment
    if env is None or city is None:raise ValueError('기존 환경·도시 문서가 필요합니다.')
    p=env.data.get('parcels',{}).get(s.yard_parcel_id)
    if p is None:raise ValueError('기존 소속 필지를 명시적으로 선택하세요.')
    signature=raw(scene);settings=inputs(scene);old=load_environment_plan(scene);frame=env.data['frames'][p['frame_id']]
    check={'road_id':'','road_ids':[],'after':p,'references':[{'parcel_id':s.yard_parcel_id}]}
    observed(scene,env,city,check)
    sampler=surface(scene,env,root(env.data,p['ground_id']),plan=old)[0]
    if s.yard_action=='CREATE':
        try:points=json.loads(s.yard_polygon)
        except (ValueError,TypeError) as exc:raise ValueError('마당 경계는 월드 XY 목록 [[x,y],...]입니다.') from exc
    else:points=None
    # Query observed triangles inside the parcel, not an invented replacement floor.
    world=[point(frame,v) for v in p['polygon']]
    triangles=[[point(frame,v,inverse=True) for v in tri] for tri in sampler.support_triangles(world)]
    industrial=None
    if s.yard_action=='SERVICE':
        import math
        industrial={'site_id':s.industrial_site_id,'gate_id':s.industrial_gate_id,'turn_center':point(frame,list(s.industrial_turn_center),inverse=True)[:2],'turn_radius':s.industrial_turn_radius,'loading_center':point(frame,list(s.industrial_loading_center),inverse=True)[:2],'loading_length':s.industrial_loading_length,'loading_width':s.industrial_loading_width,'loading_yaw':math.radians(s.industrial_loading_yaw)-frame['yaw']}
    connection=({'version':'1.1.0','entry_side':s.service_entry_side,'loading_side':s.service_loading_side,'entry_radius':round(s.service_entry_radius,3),'loading_radius':round(s.service_loading_radius,3),'margin':round(s.service_margin,3),'loading_motion':s.service_loading_motion} if s.yard_action=='LINK_SERVICE' else None)
    q=propose(env,city,s.yard_parcel_id,s.yard_action,yard_id=s.yard_selection_id,points=points,index=s.yard_index-1,position=list(s.yard_position),material=s.yard_material,surface_triangles=triangles,industrial=industrial,service_connection=connection)
    r=q['report'];plan,_=prepare_environment(q['environment'],env,old)
    changed={e.component_id for e in plan.components if e.component_id not in old.component_index or e.hash!=old.component_index[e.component_id].hash};removed=set(old.component_index)-set(plan.component_index)
    allowed={'yard:'+r['yard_id'],'parcel:'+r['parcel_id']}
    if s.yard_action in ('LINK_SERVICE','CLEAR_LINK'):
        from building_creator.core.industrial_clearance import KEY as INDUSTRIAL
        use=(r['after'] or r['before'])['extensions'][INDUSTRIAL];allowed.add('site:'+use['site_id'])
        r.update(site_ids=[use['site_id']],road_ids=[env.data['sites'][use['site_id']]['extensions']['org.buildingcreator.access_surface']['road_id']])
    for cid in changed|removed:
        entry=plan.component_index.get(cid) or old.component_index[cid]
        if entry.component['semantic'] not in allowed:raise ValueError('마당 편집 범위 밖의 기존 형상이 달라집니다: '+entry.component['semantic'])
    protected={e.component_id for e in old.components if e.component['semantic']=='yard:'+r['yard_id']}
    from building_creator.core.industrial_clearance import KEY as SERVICE,references as service_refs
    use=(r['after'] or r['before']).get('extensions',{}).get(SERVICE)
    if use:
        sid,site,fid,fence,part=service_refs(env.data,p,use)
        from building_creator.core.fences import layout
        from building_creator.core.fence_topology import identities
        semantics=identities(fence,layout(env.data,fence))|{'site:'+sid,'road:'+p['extensions']['org.buildingcreator.road_frontage']['road_id']}
        protected.update(e.component_id for e in old.components if e.component['semantic'] in semantics)
        from building_creator.blender.adapters.city import root_for
        obj=root_for(scene,site['placement_id'])
        if obj is None or obj.get('bc_locked') or obj.get('bc_detached'):raise ValueError('서비스 건물의 실제 누락·잠금·분리를 먼저 확인하세요: '+site['placement_id'])
    observed(scene,env,city,check,changed|removed|protected)
    for obj in EnvironmentAdapter(scene).objects(env.building_id):
        if obj.get('bc_environment_component') not in removed:continue
        managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
        extra=set(obj.keys())-managed
        if extra:raise ValueError('삭제할 실제 마당의 사용자 속성·부착물을 먼저 보존하세요: '+r['yard_id']+' / '+str(sorted(extra)))
    if r['after']:
        poly=r['after']['polygon']
        for e in old.components:
            if e.geometry_value('kind')!='ENV_SCATTER':continue
            g=e.payload['geometry'];other=g.get('frame',{'origin':[0,0,0],'yaw':0})
            for kind,rows in g['groups'].items():
                for row in rows:
                    v=point(frame,point(other,row[:3]),inverse=True)
                    if polygon_distance(*v[:2],poly)<plant_radius(kind,row[3])-1e-6:raise ValueError('마당 포장이 실제 기존 식생과 충돌합니다. 식생 브러시로 먼저 명시적으로 편집하세요: '+str(row[6] if len(row)>6 else row[:3]))
    contacts(scene,q['environment'],plan);service_contacts(scene,q['environment'])
    from building_creator.blender.industrial_service_runtime import safety as service_safety
    links=service_safety(scene,q['environment'],plan,planned=True)
    if links:
        link=next((v for v in links if v['yard_id']==r['yard_id']),None)
        if link:r['service_route']=link['route'];q['service_floor']=link['floor']
    native={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    def guards():
        from building_creator.blender.adapters.restoration import value
        return {o.as_pointer():(value(dict(o.items())),tuple(map(tuple,o.matrix_world))) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    initial=guards()
    def validate():
        if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('마당 미리보기 이후 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
        observed(scene,env,city,check,changed|removed|protected)
        if guards()!=initial or native!={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}:raise ValueError('마당 미리보기 이후 실제 변환·사용자 속성·부착물이 달라졌습니다.')
        contacts(scene,q['environment'],plan);service_contacts(scene,q['environment']);service_safety(scene,q['environment'],plan,planned=True)
    def after_apply(adapter):
        from array import array
        from mathutils import Matrix,Euler,Vector
        if raw(scene)!=signature:raise ValueError('마당 적용 중 문서가 변경됐습니다.')
        accepted={}
        pending_ptrs={o.as_pointer() for o in adapter.pending_delete}
        by_cid={}
        for o in adapter.objects(env.building_id):
            if o.as_pointer() not in pending_ptrs:
                by_cid.setdefault(o.get('bc_environment_component'),[]).append(o)
        for e in adapter.ground_plan.components:
            raw_payload=e.canonical_payload
            if ('"kind":"ENV_GROUND_LINK"' in raw_payload or '"kind":"ENV_EXTERNAL"' in raw_payload) and e.geometry_value('kind') in ('ENV_GROUND_LINK','ENV_EXTERNAL'):continue
            matches=by_cid.get(e.component_id,())
            if len(matches)!=1:raise ValueError('마당 적용 결과가 누락·중복됐습니다: '+e.component_id)
            obj=matches[0]
            if e.component_id not in changed:
                if facts(obj)!=native.get(obj.as_pointer()):raise ValueError('유지할 기존 환경이 변경됐습니다: '+e.component_id)
                continue
            g=e.payload['geometry']
            coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords)
            f=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(f['origin']))@Euler((0,0,f['yaw']),'XYZ').to_matrix().to_4x4()
            if coords.tobytes()!=array('f',[v for row in g['vertices'] for v in row]).tobytes() or [list(v.vertices) for v in obj.data.polygons]!=g['faces'] or [v.material_index for v in obj.data.polygons]!=g['face_materials'] or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)) or obj.get('bc_environment_plan_hash')!=e.hash:raise ValueError('실제 마당 면·재질 인덱스·변환이 계획과 다릅니다: '+e.component_id)
            from building_creator.core.values import digest
            accepted[e.component_id]=digest(facts(obj))
        contacts(scene,q['environment'],adapter.ground_plan,accepted=accepted);service_contacts(scene,q['environment']);service_safety(scene,q['environment'],adapter.ground_plan,accepted=accepted)
    validate.after_apply=after_apply;q.update(validate=validate,plan=plan,before=signature);r.update(changed_components=sorted(changed),removed_components=sorted(removed))
    return q

def preview(scene,q):
    import bpy
    from building_creator.operators import environment
    p=q['environment'].data['parcels'][q['report']['parcel_id']];frame=q['environment'].data['frames'][p['frame_id']];lines=[]
    for yard in (q['report']['before'],q['report']['after']):
        if not yard:continue
        for a,b in zip(yard['polygon'],yard['polygon'][1:]+yard['polygon'][:1]):
            from building_creator.core.ground_surface import mesh_height
            mesh={'vertices':[v for t in yard['surface'] for v in t],'triangles':[[i,i+1,i+2] for i in range(0,len(yard['surface'])*3,3)]}
            lines.extend(point(frame,[*v,mesh_height(mesh,*v)+.08]) for v in (a,b))
        from building_creator.core.industrial_clearance import KEY,zones
        if KEY in yard.get('extensions',{}):
            import math
            shape=zones(yard['extensions'][KEY]);center=shape['turn_center'];radius=shape['outer_radius'];ring=[[center[0]+radius*math.cos(i*math.tau/128),center[1]+radius*math.sin(i*math.tau/128)] for i in range(128)]
            for polygon in (ring,shape['loading_polygon']):
                for a,b in zip(polygon,polygon[1:]+polygon[:1]):lines.extend(point(frame,[*v,mesh_height(mesh,*v)+.09]) for v in (a,b))
    value={'owner':'YARD','document':q['environment'],'blockout_plan':q['plan']}
    route=q['report'].get('service_route');floor=q.get('service_floor')
    if route and floor:
        from building_creator.core.industrial_service import pose
        from building_creator.core.ground_surface import mesh_height
        soil_mesh={'vertices':[p for triangle in route['surface'] for p in triangle],'triangles':[[i,i+1,i+2] for i in range(0,len(route['surface'])*3,3)]}
        def display_height(v):
            try:return floor(*v)
            except ValueError:return mesh_height(soil_mesh,*v)+.025
        for segment in route['segments']:
            polygon=segment['paving_polygon']
            for a,b in zip(polygon,polygon[1:]+polygon[:1]):
                # Display-only ideal boundary can lie micrometres outside its
                # float32 top. Draw both endpoints from the captured soil if
                # needed; never drop one endpoint or relax physical coverage.
                lines.extend(point(frame,[*v,display_height(v)+.1]) for v in (a,b))
            count=max(1,__import__('math').ceil(segment['length']/.5))
            for i in range(count):
                for f in (i/count,(i+1)/count):
                    at,_=pose(segment,f);lines.append(point(frame,[*at,floor(*at)+.12]))
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');value['batch']=batch_for_shader(shader,'LINES',{'pos':lines})
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
