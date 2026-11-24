"""Main-thread observation boundary for point brushes and ordinary transactions."""
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,facts,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.core.vegetation import KEY,rows,metadata,selection_snapshot,edit_display_input
from building_creator.core.frames import point
from building_creator.core.values import digest
from building_creator.core.vegetation_catalog import instance_index,decode,resource_key

def signature(scene):return tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))

def settings(scene):
    s=scene.bc_environment
    return {'kind':s.veg_kind,'family':int(s.veg_family),'filter_kind':s.veg_filter,'radius':s.veg_radius,'spacing':s.veg_spacing,'density':s.veg_density,'scale':s.veg_scale,'scale_jitter':s.veg_scale_jitter,'yaw':s.veg_yaw,'yaw_jitter':s.veg_yaw_jitter,'variant':s.veg_variant,'random_variant':s.veg_random_variant,'keep_variation':s.veg_keep_variation,'seed':s.veg_seed,'slope_max':s.veg_slope_max,'height_min':s.veg_height_min,'height_max':s.veg_height_max,'water_distance':s.veg_water_distance}

def target(scene):
    env=load_environment(scene);gid=scene.bc_environment.veg_ground_id
    if env is None or gid not in env.data['grounds']:raise ValueError('식생을 편집할 지면을 명시적으로 선택하세요.')
    if env.read_only:raise ValueError('지원하지 않는 새 환경 형식입니다. 원본을 유지합니다.')
    return env,gid

def validate(scene,environment,gid):
    from building_creator.validation.reconciliation import reconcile
    from building_creator.blender.ground_sources import target_objects
    from building_creator.core.parcels import root
    plan=load_environment_plan(scene)
    ids={e.component_id for e in plan.components if e.component['semantic'].startswith('scatter:'+gid+':')}
    objects=[o for o in scene.objects if o.get('bc_environment_id')==environment.building_id and o.get('bc_environment_component') in ids]
    for obj in objects:
        extra=[a.name for a in obj.data.attributes if a.name not in ('position','bc_kind','bc_scale','bc_rotation') and not a.name.startswith('.') and not (a.name in ('sharp_face','sharp_edge') and len(a.data)==0)]
        extra.extend(k for k in obj.data.keys() if k!='bc_environment_owned')
        if extra:raise ValueError('식생 메시의 사용자 속성을 먼저 보존하세요: '+', '.join(extra))
    objects+=target_objects(scene,environment,root(environment.data,gid),plan=plan)
    if any(o.get('bc_locked') or o.get('bc_detached') for o in objects):raise ValueError('실제 지면·식생 배치의 잠금·분리를 먼저 확인하세요.')
    if any(digest(facts(o))!=o.get('bc_environment_realized') for o in objects if o.get('bc_environment_id')==environment.building_id):raise ValueError('실제 지면·식생의 직접 수정을 먼저 보존하세요. 브러시는 덮어쓰지 않습니다.')
    issues=reconcile(plan,EnvironmentAdapter(scene).bindings(environment.building_id))
    if issues:raise ValueError('환경의 누락·직접 수정 참조를 먼저 해결하세요: '+str(issues[:2]))

def sampler(scene,env,gid):
    from building_creator.blender.ground_sources import surface
    from building_creator.core.parcels import root
    frame=env.data['frames'][env.data['grounds'][gid]['frame_id']] if 'frames' in env.data else {'origin':[0,0,0],'yaw':0}
    world,_=surface(scene,env,root(env.data,gid),plan=load_environment_plan(scene))
    def sample(x,y):
        p=point(frame,[x,y,0]);return world(*p[:2])-frame['origin'][2]
    return sample

