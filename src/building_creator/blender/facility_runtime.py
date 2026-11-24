"""Observed living-prop support and collision checks at the Blender boundary."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,roots
from building_creator.blender.road_runtime import raw,observed,planned_surface
from building_creator.core.facilities import known,areas,world_areas
from building_creator.core.frames import point
from building_creator.core.parcels import root

FIELDS=('facility_action','facility_selection_id','facility_retired_id','facility_asset_source','facility_history_id','facility_archive_path','facility_archive_id','facility_archive_other','facility_region_id','facility_kind','facility_position','facility_yaw','facility_light_enabled','facility_light_energy','facility_light_color','facility_mount_mode','facility_road_id','facility_segment_id','facility_surface_side','facility_surface_station','facility_surface_inset','facility_surface_facing','facility_sign_rule','facility_sign_travel','facility_sign_speed','facility_sign_arrow','facility_sign_junction_id','facility_sign_crossing_id','facility_sign_exit_road_id','facility_upgrade_asset')

def inspect_archive(scene):
    import bpy,hashlib,json
    from pathlib import Path
    from building_creator.application.commands.facility_asset_export import candidates
    env=load_environment(scene);s=scene.bc_environment
    if env is None or not s.facility_archive_path:raise ValueError('기존 환경과 보관 파일을 명시적으로 선택하세요.')
    path=Path(bpy.path.abspath(s.facility_archive_path)).resolve(strict=True)
    if not path.is_file() or path.stat().st_size>512*1024**2:raise ValueError('시설 보관 파일 크기 또는 형식이 잘못됐습니다.')
    data=path.read_bytes();bundle=json.loads(data.decode('utf8'));records=candidates(env,s.facility_selection_id,bundle,allow_other=s.facility_archive_other)
    source=bundle['payload'];target=env.data['facilities'][s.facility_selection_id]
    refs=('facility_id','owner_id','frame_id','ground_id','region_id')
    return {'facility_id':s.facility_selection_id,'path':str(path),'sha256':hashlib.sha256(data).hexdigest(),'document':scene.get('bc_environment_document'),'records':records,
            'source':{'environment_id':source['environment_id'],**{k:source[k] for k in refs}},
            'target':{'environment_id':env.building_id,**{k:target[k] for k in refs}}}

def inspect_asset_candidate(scene):
    """Inspect an explicitly selected registry input without modifying scene data."""
    from building_creator.blender.adapters.assets import registry,source_snapshots
    from building_creator.assets import AssetRegistry
    from building_creator.application.commands.village_assets import record
    from building_creator.application.commands.facility_asset_candidates import candidate
    env=load_environment(scene)
    if env is None:raise ValueError('기존 환경을 먼저 선택하세요.')
    fid=scene.bc_environment.facility_selection_id
    facility=env.data.get('facilities',{}).get(fid)
    if not known(facility):raise ValueError('검사할 기존 생활시설을 명시적으로 선택하세요: '+fid)
    choice=scene.bc_settings.asset_choice
    if not isinstance(choice,str) or '@' not in choice:raise ValueError('등록된 사용자 에셋을 명시적으로 선택하세요.')
    aid,version=choice.rsplit('@',1);source=registry().get(aid,version);document=source.to_dict()
    geometry=document.get('extensions',{}).get('org.buildingcreator.geometry')
    if geometry is None:
        selected=AssetRegistry();selected.register(source,owner='explicit-facility-inspection')
        geometry=source_snapshots(selected).get((aid,version))
    if not isinstance(geometry,dict) or 'error' in geometry:raise ValueError('선택한 에셋의 실제 원본을 읽을 수 없습니다: '+choice)
    result=candidate(record(source,geometry),facility['asset_kind'])
    return {'facility_id':fid,'choice':choice,'document':scene.get('bc_environment_document'),
            'result':result}

def inputs(scene):
    s=scene.bc_environment
    return tuple(tuple(v) if hasattr(v,'to_list') else v for v in (getattr(s,k) for k in FIELDS))+(scene.bc_settings.asset_choice,)

def user_obstacles(scene):
    """Conservative evaluated bounds, including unmanaged collection instances.

    Names below are display labels only; no identity is assigned by observation.
    Declared ground and managed City/Environment instances have their own exact
    authority checks and are excluded from this unrelated-resource query.
    """
    from mathutils import Vector
    from building_creator.core.parcel_layout import hull
    ground={o.as_pointer() for o in scene.get('bc_external_grounds',{}).values() if o}
    result=[]
    # A previous transaction may have removed a managed object after its last
    # evaluation. Refresh before reading evaluated instances: stale native
    # instance pointers can otherwise outlive the removed Blender ID.
    layer=scene.view_layers[0];layer.update()
    for instance in layer.depsgraph.object_instances:
        obj=instance.object.original;parent=instance.parent.original if instance.parent else None
        if obj.type not in ('MESH','CURVE','SURFACE','FONT'):continue
        if obj.as_pointer() in ground or obj.get('bc_environment_id') or (parent and (parent.get('bc_environment_id') or parent.get('bc_city_placement_id'))):continue
        corners=[list(instance.matrix_world@Vector(v)) for v in instance.object.bound_box]
        if not corners:continue
        poly=hull(corners)
        if len(poly)>2:result.append((obj.name,poly,min(p[2] for p in corners),max(p[2] for p in corners)))
    return result

def contacts(scene,document,plan,*,planned=False,accepted=None,ctx=None):
    from building_creator.blender.ground_sources import surface
    from building_creator.core.ground_surface import barycentric
    from building_creator.core.environment import polygon_distance,bounds_of,intersects,SpatialIndex
    from building_creator.core.vegetation import plant_radius
    from building_creator.core.regions import overlap
    from building_creator.core.parcel_layout import envelope
    from building_creator.core.frames import forward_projection
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.assets.living import PROFILES
    from mathutils import Vector
    facilities=[v for v in document.data.get('facilities',{}).values() if known(v)]
    if not facilities:return
    cache={};frame_projs={}
    city=load_city(scene)
    if ctx is not None:
        obstacles=ctx.user_obstacles_with_bounds
        b_items,b_index=ctx.building_envelopes if city else ((),None)
        scatter_by_ground=ctx.scatter_by_ground
    else:
        obstacles=[(label,poly,lo,hi,bounds_of(poly)) for label,poly,lo,hi in user_obstacles(scene)]
        if city:
            bodies={};b_items=[];b_index=SpatialIndex(cell=16.)
            for obj in roots(scene):
                bid=obj['bc_city_design_id']
                if bid not in bodies:bodies[bid]=envelope(load_plan(bid))
                world=[list(obj.matrix_world@Vector([p[0],p[1],0]))[:2] for p in bodies[bid]]
                box=bounds_of(world);bi=len(b_items)
                b_items.append((obj['bc_city_placement_id'],world,box));b_index.insert(bi,box)
        else:b_items,b_index=(),None
        grouped={}
        for e in (plan.components if plan is not None else ()):
            if '"kind":"ENV_SCATTER"' not in e.canonical_payload:continue
            if e.geometry_value('kind')!='ENV_SCATTER':continue
            sem=e.component['semantic'];scatter_gid=sem.split(':',2)[1];rgid=root(document.data,scatter_gid)
            bucket=grouped.get(rgid)
            if bucket is None:bucket=[[],SpatialIndex(cell=8.),0.0];grouped[rgid]=bucket
            plants,s_index,max_r=bucket
            g=e.payload['geometry'];other=g.get('frame',{'origin':[0,0,0],'yaw':0});proj=forward_projection(other)
            for kind,rows in g['groups'].items():
                for row in rows:
                    center=proj(row[:3]);radius=plant_radius(kind,row[3]);label=str(row[6] if len(row)>6 else row[:3])
                    pi=len(plants);cx,cy=center[0],center[1]
                    plants.append((cx,cy,center[2],radius,label));s_index.insert(pi,(cx,cy,cx,cy))
                    if radius>max_r:max_r=radius
            bucket[2]=max_r
        scatter_by_ground={rgid:(b[0],b[1],b[2]) for rgid,b in grouped.items()}
    for v in facilities:
        fid=v['facility_id'];frame_id=v['frame_id']
        proj=frame_projs.get(frame_id)
        if proj is None:
            proj=forward_projection(document.data['frames'][frame_id])
            frame_projs[frame_id]=proj
        gid=root(document.data,v['ground_id'])
        polys=[[proj(p)[:2] for p in poly] for poly in areas(v)]
        poly_boxes=[bounds_of(poly) for poly in polys]
        fbox=(min(b[0] for b in poly_boxes),min(b[1] for b in poly_boxes),max(b[2] for b in poly_boxes),max(b[3] for b in poly_boxes))
        binding=v.get('surface_binding');key=(binding['mode'],binding['road_id']) if binding else ('ground',gid)
        if key not in cache:
            if binding:
                from building_creator.blender.facility_surface import surface as sidewalk_surface
                cache[key]=sidewalk_surface(scene,document,plan,binding,planned=planned,accepted=accepted)
            else:cache[key]=planned_surface(scene,document,plan,gid) if planned else surface(scene,document,gid,plan=plan,accepted=accepted,ctx=ctx)[0]
        sample=cache[key]
        if binding:
            from building_creator.core.facility_surface import resolve as resolve_surface
            resolve_surface(document.data,binding,v)
            for poly in polys:sample.covered(poly)
        for tri in v['support']:
            world=[proj(p) for p in tri];sample.covered(world)
            for x,y in sample.contact_points(world):
                weights=barycentric(x,y,*world)
                if weights is not None and abs(sum(p[2]*w for p,w in zip(world,weights))-sample(x,y))>.001:raise ValueError('생활시설 받침의 실제 지면 높이가 달라집니다. 시설을 명시적으로 재배치하세요: '+fid)
        scatter_bucket=scatter_by_ground.get(gid)
        if scatter_bucket:
            plants,s_index,max_r=scatter_bucket
            for pi in s_index.query((fbox[0]-max_r,fbox[1]-max_r,fbox[2]+max_r,fbox[3]+max_r)):
                px,py,_pz,radius,label=plants[pi]
                for poly,(bx0,by0,bx1,by1) in zip(polys,poly_boxes):
                    if px+radius>=bx0 and px-radius<=bx1 and py+radius>=by0 and py-radius<=by1:
                        if polygon_distance(px,py,poly)<radius-1e-6:
                            raise ValueError('생활시설·사용 여유가 실제 식생과 충돌합니다. 식생을 자동 이동/제거하지 않습니다: '+fid+' / '+label)
        if city and b_index is not None:
            for bi in b_index.query(fbox):
                pid,world,bbox=b_items[bi]
                if any(intersects(pb,bbox) and overlap(poly,world)>1e-7 for poly,pb in zip(polys,poly_boxes)):
                    raise ValueError('생활시설·사용 여유가 실제 건물 형상과 충돌합니다: '+fid+' / '+pid)
        level=proj(v['position'])[2]
        if v.get('asset_copy'):
            from building_creator.application.commands.facility_asset_candidates import candidate
            height=candidate(v['asset_copy'],v['asset_kind'])['bounds'][1][2]
        else:height=PROFILES[v['asset_kind']]['dimensions'][2]
        for label,poly,lo,hi,obox in obstacles:
            if hi<level-.05 or lo>level+max(2,height):continue
            if not intersects(fbox,obox):continue
            if any(intersects(pb,obox) and overlap(p,poly)>1e-7 for p,pb in zip(polys,poly_boxes)):raise ValueError('생활시설·사용 여유가 관리 밖 사용자 자원의 평가 경계와 겹칩니다. 자동 이동/덮어쓰지 않습니다: '+fid+' / '+label)

def proposal(scene):
    from building_creator.application.commands.facilities import propose
    from building_creator.blender.ground_sources import surface
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.core.facilities import areas
    from building_creator.core.values import digest
    from building_creator.blender.adapters.restoration import value
    env,city=load_environment(scene),load_city(scene);s=scene.bc_environment
    if env is None or city is None:raise ValueError('기존 환경·도시 문서가 필요합니다.')
    region=env.data['regions'].get(s.facility_region_id)
    if region is None:raise ValueError('소속 구역을 먼저 명시적으로 선택하세요.')
    signature=raw(scene);settings=inputs(scene);old=load_environment_plan(scene);check={'road_id':'','road_ids':[],'after':{'region_id':s.facility_region_id,**region},'references':[]};observed(scene,env,city,check)
    frame=env.data['frames'][region['frame_id']]
    # Query only the selected candidate footprint, never invent a replacement floor.
    v=env.data.get('facilities',{}).get(s.facility_selection_id,{})
    if s.facility_action=='RESTORE':
        from building_creator.core.facility_archive import KEY,MAPPING_KEY,known as known_archive,mapping_known,project
        extensions=env.data.get('villages',{}).get(region['owner_id'],{}).get('extensions',{})
        archive=extensions.get(KEY)
        v=archive['facilities'].get(s.facility_retired_id,{}) if known_archive(archive) else {}
        mapping=extensions.get(MAPPING_KEY)
        if v and mapping is not None:
            if not mapping_known(mapping) or s.facility_retired_id not in mapping['facilities']:raise ValueError('보존 시설의 가져오기 참조 매핑이 없습니다: '+s.facility_retired_id)
            v=project(v,mapping['facilities'][s.facility_retired_id])
    if s.facility_action not in ('CREATE','RESTORE') and not known(v):raise ValueError('편집할 기존 생활시설을 먼저 명시적으로 선택하세요.')
    asset_record=None;asset_preview=None;archive_preview=None
    if s.facility_action=='REPLACE':
        if s.facility_asset_source=='HISTORY':
            from building_creator.application.commands.facility_asset_candidates import history_record
            asset_record=history_record(v,s.facility_history_id)
        elif s.facility_asset_source=='ARCHIVE':
            from building_creator.operators.facilities import _archive_candidates
            archive_preview=_archive_candidates.get(scene.as_pointer());fresh=inspect_archive(scene)
            if not archive_preview or fresh!=archive_preview:raise ValueError('시설 보관 파일을 다시 검사하세요.')
            matches=[record for record in fresh['records'] if record['asset']['asset_id']+'@'+record['asset']['version']==s.facility_archive_id]
            if len(matches)!=1:raise ValueError('복원할 보관 자산을 명시적으로 선택하세요.')
            asset_record=matches[0]
        else:
            from building_creator.operators.facilities import _asset_candidates
            asset_preview=_asset_candidates.get(scene.as_pointer())
            fresh=inspect_asset_candidate(scene)
            if not asset_preview or fresh!=asset_preview:raise ValueError('선택한 자산을 다시 공간 검사하세요. 미리보기 이후 원본이나 시설이 달라졌습니다.')
            asset_record=fresh['result']['record']
    binding={};binding_error='';position=list(s.facility_position);yaw=s.facility_yaw
    if v.get('surface_binding'):check['road_ids'].append(v['surface_binding']['road_id'])
    if s.facility_action not in ('REMOVE','RESTORE'):
        try:
            if s.facility_mount_mode in ('SIDEWALK','ROADSIDE'):
                from building_creator.core.facility_surface import bind,resolve as resolve_surface
                from building_creator.blender.facility_surface import surface as sidewalk_surface
                binding=bind(env.data,region,s.facility_road_id,s.facility_segment_id,side=s.facility_surface_side,station=s.facility_surface_station,inset=s.facility_surface_inset,facing=s.facility_surface_facing,previous=v.get('surface_binding') if s.facility_action!='CREATE' else None,mode=s.facility_mount_mode)
                local,yaw,_=resolve_surface(env.data,binding);position=point(frame,local)[:2];yaw+=frame['yaw'];check['road_ids'].append(binding['road_id']);sampler=sidewalk_surface(scene,env,old,binding)
            else:sampler=surface(scene,env,root(env.data,region['ground_id']),plan=old)[0]
            observed(scene,env,city,check)
            candidate={'asset_kind':s.facility_kind if s.facility_action=='CREATE' else v.get('asset_kind'),'position':point(frame,[*position,frame['origin'][2]],inverse=True),'yaw':yaw-frame['yaw']}
            if asset_record:candidate['asset_copy']=asset_record
            elif v.get('asset_copy'):candidate['asset_copy']=v['asset_copy']
            footprint=areas(candidate)[0];world=[point(frame,p) for p in footprint]
            if binding:
                for poly in areas(candidate):sampler.covered([point(frame,p) for p in poly])
            triangles=[[point(frame,p,inverse=True) for p in tri] for tri in sampler.support_triangles(world)]
        except ValueError as exc:triangles=[];binding_error=str(exc)  # No replacement floor or guessed host.
    else:triangles=[]
    sign={'version':'1.0.0','rule':s.facility_sign_rule,'travel':s.facility_sign_travel,'speed':s.facility_sign_speed,'arrow':s.facility_sign_arrow,'junction_id':s.facility_sign_junction_id,'crossing_id':s.facility_sign_crossing_id,'exit_road_id':s.facility_sign_exit_road_id}
    q=propose(env,city,s.facility_region_id,s.facility_action,facility_id=s.facility_retired_id if s.facility_action=='RESTORE' else s.facility_selection_id,kind=s.facility_kind,position=position,yaw=yaw,surface_triangles=triangles,lighting={'enabled':s.facility_light_enabled,'energy':s.facility_light_energy,'color':list(s.facility_light_color)},surface_binding=binding,road_sign=sign,upgrade_asset=s.facility_upgrade_asset,asset_record=asset_record);r=q['report']
    if binding_error:
        q['blocked']=True;q['environment']=env;r['reasons'].insert(0,binding_error)
    r['surface_hosts']=sorted(set(check['road_ids']))
    if q['blocked']:
        q.update(plan=old,before=signature);r.update(changed_components=[],removed_components=[]);return q
    plan,_=prepare_environment(q['environment'],env,old)
    changed={e.component_id for e in plan.components if e.component_id not in old.component_index or e.hash!=old.component_index[e.component_id].hash};removed=set(old.component_index)-set(plan.component_index)
    targets={'facility:'+r['facility_id'],'facility-light:'+r['facility_id'],'facility-support:'+r['facility_id']}
    outside={cid:(plan.component_index.get(cid) or old.component_index[cid]).component['semantic'] for cid in changed|removed if (plan.component_index.get(cid) or old.component_index[cid]).component['semantic'] not in targets}
    if outside:raise ValueError('생활시설 편집 범위 밖의 기존 형상이 달라집니다: '+str(outside))
    protected={e.component_id for e in old.components if e.component['semantic'] in targets}
    def verify_protected():
        from building_creator.blender.road_crossing_runtime import verified_mesh
        for cid in protected:
            entry=old.component_index[cid]
            if entry.geometry_value('kind')!='ENV_LIGHT':verified_mesh(scene,env,entry,subject='생활시설')
    verify_protected();observed(scene,env,city,check,changed|removed|protected)
    managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached','bc_facility_asset_copy'}
    for obj in EnvironmentAdapter(scene).objects(env.building_id):
        if obj.get('bc_environment_component') in removed and set(obj.keys())-managed:raise ValueError('삭제할 생활시설의 실제 사용자 속성·부착물을 먼저 보존하세요: '+r['facility_id'])
    from building_creator.blender.environment_lights import signature as light_signature
    old_lights=[(obj.data,light_signature(obj.data)) for obj in EnvironmentAdapter(scene).objects(env.building_id) if obj.type=='LIGHT']
    native={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    def guard():return {o.as_pointer():value(dict(o.items())) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    def matrices():return {o.as_pointer():tuple(map(tuple,o.matrix_world)) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    properties=guard();transforms=matrices();contacts(scene,q['environment'],plan,planned=True)
    from building_creator.blender.utility_contacts import contacts as utility_contacts
    try:utility_contacts(scene,q['environment'],plan,planned=True,planned_components=changed)
    except ValueError as exc:
        q.update(environment=env,blocked=True,plan=plan,before=signature);r['reasons'].append(str(exc));r.update(changed_components=sorted(changed),removed_components=sorted(removed));return q
    def validate():
        if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('생활시설 미리보기 이후 문서·입력이 달라졌습니다. 다시 미리보기하세요.')
        if asset_preview is not None and inspect_asset_candidate(scene)!=asset_preview:raise ValueError('선택한 사용자 자산의 원본이 변경됐습니다. 다시 검사하세요.')
        if archive_preview is not None and inspect_archive(scene)!=archive_preview:raise ValueError('시설 보관 파일이 변경됐습니다. 다시 검사하세요.')
        verify_protected()
        observed(scene,env,city,check,changed|removed|protected)
        if properties!=guard() or transforms!=matrices() or native!={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}:raise ValueError('생활시설 미리보기 이후 실제 환경·사용자 속성이 달라졌습니다.')
        contacts(scene,q['environment'],plan,planned=True)
        utility_contacts(scene,q['environment'],plan,planned=True,planned_components=changed)
    def after_apply(adapter):
        from array import array
        from mathutils import Matrix,Euler,Vector
        if raw(scene)!=signature:raise ValueError('생활시설 적용 중 문서가 달라졌습니다.')
        if any(light_signature(data)!=before for data,before in old_lights):raise ValueError('적용 중 기존 광원 원본의 사용자 편집이 달라졌습니다.')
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
            if len(matches)!=1:raise ValueError('생활시설 적용 결과의 누락·중복입니다: '+e.component_id)
            obj=matches[0]
            if e.component_id not in changed:
                if facts(obj)!=native.get(obj.as_pointer()):raise ValueError('유지할 기존 환경이 달라졌습니다: '+e.component_id)
                continue
            g=e.payload['geometry']
            if g['kind']=='ENV_LIGHT':
                from building_creator.blender.environment_lights import verify
                verify(obj,g);continue
            coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords);f=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(f['origin']))@Euler((0,0,f['yaw']),'XYZ').to_matrix().to_4x4()
            if coords.tobytes()!=array('f',[x for p in g['vertices'] for x in p]).tobytes() or [list(p.vertices) for p in obj.data.polygons]!=g['faces'] or [p.material_index for p in obj.data.polygons]!=g['face_materials'] or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)):raise ValueError('실제 생활시설 형상·면 재질이 계획과 다릅니다: '+r['facility_id'])
            if 'facility_asset_binding' in g:
                from building_creator.blender.facility_asset_verification import verify
                verify(obj,g,q['environment'].data['facilities'][g['facility_id']]['asset_copy'])
        for obj in env_objs:
            if obj.as_pointer() in pending_ptrs or obj.as_pointer() not in properties:continue
            old_properties=properties[obj.as_pointer()];new_properties=value(dict(obj.items()))
            if {k:v for k,v in old_properties.items() if k not in managed}!={k:v for k,v in new_properties.items() if k not in managed}:raise ValueError('생활시설 적용 중 기존 사용자 속성·부착물이 달라졌습니다.')
        contacts(scene,q['environment'],plan)
    validate.after_apply=after_apply;q.update(validate=validate,plan=plan,before=signature);r.update(changed_components=sorted(changed),removed_components=sorted(removed));return q

def preview(scene,q):
    import bpy
    from building_creator.operators import environment
    from building_creator.generators.living import instance
    value={'owner':'FACILITY','document':q['environment'],'blockout_plan':q['plan']}
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');lines=[]
        for v in (q['report']['before'],q['report']['after']):
            if not v:continue
            frame=q['environment'].data['frames'][v['frame_id']]
            if 'support_hash' in v:
                if v.get('asset_copy'):
                    from building_creator.generators.facility_assets import body
                    from building_creator.generators.living import support
                    meshes=(body(v['asset_copy'],v['position'],v['yaw']),support(v))
                else:meshes=(instance(v),)
                for g in meshes:
                    for face in g['faces']:
                        for a,b in zip(face,face[1:]+face[:1]):lines.extend(point(frame,g['vertices'][i]) for i in (a,b))
            for poly in areas(v):
                for a,b in zip(poly,poly[1:]+poly[:1]):lines.extend(point(frame,[*p,v['position'][2]+.06]) for p in (a,b))
        value['batch']=batch_for_shader(shader,'LINES',{'pos':lines})
        if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    environment._previews[scene.as_pointer()]=value
    for area in bpy.context.screen.areas:area.tag_redraw()
