"""Observed preflight and value-only preview; publication stays transactional."""
from building_creator.blender.ground_sources import surface,target_objects,validate_links,value_surface
from building_creator.core.frames import point
from building_creator.core.ground_surface import definition
from building_creator.core.environment import bounds_of,intersects


def terrain_entries(plan,gid):
    return [e for e in plan.components if e.geometry_value('ground_id')==gid or e.component['semantic'].startswith('terrain:'+gid+':')]


def planned_surface(document,plan,gid):
    from mathutils import Vector
    from mathutils.geometry import tessellate_polygon
    vertices=[];triangles=[]
    for e in terrain_entries(plan,gid):
        g=e.payload['geometry'];frame=g.get('frame');offset=len(vertices)
        vertices.extend([point(frame,v) if frame else list(v) for v in g['vertices']])
        for face in g['faces']:
            if len(face)==3:triangles.append([offset+i for i in face]);continue
            vectors=[Vector(g['vertices'][i]) for i in face];lookup={tuple(v):i for v,i in zip(vectors,face)}
            triangles.extend([[offset+(face[v] if isinstance(v,int) else lookup[tuple(v)]) for v in t] for t in tessellate_polygon([vectors])])
    return value_surface(vertices,triangles),definition(document,gid)


def validate_proposal(scene,previous,desired,bindings=None,accepted=None):
    from building_creator.blender.adapters.environment import load_environment_plan
    from building_creator.generators.environment import EnvironmentGenerator
    added={gid for gid,g in desired.data['grounds'].items() if g['kind']=='MESH' and (previous is None or gid not in previous.data['grounds'])}
    targets=[gid for gid,g in desired.data['grounds'].items() if gid in added or g.get('applications')!=(previous.data['grounds'].get(gid,{}).get('applications') if previous else None)]
    if not targets:return validate_links(scene,desired,bindings,accepted=accepted)
    if previous is None and any(gid not in added or desired.data['grounds'][gid].get('applications') for gid in targets):raise ValueError('먼저 환경 소유의 편집 지형을 가져오세요.')
    old_plan=load_environment_plan(scene)
    if previous is not None:validate_links(scene,previous,bindings,accepted=accepted)
    planner=EnvironmentGenerator()
    if previous is not None and old_plan is not None:planner.seed(previous,old_plan)
    plan=planner.generate(desired)
    proposed={};changes=[];top=-float('inf')
    for gid in targets:
        ground=desired.data['grounds'][gid]
        if ground.get('locked') or ground.get('detached') or desired.data['villages'].get(ground['owner_id'],{}).get('locked'):
            raise ValueError('잠금·분리된 대상 지형 또는 마을입니다.')
        proposed[gid]=planned_surface(desired,plan,gid)
        if gid in added:continue
        actual,_=surface(scene,previous,gid,bindings,old_plan,accepted)
        # Full influence coverage: holes cannot be filled by moving surrounding vertices.
        for app in ground.get('applications',{}).values():
            a,b,c,d=app['bounds'];actual.covered([point(app['target_frame'],[x,y,0])[:2] for x,y in ((a,b),(c,b),(c,d),(a,d))])
        new={e.component_id:e for e in terrain_entries(plan,gid)}
        for obj in target_objects(scene,previous,gid,bindings,old_plan):
            cid=obj['bc_environment_component'];before=old_plan.component_index[cid];after=new.get(cid)
            if after is None:raise ValueError('기존 지형 구성품 ID를 보존할 수 없습니다.')
            if before.hash!=after.hash and (obj.get('bc_locked') or obj.get('bc_detached') or obj.modifiers):raise ValueError('수정 범위의 실제 지형이 잠금·분리되었거나 모디파이어가 있습니다.')
            old=before.payload['geometry'];now=after.payload['geometry']
            if len(old['vertices'])!=len(now['vertices']) or old['faces']!=now['faces']:raise ValueError('대상 지형의 위상은 적용 중 변경하지 않습니다.')
            changed={i for i,(a,b) in enumerate(zip(old['vertices'],now['vertices'])) if a!=b}
            frame=now.get('frame')
            for face in now['faces']:
                if changed.intersection(face):
                    world=[point(frame,now['vertices'][i]) if frame else now['vertices'][i] for i in face]
                    changes.append(bounds_of(world));top=max(top,max(v[2] for v in world))
        # Preserve all existing target scatter rows, even when not locked.
        for old in old_plan.components:
            if old.component['semantic'].startswith('scatter:'+gid+':'):
                after=plan.component_index.get(old.component_id)
                if after is None or old.geometry_value('groups')!=after.geometry_value('groups'):
                    raise ValueError('기존 대상 지형의 식생 접지와 배치를 보존할 수 없습니다. 식생 이동·삭제는 자동 수행하지 않습니다.')
    for category in ('regions','parcels','facilities'):
        for item in desired.data.get(category,{}).values():
            if not (item.get('locked') or item.get('detached')):continue
            frame=desired.data['frames'][item['frame_id']]
            poly=item.get('polygon')
            if poly is None and item.get('bounds'):
                a,b,c,d=item['bounds'];poly=[[a,b],[c,b],[c,d],[a,d]]
            if poly and any(intersects(bounds_of([point(frame,v) for v in poly]),change) for change in changes):raise ValueError('다른 보호·잠금 영역과 적용 범위가 충돌합니다.')
    validate_links(scene,desired,bindings,plan,accepted,proposed)
    return {'plan':plan,'affected_bounds':changes,'affected_z':top if changes else 0,'proposed':proposed}


def proposal(scene,env,city,vid,obj,blend=4.):
    from building_creator.blender.ground_sources import selected_target
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.application.commands.ground import apply_village,unapply_to_link
    selected,town,gid,bindings=selected_target(scene,env,obj,city=city)
    if bindings or selected.data['grounds'][gid]['kind']=='EXTERNAL':raise ValueError('외부 원본은 읽기 전용입니다. 편집용 복사본을 명시적으로 가져온 후 적용하세요.')
    transition=None
    if selected.data['villages'].get(vid,{}).get('ground_mode')=='APPLY_TERRAIN':
        selected,town,transition=unapply_to_link(selected,town,vid)
    desired,town=apply_village(selected,town,vid,gid,blend)
    result=validate_proposal(scene,load_environment(scene),desired)
    if transition:result.update(transition,new_ground_id=gid,transition='REAPPLY')
    return desired,town,{},result


def unapply_proposal(scene,env,city,vid):
    from building_creator.application.commands.ground import unapply_to_link
    desired,town,report=unapply_to_link(env,city,vid)
    report.update(validate_proposal(scene,env,desired))
    return desired,town,{},report


def move_applied_proposal(scene,env,city,vid,origin,yaw):
    from building_creator.application.commands.ground import move_applied_village
    desired,town,report=move_applied_village(env,city,vid,origin,yaw)
    report.update(validate_proposal(scene,env,desired))
    return desired,town,report


def relink_applied_proposal(scene,env,city,vid,obj):
    """Atomically restore the old layer and explicitly connect a new ground."""
    from building_creator.blender.ground_sources import selected_target,surface
    from building_creator.application.commands.ground import link_village,unapply_to_link
    selected,town,gid,bindings=selected_target(scene,env,obj,city=city)
    selected,town,report=unapply_to_link(selected,town,vid)
    _,evidence=surface(scene,selected,gid,bindings)
    desired,town=link_village(selected,town,vid,gid,evidence)
    report.update(validate_proposal(scene,env,desired,bindings));report.update(new_ground_id=gid,transition='RELINK')
    return desired,town,bindings,report