def proposal(scene,centers,action=None,*,entity_id=None):
    from building_creator.application.commands.vegetation import stroke
    env,gid=target(scene);raw=signature(scene);validate(scene,env,gid);s=scene.bc_environment
    selected_action=action or s.veg_action
    input_signature=digest([s.veg_ground_id,settings(scene),list(s.veg_position),s.veg_selected,s.veg_pick_display])
    options=settings(scene);position=list(s.veg_position) if selected_action=='EDIT' else None
    if selected_action=='EDIT' and s.veg_pick_display:
        import json
        selected_environment=env
        if 'frozen_points' not in env.data['vegetation'].get(gid,{}):
            # PICK already uses this exact deterministic projection for a
            # legacy procedural population. It is not persisted by selection.
            from building_creator.application.commands.vegetation import prepare
            selected_environment,_=prepare(env,load_city(scene),gid,load_environment_plan(scene))
        selected=next(((kind,row) for kind,row in rows(selected_environment.data['vegetation'][gid]) if row[6]==entity_id),None)
        if not selected:raise ValueError('선택한 식생 ID가 사라졌습니다. 다시 선택하세요.')
        kind,row=selected;frame=selected_environment.data['frames'][selected_environment.data['grounds'][gid]['frame_id']]
        options,position=edit_display_input(json.loads(s.veg_pick_display),gid,kind,row,frame,{'position':list(s.veg_position),'scale':s.veg_scale,'yaw':s.veg_yaw},options)
    p=stroke(env,load_city(scene),gid,load_environment_plan(scene),centers,selected_action,options,sampler(scene,env,gid),entity_id=entity_id,edit_position=position)
    native_before={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    def check():
        if signature(scene)!=raw:raise ValueError('식생 편집 도중 문서가 변경됐습니다. 현재 획을 다시 확인하세요.')
        if input_signature!=digest([s.veg_ground_id,settings(scene),list(s.veg_position),s.veg_selected,s.veg_pick_display]):raise ValueError('식생 브러시 설정이 변경됐습니다. 미리보기·획을 다시 확인하세요.')
        validate(scene,env,gid)
        from building_creator.blender.vegetation_wire_preview import check as check_wires,PreviewUnavailable
        try:
            check_wires(scene,env,p,gid)
        except PreviewUnavailable as exc:
            # The unmodified transaction still checks actual evaluated
            # instances and rolls back if any wire clearance fails. Do not
            # describe an unavailable preflight as a successful clearance.
            p['report']['wire_preview_unavailable']=str(exc)
        else:p['report'].pop('wire_preview_unavailable',None)
    def after_apply(adapter):
        from array import array
        from mathutils import Matrix,Euler,Vector
        from building_creator.core.values import seed_for
        if signature(scene)!=raw:raise ValueError('적용 중 문서가 변경됐습니다.')
        desired=adapter.ground_plan
        # Reconciliation cannot detect a generator that omitted an entire
        # authored population from both its plan and realization. Compare the
        # authority's identities/variation to planned points before native QA.
        expected_points={r[6]:(kind,[*r[:2],*r[3:]]) for kind,r in rows(p['environment'].data['vegetation'][gid])}
        actual_points={}
        for entry in desired.components:
            if entry.geometry_value('kind')!='ENV_SCATTER' or not entry.component['semantic'].startswith('scatter:'+gid+':'):continue
            for kind,values in entry.geometry_value('groups').items():
                for row in values:
                    if len(row)<7 or row[6] in actual_points:raise ValueError('문서의 식생 ID가 계획에서 누락·중복됐습니다: '+gid)
                    actual_points[row[6]]=(kind,[*row[:2],*row[3:]])
        if actual_points!=expected_points:raise ValueError('문서의 식생 점·종류·변형·크기·회전이 생성 계획에 모두 반영되지 않았습니다: '+gid)
        for entry in desired.components:
            g=entry.payload['geometry']
            if g['kind']!='ENV_SCATTER':continue
            objects=[o for o in adapter.objects(env.building_id) if o.get('bc_environment_component')==entry.component_id and o not in adapter.pending_delete]
            if len(objects)!=1:raise ValueError('식생 결과 오브젝트가 누락·중복됐습니다.')
            obj=objects[0];kinds=('GRASS','ROCK','SHRUB','TREE') if g.get('resource_version',1)>=2 else ('GRASS','SHRUB','TREE')
            points=[(kind,p) for kind in kinds for p in g['groups'][kind]]
            positions=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',positions)
            expected=array('f',[v for _,p in points for v in p[:3]])
            frame=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
            if positions.tobytes()!=expected.tobytes() or len(obj.data.polygons) or len(obj.data.edges) or obj.matrix_world!=matrix or obj.get('bc_environment_plan_hash')!=entry.hash:raise ValueError('결과 식생의 점·행렬이 계획과 다릅니다.')
            for name,dtype,prop,width in (('bc_kind','i','value',1),('bc_scale','f','vector',3),('bc_rotation','f','vector',3)):
                values=array(dtype,[0])*(len(points)*width);attr=obj.data.attributes.get(name)
                if attr is None or len(attr.data)!=len(points):raise ValueError('식생 변형 속성이 누락됐습니다.')
                attr.data.foreach_get(prop,values)
                if name=='bc_kind':target=array('i',[instance_index(k,p[5] if len(p)>5 else seed_for(42,p[0],p[1])%3,g.get('resource_version',1)) if g.get('resource_version',1)>=2 else instance_index(k,0,1) for k,p in points])
                else:target=array('f',[v for _,p in points for v in ([p[3]]*3 if name=='bc_scale' else [0,0,p[4]])])
                if values.tobytes()!=target.tobytes():raise ValueError('결과 식생 종류·변형·크기·회전이 계획과 다릅니다.')
            mods=[m for m in obj.modifiers if m.type=='NODES']
            from building_creator.application.commands.vegetation_resources import scoped_key
            if len(mods)!=1 or not mods[0].node_group or mods[0].node_group.get('bc_environment_scatter')!=scoped_key(g['expression'],g.get('resource_version',1),g.get('resource_base',4),g.get('vegetation_resources')):raise ValueError('식생 자원 연결이 계획과 다릅니다.')
            if g.get('vegetation_resources'):
                from building_creator.blender.vegetation_resources import verify as verify_copied
                verify_copied(p['environment'],g['vegetation_resources'],g['expression'],g.get('resource_version',1),g.get('resource_base',4))
            elif g.get('resource_version') in (5,6):
                from building_creator.core.vegetation_catalog import entries,encode
                from building_creator.assets.vegetation_catalog import identity,resolve
                import json
                collections=[n.inputs['Collection'].default_value for n in mods[0].node_group.nodes if n.bl_idname=='GeometryNodeCollectionInfo']
                if len(collections)!=1 or collections[0] is None or collections[0].children or len(collections[0].objects)!=33:raise ValueError('식생 형태 자원의 누락·중복을 확인하세요.')
                for prototype,(kind,family,variant) in zip(sorted(collections[0].objects,key=lambda o:o.name),entries()):
                    binding=json.loads(prototype.get('bc_vegetation_asset','{}'))
                    if binding!=resolve(kind,g['expression'],family,variant,g['resource_version'])[1] or prototype.get('bc_vegetation_family')!=family or prototype.get('bc_vegetation_variant')!=variant or prototype.type!='MESH':raise ValueError('식생 형태의 실제 인스턴스 순서·자산 참조가 다릅니다.')
        changed=adapter.changed_ids or set()
        for obj in adapter.objects(env.building_id):
            if obj.get('bc_environment_component') not in changed and obj.as_pointer() in native_before and facts(obj)!=native_before[obj.as_pointer()]:raise ValueError('범위 밖의 실제 환경이 변경됐습니다.')
    check.after_apply=after_apply
    check()
    p.update(validate=check,before=raw,ground_id=gid)
    return p

def pick(scene,world_xy):
    from building_creator.application.commands.vegetation import prepare
    env,gid=target(scene);env,_=prepare(env,load_city(scene),gid,load_environment_plan(scene));frame=env.data['frames'][env.data['grounds'][gid]['frame_id']]
    import math
    values=[(math.dist(point(frame,p[:3])[:2],world_xy[:2]),kind,p) for kind,p in rows(env.data['vegetation'][gid])]
    if not values:raise ValueError('선택할 식생이 없습니다.')
    distance,kind,p=min(values,key=lambda t:t[0])
    if distance>scene.bc_environment.veg_radius:raise ValueError('브러시 반경 안에 선택할 식생이 없습니다.')
    remember_pick(scene,gid,kind,p,frame)
    return p[6]

def remember_pick(scene,gid,kind,p,frame):
    import json
    s=scene.bc_environment;s.veg_selected=p[6];s.veg_scale=p[3];s.veg_yaw=p[4];s.veg_kind=kind;family,variant=decode(kind,p[5]);s.veg_family=str(family);s.veg_variant=variant;s.veg_position=point(frame,p[:3])
    s.veg_pick_display=json.dumps(selection_snapshot(gid,kind,p,frame,{'position':list(s.veg_position),'scale':s.veg_scale,'yaw':s.veg_yaw}),sort_keys=True)

def refresh_pick(scene):
    env,gid=target(scene);s=scene.bc_environment
    selected=next(((kind,row) for kind,row in rows(env.data['vegetation'][gid]) if row[6]==s.veg_selected),None)
    if selected:remember_pick(scene,gid,*selected,env.data['frames'][env.data['grounds'][gid]['frame_id']])
    else:s.veg_pick_display=''

def message(report):
    reasons=' · '.join(str(k)+' '+str(v) for k,v in report['skipped'].items())
    upgrade=report.get('realization_upgrade')
    return '추가 '+str(len(report['added']))+' · 제거 '+str(len(report['removed']))+' · 교체/수정 '+str(len(report['replaced']))+' · 보호 유지 '+str(len(report['protected']))+(' · 복사 지면 식생 실현1.1 · 기존 점 '+str(len(upgrade['point_ids'])) if upgrade else '')+(' · 제외: '+reasons if reasons else '')+(' · 전선 미리보기 불가 · 확정 시 실제 형상 검사: '+report['wire_preview_unavailable'] if report.get('wire_preview_unavailable') else '')
