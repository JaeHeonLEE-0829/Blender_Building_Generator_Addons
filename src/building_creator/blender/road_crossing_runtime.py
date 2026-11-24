"""Observed junction support and atomic pedestrian-connection proposals."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.road_runtime import raw,observed
from building_creator.core.frames import point
from building_creator.core.road_crossings import known,layout

FIELDS=('crossing_action','crossing_junction_id','crossing_selection_id','crossing_road_id','crossing_leg','crossing_offset','crossing_band','crossing_ramp','crossing_rule')
def inputs(scene):return tuple(getattr(scene.bc_environment,k) for k in FIELDS)

def verified_mesh(scene,document,entry,accepted=None,*,subject='교차로·횡단보도',objects_by_cid=None,verified_cids=None):
    from array import array
    from mathutils import Matrix,Euler,Vector
    from building_creator.core.values import digest
    label=entry.component['semantic']
    if objects_by_cid is not None:
        matches=objects_by_cid.get(entry.component_id,())
    else:
        matches=[o for o in scene.objects if o.get('bc_environment_id')==document.building_id and o.get('bc_environment_component')==entry.component_id]
    if len(matches)!=1 or matches[0].type!='MESH':raise ValueError('실제 '+subject+'가 누락·중복됐습니다: '+label)
    obj=matches[0]
    vkey=(entry.component_id,entry.hash)
    if verified_cids is not None and vkey in verified_cids:
        return obj
    g=entry.payload['geometry']
    actual=digest(facts(obj))
    if obj.get('bc_environment_plan_hash')!=entry.hash or (actual!=obj.get('bc_environment_realized') and actual!=(accepted or {}).get(entry.component_id)):raise ValueError('실제 '+subject+'의 직접 편집을 먼저 보존하세요: '+label)
    frame=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
    if tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)):raise ValueError(subject+'의 실제 사용자 변환을 먼저 보존하세요: '+label)
    coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords)
    if coords.tobytes()!=array('f',[v for p in g['vertices'] for v in p]).tobytes() or [list(p.vertices) for p in obj.data.polygons]!=g['faces'] or [p.material_index for p in obj.data.polygons]!=g['face_materials']:raise ValueError('실제 '+subject+'의 면·좌표·재질 참조가 다릅니다: '+label)
    if verified_cids is not None:verified_cids.add(vkey)
    return obj

def surface(scene,document,plan,jid,*,planned=False,accepted=None,frame_local=False,ctx=None):
    from building_creator.blender.ground_sources import value_surface
    entries=ctx.plan_by_semantic.get('junction:'+jid,()) if ctx is not None else [e for e in plan.components if e.component['semantic']=='junction:'+jid]
    if len(entries)!=1:raise ValueError('명시한 교차로 상면 계획이 누락·중복됐습니다: '+jid)
    e=entries[0];g=e.payload['geometry'];roles=g['materials'];indices=g['face_materials']
    if planned:
        vertices=g['vertices'] if frame_local else [point(g.get('frame',{'origin':[0,0,0],'yaw':0}),p) for p in g['vertices']];faces=g['faces']
    else:
        obj=verified_mesh(scene,document,e,accepted,objects_by_cid=ctx.objects_by_cid if ctx else None,verified_cids=ctx.verified_cids if ctx else None)
        vertices=[list(v.co) if frame_local else list(obj.matrix_world@v.co) for v in obj.data.vertices];faces=[list(p.vertices) for p in obj.data.polygons]
    triangles=[]
    for f,index in zip(faces,indices):
        if roles[index] not in ('asphalt','sidewalk'):continue
        for k in range(1,len(f)-1):
            tri=[f[0],f[k],f[k+1]];a,b,c=[vertices[i] for i in tri]
            if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-10:triangles.append(tri)
    if not triangles:raise ValueError('교차로의 실제 보행 상면이 없습니다: '+jid)
    return value_surface(vertices,triangles)

def contacts(scene,document,plan,*,planned=False,accepted=None,ctx=None):
    from array import array
    from building_creator.core.road_junctions import basis,position,coordinates
    from building_creator.core.environment import polygon_distance,bounds_of,intersects,SpatialIndex,segment_distance
    from building_creator.core.vegetation import plant_radius
    from building_creator.core.regions import overlap
    from building_creator.core.frames import forward_projection
    from building_creator.blender.facility_runtime import user_obstacles
    from building_creator.blender.adapters.city import roots
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import envelope
    from mathutils import Vector
    obstacles=None;b_items=None;b_index=None;scatter_groups=None;by_semantic=None
    objects_by_cid=ctx.objects_by_cid if ctx is not None else None
    verified_cids=ctx.verified_cids if ctx is not None else set()
    for jid,j in document.data.get('road_junctions',{}).items():
        children=[v for v in j.get('crossings',{}).values() if known(v)]
        if not children:continue
        if obstacles is None:
            if ctx is not None:
                obstacles=ctx.user_obstacles_with_bounds
                b_items,b_index=ctx.building_envelopes
                scatter_groups=ctx.scatter_by_ground
                by_semantic=ctx.plan_by_semantic
            else:
                obstacles=[(label,poly,lo,hi,bounds_of(poly)) for label,poly,lo,hi in user_obstacles(scene)]
                bodies={};b_items=[];b_index=SpatialIndex(cell=16.)
                for obj in roots(scene):
                    bid=obj['bc_city_design_id']
                    if bid not in bodies:bodies[bid]=envelope(load_plan(bid))
                    poly=[list(obj.matrix_world@Vector([p[0],p[1],0]))[:2] for p in bodies[bid]]
                    box=bounds_of(poly);bi=len(b_items)
                    b_items.append((obj['bc_city_placement_id'],poly,box));b_index.insert(bi,box)
                plants=[];s_index=SpatialIndex(cell=8.);max_r=0.0
                for entry in (plan.components if plan is not None else ()):
                    if '"kind":"ENV_SCATTER"' not in entry.canonical_payload:continue
                    if entry.geometry_value('kind')!='ENV_SCATTER':continue
                    g=entry.payload['geometry'];other=g.get('frame',{'origin':[0,0,0],'yaw':0});proj=forward_projection(other)
                    for kind,rows in g['groups'].items():
                        for row in rows:
                            center=proj(row[:3]);radius=plant_radius(kind,row[3]);label=str(row[6] if len(row)>6 else row[:3])
                            pi=len(plants);cx,cy=center[0],center[1]
                            plants.append((cx,cy,center[2],radius,label));s_index.insert(pi,(cx,cy,cx,cy))
                            if radius>max_r:max_r=radius
                scatter_groups={'*':(plants,s_index,max_r)} if plants else {}
                by_semantic={}
                for e in (plan.components if plan is not None else ()):by_semantic.setdefault(e.component['semantic'],[]).append(e)
        # Query the actual rigid frame's local triangles. World-space float32
        # translation followed by a double inverse can move a side-wall point
        # several micrometres into the ramp. The exact native matrix and mesh
        # are independently verified; coverage, subdivisions and 1mm height
        # checks remain unchanged in this equivalent rigid coordinate chart.
        sampler=surface(scene,document,plan,jid,planned=planned,accepted=accepted,frame_local=True,ctx=ctx);frame=document.data['frames'][j['frame_id']];u,v=basis(document.data,j);proj=forward_projection(frame)
        design_surface=sampler if planned else surface(scene,document,plan,jid,planned=True,frame_local=True,ctx=ctx)
        for child in children:
            item=layout(document.data,j,child);cid=child['crossing_id'];polygon=item['frame_polygon']
            world=[proj(p) for p in polygon];wbox=bounds_of(world)
            design_surface.covered(polygon)
            # Blender uploads mesh coordinates as float32. Verify the same
            # footprint in each representation without changing the area limit.
            physical=polygon if planned else [list(array('f',p)) for p in polygon]
            if not planned:
                sampler.covered(physical)
                entries=by_semantic.get('crossing:'+jid+':'+cid,())
                if len(entries)!=1:raise ValueError('횡단보도 도색 계획이 누락·중복됐습니다: '+jid+' / '+cid)
                verified_mesh(scene,document,entries[0],accepted,objects_by_cid=objects_by_cid,verified_cids=verified_cids)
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
                    if any(segment_distance(x,y,a,b)[0]<=1e-10 for a,b in ((physical[0],physical[3]),(physical[1],physical[2]))):
                        continue
                q=coordinates([x,y,0],j['center'],u,v);delta=[q[k]-item['center'][k] for k in (0,1)];along=sum(delta[k]*item['axis'][k] for k in (0,1));across=abs(sum(delta[k]*item['normal'][k] for k in (0,1)))
                if abs(along)>=item['band']/2-1e-6:continue
                expected=j['center'][2]+.15*max(0,min(1,(across-item['half'])/item['ramp']))
                if abs(sampler(x,y)-expected)>.001:raise ValueError('횡단보도·접근 경사의 실제 접합 높이가 다릅니다: '+jid+' / '+cid)
            level=j['center'][2]+frame['origin'][2]
            for bi in b_index.query(wbox):
                pid,poly,bbox=b_items[bi]
                if intersects(wbox,bbox) and overlap(world,poly)>1e-7:raise ValueError('횡단보도 통과 공간이 실제 건물 형상과 충돌합니다: '+cid+' / '+pid)
            for plants,s_index,max_r in scatter_groups.values():
                for pi in s_index.query((wbox[0]-max_r,wbox[1]-max_r,wbox[2]+max_r,wbox[3]+max_r)):
                    px,py,pz,radius,label=plants[pi]
                    if pz>level+2.35 or pz+max(radius*2,.2)<level:continue
                    if px+radius>=wbox[0] and px-radius<=wbox[2] and py+radius>=wbox[1] and py-radius<=wbox[3]:
                        if polygon_distance(px,py,world)<radius-1e-6:raise ValueError('횡단보도 통과 공간이 실제 식생과 충돌합니다. 자동 제거하지 않습니다: '+cid+' / '+label)
            for label,poly,lo,hi,obox in obstacles:
                if hi<level or lo>level+2.35:continue
                if intersects(wbox,obox) and overlap(world,poly)>1e-7:raise ValueError('횡단보도 통과 공간이 실제 건물·사용자 자원과 겹칩니다: '+cid+' / '+label)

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
        changed={e.component_id for e in plan.components if e.component_id not in old.component_index or e.hash!=old.component_index[e.component_id].hash};removed=set(old.component_index)-set(plan.component_index)
        allowed={'junction:'+r['junction_id'],'crossing:'+r['junction_id']+':'+r['crossing_id']}
        for cid in changed|removed:
            if (plan.component_index.get(cid) or old.component_index[cid]).component['semantic'] not in allowed:raise ValueError('선택한 교차로·횡단보도 밖의 형상이 달라집니다: '+cid)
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
        pending_ptrs={o.as_pointer() for o in adapter.pending_delete}
        env_objs=adapter.objects(env.building_id)
        by_cid={}
        for o in env_objs:
            if o.as_pointer() not in pending_ptrs:
                by_cid.setdefault(o.get('bc_environment_component'),[]).append(o)
        for e in plan.components:
            raw_payload=e.canonical_payload
            if ('"kind":"ENV_EXTERNAL"' in raw_payload or '"kind":"ENV_GROUND_LINK"' in raw_payload) and e.geometry_value('kind') in ('ENV_EXTERNAL','ENV_GROUND_LINK'):continue
            matches=by_cid.get(e.component_id,())
            if len(matches)!=1:raise ValueError('횡단보도 적용 결과가 누락·중복됐습니다: '+e.component_id)
            obj=matches[0]
            if e.component_id not in changed:
                if facts(obj)!=native.get(obj.as_pointer()):raise ValueError('유지할 기존 환경이 달라졌습니다: '+e.component_id)
                continue
            g=e.payload['geometry'];coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords);f=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(f['origin']))@Euler((0,0,f['yaw']),'XYZ').to_matrix().to_4x4()
            if coords.tobytes()!=array('f',[v for p in g['vertices'] for v in p]).tobytes() or [list(p.vertices) for p in obj.data.polygons]!=g['faces'] or [p.material_index for p in obj.data.polygons]!=g['face_materials'] or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)) or obj.get('bc_environment_plan_hash')!=e.hash:raise ValueError('실제 횡단보도·접근 경사가 계획과 다릅니다: '+e.component_id)
        for obj in env_objs:
            if obj.as_pointer() in pending_ptrs or obj.as_pointer() not in initial:continue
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
