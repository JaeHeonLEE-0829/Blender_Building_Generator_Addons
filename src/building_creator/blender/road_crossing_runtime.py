"""Observed junction support and atomic pedestrian-connection proposals."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import raw,observed
from building_creator.core.frames import point
from building_creator.core.road_crossings import known,layout

FIELDS=('crossing_action','crossing_junction_id','crossing_selection_id','crossing_road_id','crossing_leg','crossing_offset','crossing_band','crossing_ramp','crossing_rule')
def inputs(scene):return tuple(getattr(scene.bc_environment,k) for k in FIELDS)

def verified_mesh(scene,document,entry,accepted=None,*,subject='교차로·횡단보도'):
    from array import array
    from mathutils import Matrix,Euler,Vector
    from building_creator.core.values import digest
    g=entry.payload['geometry'];label=entry.component['semantic']
    matches=[o for o in scene.objects if o.get('bc_environment_id')==document.building_id and o.get('bc_environment_component')==entry.component_id]
    if len(matches)!=1 or matches[0].type!='MESH':raise ValueError('실제 '+subject+'가 누락·중복됐습니다: '+label)
    obj=matches[0];actual=digest(facts(obj))
    if obj.get('bc_environment_plan_hash')!=entry.hash or (actual!=obj.get('bc_environment_realized') and actual!=(accepted or {}).get(entry.component_id)):raise ValueError('실제 '+subject+'의 직접 편집을 먼저 보존하세요: '+label)
    frame=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
    if tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)):raise ValueError(subject+'의 실제 사용자 변환을 먼저 보존하세요: '+label)
    coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords)
    if coords.tobytes()!=array('f',[v for p in g['vertices'] for v in p]).tobytes() or [list(p.vertices) for p in obj.data.polygons]!=g['faces'] or [p.material_index for p in obj.data.polygons]!=g['face_materials']:raise ValueError('실제 '+subject+'의 면·좌표·재질 참조가 다릅니다: '+label)
    return obj

def surface(scene,document,plan,jid,*,planned=False,accepted=None,frame_local=False):
    from building_creator.blender.ground_sources import value_surface
    entries=[e for e in plan.components if e.component['semantic']=='junction:'+jid]
    if len(entries)!=1:raise ValueError('명시한 교차로 상면 계획이 누락·중복됐습니다: '+jid)
    e=entries[0];g=e.payload['geometry'];roles=g['materials'];indices=g['face_materials']
    if planned:
        vertices=g['vertices'] if frame_local else [point(g.get('frame',{'origin':[0,0,0],'yaw':0}),p) for p in g['vertices']];faces=g['faces']
    else:
        obj=verified_mesh(scene,document,e,accepted)
        vertices=[list(v.co) if frame_local else list(obj.matrix_world@v.co) for v in obj.data.vertices];faces=[list(p.vertices) for p in obj.data.polygons]
    triangles=[]
    for f,index in zip(faces,indices):
        if roles[index] not in ('asphalt','sidewalk'):continue
        for k in range(1,len(f)-1):
            tri=[f[0],f[k],f[k+1]];a,b,c=[vertices[i] for i in tri]
            if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-10:triangles.append(tri)
    if not triangles:raise ValueError('교차로의 실제 보행 상면이 없습니다: '+jid)
    return value_surface(vertices,triangles)

def contacts(scene,document,plan,*,planned=False,accepted=None):
    from building_creator.core.road_junctions import basis,position,coordinates
    from building_creator.core.environment import polygon_distance
    from building_creator.core.vegetation import plant_radius
    from building_creator.core.regions import overlap
    from building_creator.blender.facility_runtime import user_obstacles
    obstacles=None
    for jid,j in document.data.get('road_junctions',{}).items():
        children=[v for v in j.get('crossings',{}).values() if known(v)]
        if not children:continue
        # Query the actual rigid frame's local triangles. World-space float32
        # translation followed by a double inverse can move a side-wall point
        # several micrometres into the ramp. The exact native matrix and mesh
        # are independently verified; coverage, subdivisions and 1mm height
        # checks remain unchanged in this equivalent rigid coordinate chart.
        sampler=surface(scene,document,plan,jid,planned=planned,accepted=accepted,frame_local=True);frame=document.data['frames'][j['frame_id']];u,v=basis(document.data,j)
        design_surface=sampler if planned else surface(scene,document,plan,jid,planned=True,frame_local=True)
        if obstacles is None:obstacles=user_obstacles(scene)
        for child in children:
            from array import array
            item=layout(document.data,j,child);cid=child['crossing_id'];polygon=item['frame_polygon']
            world=[point(frame,p) for p in polygon]
            design_surface.covered(polygon)
            # Blender uploads mesh coordinates as float32. Verify the same
            # footprint in each representation without changing the area limit.
            physical=polygon if planned else [list(array('f',p)) for p in polygon]
            if not planned:
                sampler.covered(physical)
                entries=[e for e in plan.components if e.component['semantic']=='crossing:'+jid+':'+cid]
                if len(entries)!=1:raise ValueError('횡단보도 도색 계획이 누락·중복됐습니다: '+jid+' / '+cid)
                verified_mesh(scene,document,entries[0],accepted)
            # Compare every actual support subdivision inside the route. The
            # shared side edge belongs to both the ramp and its retaining wall;
            # its two heights are intentional, so sample the route interior.
            samples=list(sampler.contact_points(physical))
            for along in (0,-item['band']/2+1e-4,item['band']/2-1e-4):
                for across in (-item['span'],-item['half']-item['ramp']/2,-item['half'],0,item['half'],item['half']+item['ramp']/2,item['span']):
                    local=position(*[item['center'][k]+along*item['axis'][k]+across*item['normal'][k] for k in (0,1)],j['center'][2],j['center'],u,v)
                    samples.append(local[:2] if planned else list(array('f',local[:2])))
            for x,y in samples:
                # The retaining wall shares the two side edges. Their native
                # endpoints can round inward relative to the authored band.
                if not planned:
                    from building_creator.core.environment import segment_distance
                    if any(segment_distance(x,y,a,b)[0]<=1e-10 for a,b in ((physical[0],physical[3]),(physical[1],physical[2]))):
                        continue
                q=coordinates([x,y,0],j['center'],u,v);delta=[q[k]-item['center'][k] for k in (0,1)];along=sum(delta[k]*item['axis'][k] for k in (0,1));across=abs(sum(delta[k]*item['normal'][k] for k in (0,1)))
                if abs(along)>=item['band']/2-1e-6:continue
                expected=j['center'][2]+.15*max(0,min(1,(across-item['half'])/item['ramp']))
                if abs(sampler(x,y)-expected)>.001:raise ValueError('횡단보도·접근 경사의 실제 접합 높이가 다릅니다: '+jid+' / '+cid)
            level=j['center'][2]+frame['origin'][2]
            from building_creator.blender.adapters.city import roots
            from building_creator.blender.adapters.execution import load_plan
            from building_creator.core.parcel_layout import envelope
            from mathutils import Vector
            for obj in roots(scene):
                body=envelope(load_plan(obj['bc_city_design_id']));poly=[list(obj.matrix_world@Vector([p[0],p[1],0]))[:2] for p in body]
                if overlap(world,poly)>1e-7:raise ValueError('횡단보도 통과 공간이 실제 건물 형상과 충돌합니다: '+cid+' / '+obj['bc_city_placement_id'])
            for entry in plan.components:
                if entry.geometry_value('kind')!='ENV_SCATTER':continue
                g=entry.payload['geometry'];other=g.get('frame',{'origin':[0,0,0],'yaw':0})
                for kind,rows in g['groups'].items():
                    for row in rows:
                        center=point(other,row[:3]);radius=plant_radius(kind,row[3])
                        if center[2]>level+2.35 or center[2]+max(radius*2,.2)<level:continue
                        if polygon_distance(*center[:2],world)<radius-1e-6:raise ValueError('횡단보도 통과 공간이 실제 식생과 충돌합니다. 자동 제거하지 않습니다: '+cid+' / '+str(row[6] if len(row)>6 else row[:3]))
            for label,poly,lo,hi in obstacles:
                if hi<level or lo>level+2.35:continue
                if overlap(world,poly)>1e-7:raise ValueError('횡단보도 통과 공간이 실제 건물·사용자 자원과 겹칩니다: '+cid+' / '+label)

def proposal(scene):
    from building_creator.application.commands.road_crossings import propose
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.blender.adapters.restoration import value
    env,city=load_environment(scene),load_city(scene);s=scene.bc_environment
    if env is None or city is None:raise ValueError('기존 환경·도시 문서가 필요합니다.')
    signature=raw(scene);settings=inputs(scene);old=load_environment_plan(scene)
    q=propose(env,city,s.crossing_junction_id,s.crossing_action,crossing_id=s.crossing_selection_id,road_id=s.crossing_road_id,leg=int(s.crossing_leg),offset=s.crossing_offset,band_width=s.crossing_band,ramp_length=s.crossing_ramp,infrastructure_rule=s.crossing_rule)
    r=q['report'];j=env.data['road_junctions'][r['junction_id']];check={**r,'road_id':'','after':j}
    q.update(plan=old,before=signature);r.update(changed_components=[],removed_components=[])
    try:
        observed(scene,env,city,check)
        if q['blocked']:return q
        surface(scene,env,old,r['junction_id'],frame_local=True)
        plan,_=prepare_environment(q['environment'],env,old)
        changed={e.component_id for e in plan.components if e.component_id not in old.by_id or e.hash!=old.by_id[e.component_id].hash};removed=set(old.by_id)-set(plan.by_id)
        allowed={'junction:'+r['junction_id'],'crossing:'+r['junction_id']+':'+r['crossing_id']}
        for cid in changed|removed:
            if (plan.by_id.get(cid) or old.by_id[cid]).component['semantic'] not in allowed:raise ValueError('선택한 교차로·횡단보도 밖의 형상이 달라집니다: '+cid)
        protected={e.component_id for e in old.components if e.component['semantic'] in allowed};observed(scene,env,city,check,changed|removed|protected)
        managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
        for obj in EnvironmentAdapter(scene).objects(env.building_id):
            if obj.get('bc_environment_component') in removed and set(obj.keys())-managed:raise ValueError('삭제할 횡단보도의 실제 사용자 속성·부착물을 먼저 보존하세요: '+r['crossing_id'])
        from building_creator.blender.facility_runtime import contacts as facility_contacts
        from building_creator.blender.yard_runtime import contacts as yard_contacts
        contacts(scene,q['environment'],plan,planned=True);facility_contacts(scene,q['environment'],plan,planned=True);yard_contacts(scene,q['environment'],plan,planned=True)
    except ValueError as exc:
        q['blocked']=True;q['environment']=env;r['reasons'].append(str(exc));return q
    native={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    def guards():return {o.as_pointer():(value(dict(o.items())),tuple(map(tuple,o.matrix_world))) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    initial=guards()
    def validate():
        if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('횡단보도 미리보기 이후 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
        observed(scene,env,city,check,changed|removed|protected)
        if guards()!=initial or native!={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}:raise ValueError('횡단보도 미리보기 이후 실제 환경·사용자 속성이 달라졌습니다.')
        contacts(scene,q['environment'],plan,planned=True);facility_contacts(scene,q['environment'],plan,planned=True);yard_contacts(scene,q['environment'],plan,planned=True)
    def after_apply(adapter):
        from array import array
        from mathutils import Matrix,Euler,Vector
        from building_creator.core.values import digest
        if raw(scene)!=signature:raise ValueError('횡단보도 적용 중 문서가 변경됐습니다.')
        for e in plan.components:
            if e.geometry_value('kind') in ('ENV_EXTERNAL','ENV_GROUND_LINK'):continue
            matches=[o for o in adapter.objects(env.building_id) if o.get('bc_environment_component')==e.component_id and o not in adapter.pending_delete]
            if len(matches)!=1:raise ValueError('횡단보도 적용 결과가 누락·중복됐습니다: '+e.component_id)
            obj=matches[0]
            if e.component_id not in changed:
                if facts(obj)!=native.get(obj.as_pointer()):raise ValueError('유지할 기존 환경이 달라졌습니다: '+e.component_id)
                continue
            g=e.payload['geometry'];coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords);f=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(f['origin']))@Euler((0,0,f['yaw']),'XYZ').to_matrix().to_4x4()
            if coords.tobytes()!=array('f',[v for p in g['vertices'] for v in p]).tobytes() or [list(p.vertices) for p in obj.data.polygons]!=g['faces'] or [p.material_index for p in obj.data.polygons]!=g['face_materials'] or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)) or obj.get('bc_environment_plan_hash')!=e.hash:raise ValueError('실제 횡단보도·접근 경사가 계획과 다릅니다: '+e.component_id)
        for obj in adapter.objects(env.building_id):
            if obj in adapter.pending_delete or obj.as_pointer() not in initial:continue
            previous=initial[obj.as_pointer()][0];now=value(dict(obj.items()))
            if {k:v for k,v in previous.items() if k not in managed}!={k:v for k,v in now.items() if k not in managed}:raise ValueError('횡단보도 적용 중 기존 사용자 속성·부착물이 달라졌습니다.')
        accepted={o['bc_environment_component']:digest(facts(o)) for o in adapter.touched if o.get('bc_environment_component') in changed}
        contacts(scene,q['environment'],plan,accepted=accepted)
    validate.after_apply=after_apply;q.update(validate=validate,plan=plan);r.update(changed_components=sorted(changed),removed_components=sorted(removed));return q

def preview(scene,q):
    import bpy
    from building_creator.operators import environment
    from building_creator.core.road_junctions import basis,position
    r=q['report'];j=q['environment'].data['road_junctions'][r['junction_id']];frame=q['environment'].data['frames'][j['frame_id']];u,v=basis(q['environment'].data,j)
    value={'owner':'CROSSING','document':q['environment'],'blockout_plan':q['plan']}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        lines=[]
        for child in (r['before'],r['after']):
            if not child:continue
            try:poly=layout(q['environment'].data,j,child)['polygon']
            except ValueError:continue
            for a,b in zip(poly,poly[1:]+poly[:1]):lines.extend(point(frame,position(*p,j['center'][2]+.24,j['center'],u,v)) for p in (a,b))
        value['batch']=batch_for_shader(gpu.shader.from_builtin('UNIFORM_COLOR'),'LINES',{'pos':lines})
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:area.tag_redraw()
