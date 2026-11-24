"""Fresh native guards for reference-only yard topology correspondence."""
from building_creator.blender.adapters.environment import load_environment_plan,EnvironmentAdapter,facts
from building_creator.core.values import digest


def validate(scene, before, desired, changes, planned, adapter=None):
    from building_creator.blender.road_runtime import observed
    from building_creator.blender.adapters.city import load_city
    from building_creator.blender.yard_runtime import contacts
    old = load_environment_plan(scene)
    plan = adapter.ground_plan if adapter else planned
    if plan is None:
        raise ValueError('마당 대응 결과의 검증된 계획이 필요합니다.')
    semantics = {c['semantic'] for c in changes}
    sources={c.get('source_semantic',c['semantic']) for c in changes}
    for change in changes:
        semantic=change['semantic'];source=change.get('source_semantic',semantic)
        original = [e for e in old.components if e.component['semantic']==source]
        result = [e for e in plan.components if e.component['semantic']==semantic]
        if len(original)!=1 or len(result)!=1:
            raise ValueError('마당 대응 계획의 원본·결과가 누락·중복됐습니다: '+source+' / '+semantic)
        if not change.get('clipped_captured_surface') and (original[0].component_id!=result[0].component_id or original[0].payload_json!=result[0].payload_json):
            raise ValueError('마당 대응이 기존 물리 형상·재질·ID를 바꿉니다: '+semantic)
    protected = {e.component_id for e in (plan if adapter else old).components if e.component['semantic'] in (semantics if adapter else sources)}
    if adapter is None:
        target = desired.data['parcels'][changes[0]['after_parcel_id']]
        observed(scene,before,load_city(scene),{'road_id':'','road_ids':[],'after':target,'references':[]},protected)
    managed = {'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
    objects = list(adapter.objects(before.building_id) if adapter else EnvironmentAdapter(scene).objects(before.building_id))
    for cid in protected:
        matches = [o for o in objects if o.get('bc_environment_component')==cid and (adapter is None or o not in adapter.pending_delete)]
        if len(matches)!=1:
            raise ValueError('마당 실제 오브젝트가 누락·중복됐습니다: '+cid)
        obj=matches[0]
        if obj.get('bc_locked') or obj.get('bc_detached'):
            raise ValueError('잠금·분리된 마당 대응은 차단합니다: '+cid)
        extra=set(obj.keys())-managed
        if extra or obj.parent or obj.children or obj.constraints or obj.animation_data or any(k!='bc_environment_owned' for k in obj.data.keys()):
            raise ValueError('마당의 사용자 속성·부착물·직접 연결을 먼저 보존하세요: '+cid+' / '+str(sorted(extra)))
        if any(c!=scene.collection and not c.get('bc_environment_owned') for c in obj.users_collection):
            raise ValueError('마당의 사용자 컬렉션 연결을 먼저 보존하세요: '+cid)
        # The old realized marker is source evidence. Newly applied geometry
        # receives its new persisted marker later; verify its actual plan below.
        if adapter is None and digest(facts(obj))!=obj.get('bc_environment_realized'):
            raise ValueError('마당 실제 메시·변환·재질의 직접 수정을 먼저 보존하세요: '+cid)
        if adapter:
            from array import array
            from mathutils import Matrix,Euler,Vector
            entry=plan.component_index[cid];g=entry.payload['geometry'];coords=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',coords)
            frame=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
            if coords.tobytes()!=array('f',[v for row in g['vertices'] for v in row]).tobytes() or [list(v.vertices) for v in obj.data.polygons]!=g['faces'] or [v.material_index for v in obj.data.polygons]!=g.get('face_materials',[0]*len(g['faces'])) or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)) or obj.get('bc_environment_plan_hash')!=entry.hash:
                raise ValueError('실제 마당 절단 결과가 면·높이·재질 인덱스·변환 계획과 다릅니다: '+entry.component_id)
            if any(c['semantic']==entry.component['semantic'] and c.get('clipped_captured_surface') for c in changes):
                materials=[adapter.materials.get((role,g['expression'],g.get('blockout',False),g.get('material_version',1),True)) for role in g['materials']]
                if any(m is None for m in materials) or list(obj.data.materials)!=materials:raise ValueError('마당 절단 결과의 재질 바인딩이 다릅니다: '+entry.component_id)
    contacts(scene,desired,plan)
