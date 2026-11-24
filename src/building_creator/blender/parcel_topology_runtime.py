"""Fresh native attachment guards around the existing combined transaction."""
from building_creator.blender.adapters.environment import load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.core.fence_topology import identities
from building_creator.core.fences import layout


def validate_attachments(scene,before,desired,report,planned,adapter=None,*,validated_yards=()):
    from building_creator.blender.road_runtime import observed
    from building_creator.blender.fence_runtime import contacts
    import bpy
    old=load_environment_plan(scene);plan=adapter.ground_plan if adapter else planned
    if plan is None:raise ValueError('담장 대응 결과의 검증된 계획이 필요합니다.')
    old_semantics=set()
    for fid in report['before_fence_ids']:old_semantics.update(identities(before.data['fences'][fid],layout(before.data,before.data['fences'][fid])))
    new_semantics=set()
    for fid in report['after_fence_ids']:new_semantics.update(identities(desired.data['fences'][fid],layout(desired.data,desired.data['fences'][fid])))
    allowed=old_semantics|new_semantics|{'parcel:'+pid for pid in report['affected_parcel_ids']}
    allowed.update(c['semantic'] for c in validated_yards)
    allowed.update(c.get('source_semantic',c['semantic']) for c in validated_yards)
    changed={cid for cid in set(old.component_index)|set(plan.component_index) if cid not in old.component_index or cid not in plan.component_index or old.component_index[cid].hash!=plan.component_index[cid].hash}
    if any((plan.component_index.get(cid) or old.component_index[cid]).component['semantic'] not in allowed for cid in changed):raise ValueError('필지 부착물 대응이 기존 건물·대지·도로·지형·식생을 바꿉니다.')
    protected={e.component_id for e in old.components if e.component['semantic'] in old_semantics}
    if adapter is None:
        parcel=desired.data['parcels'][next(pid for pid in report['affected_parcel_ids'] if pid in desired.data['parcels'])]
        observed(scene,before,load_city(scene),{'road_id':'','road_ids':[],'after':parcel,'references':[]},protected)
        managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
        for obj in EnvironmentAdapter(scene).objects(before.building_id):
            if obj.get('bc_environment_component') not in protected:continue
            extra=set(obj.keys())-managed
            if extra or obj.parent or obj.children or obj.constraints or obj.animation_data:raise ValueError('담장 부품의 사용자 속성·부착물·연결을 먼저 보존하세요: '+str(obj.get('bc_environment_component'))+' / '+str(extra))
            if any(c!=scene.collection and not c.get('bc_environment_owned') for c in obj.users_collection):raise ValueError('담장 부품의 사용자 컬렉션 연결을 먼저 보존하세요: '+str(obj.get('bc_environment_component')))
    else:
        from array import array
        from mathutils import Matrix,Euler,Vector
        for entry in plan.components:
            if entry.component['semantic'] not in new_semantics:continue
            objects=[o for o in adapter.objects(before.building_id) if o.get('bc_environment_component')==entry.component_id and o not in adapter.pending_delete]
            if len(objects)!=1:raise ValueError('담장 부품 대응의 실제 메시가 누락·중복됐습니다: '+entry.component_id)
            obj=objects[0];g=entry.payload['geometry'];values=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',values)
            expected=array('f',[v for row in g['vertices'] for v in row]);frame=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
            if values.tobytes()!=expected.tobytes() or [list(p.vertices) for p in obj.data.polygons]!=g['faces'] or [p.material_index for p in obj.data.polygons]!=g.get('face_materials',[0]*len(g['faces'])) or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)) or obj.get('bc_environment_plan_hash')!=entry.hash:raise ValueError('실제 담장·대문 대응 결과가 계획과 다릅니다: '+entry.component_id)
    for fid in report['after_fence_ids']:contacts(scene,desired,plan,desired.data['fences'][fid])
