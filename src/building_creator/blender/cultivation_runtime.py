"""Native crop/soil/dike verification on existing Environment components."""


def retirement_guard(objects):
    """Only unmodified explicit crop realizations can lose their native ID."""
    from building_creator.core.values import digest
    from building_creator.blender.adapters.environment import facts
    allowed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_cultivation_surface','bc_locked','bc_detached','bc_observation_version','bc_realized_hash'}
    for obj in objects:
        if not obj.get('bc_cultivation_surface'):continue
        label=str(obj.get('bc_cultivation_surface'))
        if set(obj.keys())-allowed or set(obj.data.keys())-{'bc_environment_owned'} or obj.parent or obj.constraints or obj.animation_data or obj.data.animation_data or obj.modifiers or obj.data.uv_layers or len(obj.users_scene)!=1 or set(obj.users_collection)!={obj.users_scene[0].collection}:raise ValueError('제거할 경작 실체의 사용자 속성·연결·부착물을 먼저 보존하세요: '+label)
        if obj.get('bc_locked') or obj.get('bc_detached') or digest(facts(obj))!=obj.get('bc_environment_realized'):raise ValueError('잠금·분리·직접 수정된 경작 실체를 보존합니다: '+label)


def obstacles(scene,document,plan,pid):
    from building_creator.blender.facility_runtime import user_obstacles
    from building_creator.core.regions import overlap
    from building_creator.core.frames import point
    p=document.data['parcels'][pid];frame=document.data['frames'][p['frame_id']];poly=[point(frame,xy) for xy in p['polygon']]
    entry=next(e for e in plan.components if e.component['semantic']=='cultivation:'+pid);g=entry.payload['geometry'];zs=[q[2]+frame['origin'][2] for q in g['vertices']]
    low,high=min(zs),max(zs)
    for name,outline,lo,hi in user_obstacles(scene):
        if hi>=low and lo<=high and overlap(poly,outline)>1e-7:raise ValueError('새 경작이 기존 사용자 실체와 충돌합니다. 자동 이동·삭제하지 않습니다: '+pid+' / '+name)

def verify_mesh(scene,document,entry,accepted=None,*,ctx=None):
    from building_creator.blender.road_crossing_runtime import verified_mesh
    obj=verified_mesh(scene,document,entry,accepted,subject='경작 필지',
                      objects_by_cid=ctx.objects_by_cid if ctx else None,
                      verified_cids=ctx.verified_cids if ctx else None)
    if obj.get('bc_cultivation_surface')!=entry.geometry_value('parcel_id') or obj.modifiers or obj.data.uv_layers:
        raise ValueError('실제 경작 필지 참조·수정자·사용자 UV를 먼저 보존하세요: '+entry.component_id)
    return obj


def contacts(scene,document,plan,*,accepted=None,ctx=None):
    from building_creator.core.cultivation import record
    parcels={pid for pid,p in document.data.get('parcels',{}).items() if record(p) is not None}
    components=plan.components if plan is not None else ()
    entries=[e for e in components if '"cultivation":' in e.canonical_payload and e.geometry_value('cultivation')]
    if len(entries)!=len(parcels) or {e.geometry_value('parcel_id') for e in entries}!=parcels:raise ValueError('실제 경작 필지의 계획 ID가 누락·중복됐습니다.')
    cache={}
    for entry in entries:
        obj=verify_mesh(scene,document,entry,accepted,ctx=ctx);g=entry.payload['geometry']
        if g.get('support_mode')!='TERRAIN':continue
        parcel=document.data['parcels'][g['parcel_id']];gid=parcel['ground_id']
        from building_creator.blender.ground_sources import surface
        if gid not in cache:cache[gid]=surface(scene,document,gid,plan=plan,accepted=accepted,ctx=ctx)[0]
        sample=cache[gid]
        # Read the realized soil bottoms and clump roots. Plan-only support
        # metadata cannot substitute for native mesh/terrain contact.
        for indices,offset in ((range(len(g['support_points'])),0.),(g['crop_root_indices'],.105)):
            for i in indices:
                p=obj.matrix_world@obj.data.vertices[i].co
                if abs(p.z-sample(p.x,p.y)-offset)>.001:raise ValueError('실제 경작 토양·작물의 지형 접지가1mm를 넘습니다: '+g['parcel_id']+' / '+str(i))
