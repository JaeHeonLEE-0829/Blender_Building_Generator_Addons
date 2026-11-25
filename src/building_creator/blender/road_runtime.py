"""Observe real dependencies, propose a road, verify actual result and contacts."""
import math
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene,root_for
from building_creator.core.values import digest
from building_creator.core.frames import point
from building_creator.core.parcels import root
from building_creator.validation.reconciliation import reconcile

def connection_contacts(scene,document,plan,report,*,planned=False,accepted=None):
    """Cross-frame seam and existing-resource checks for explicit scene links."""
    from building_creator.core.road_connections import typed,endpoint
    from building_creator.core.regions import overlap
    from building_creator.core.road_curves import transform
    from building_creator.core.roads import strip_polygons
    from building_creator.core.environment import polygon_distance
    from building_creator.blender.road_crossing_runtime import verified_mesh
    connection=typed(document.data).get(report['connection_id'])
    if connection:
        def end_vertices(rid,ref):
            entry=next((e for e in plan.components if e.component['semantic']=='road:'+rid),None)
            if entry is None:
                raise ValueError('연결할 도로 메시가 생성 계획에 없습니다: '+rid+' / '+report['connection_id'])
            g=entry.payload['geometry'];frame=g.get('frame',{'origin':[0,0,0],'yaw':0})
            expected=[point(frame,p) for p in g['vertices']];axis=ref['outward'];center=ref['world']
            selected=[i for i,p in enumerate(expected) if abs(sum((p[k]-center[k])*axis[k] for k in (0,1)))<=1e-7]
            if not selected:raise ValueError('연결 끝의 실제 단면 정점이 없습니다: '+rid)
            if any(set(face)<=set(selected) for face in g['faces']):raise ValueError('명시한 연결 끝에 막힌 중복 끝마감 면이 남았습니다: '+rid)
            if planned:return [expected[i] for i in selected]
            obj=verified_mesh(scene,document,entry,accepted,subject='마을 간 연결 도로')
            return [list(obj.matrix_world@obj.data.vertices[i].co) for i in selected]
        import math
        for ref in connection['endpoints']:
            e=endpoint(document.data,ref['road_id'],ref['point_id']);a=end_vertices(e['road_id'],e);b=end_vertices(connection['road_id'],e)
            if max(min(math.dist(p,q) for q in b) for p in a)>.001 or max(min(math.dist(p,q) for q in a) for p in b)>.001:raise ValueError('연결 도로 단면의 실제 틈·높이 오차가1mm를 넘습니다: '+connection['connection_id']+' / '+e['road_id'])
    gid=root(document.data,report['after']['ground_id'])
    from building_creator.blender.fence_runtime import contacts as fences
    from building_creator.blender.yard_runtime import contacts as yards
    from building_creator.blender.facility_runtime import contacts as facilities,user_obstacles
    from building_creator.blender.utility_contacts import contacts as wires
    for f in document.data.get('fences',{}).values():
        if root(document.data,f['ground_id'])==gid:fences(scene,document,plan,f,accepted=accepted,planned=planned)
    yards(scene,document,plan,planned=planned,accepted=accepted)
    facilities(scene,document,plan,planned=planned,accepted=accepted)
    wires(scene,document,plan,planned=planned)
    if not connection:return
    road=document.data['roads'][connection['road_id']];frame=document.data['frames'][road['frame_id']]
    world=transform(road,lambda p:point(frame,p));strips=list(strip_polygons(world))
    from building_creator.core.vegetation import plant_radius
    for entry in plan.components:
        if entry.geometry_value('kind')!='ENV_SCATTER':continue
        g=entry.payload['geometry'];other=g.get('frame',{'origin':[0,0,0],'yaw':0})
        for kind,rows in g['groups'].items():
            for row in rows:
                q=point(other,row[:3]);radius=plant_radius(kind,row[3])
                if any(polygon_distance(*q[:2],s)<radius-1e-7 for s in strips):raise ValueError('연결 도로가 기존 실제 식생과 충돌합니다: '+str(row[6] if len(row)>6 else row[:2]))
    from building_creator.blender.adapters.city import roots
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import envelope
    from mathutils import Vector
    bodies={}
    for obj in roots(scene):
        bid=obj['bc_city_design_id']
        if bid not in bodies:bodies[bid]=envelope(load_plan(bid))
        poly=[list(obj.matrix_world@Vector([p[0],p[1],0]))[:2] for p in bodies[bid]]
        if any(overlap(s,poly)>1e-7 for s in strips):raise ValueError('연결 도로가 실제 건물 형상과 충돌합니다: '+obj['bc_city_placement_id'])
    lo=min(p[2] for p in world['points'])-.3;hi=max(p[2] for p in world['points'])+5.5
    for label,poly,bottom,top in user_obstacles(scene):
        if top<lo or bottom>hi:continue
        if any(overlap(s,poly)>1e-7 for s in strips):raise ValueError('연결 도로의 통과 공간이 사용자 자원과 겹칩니다: '+str(label))


def raw(scene):return tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))

def inputs(scene):
    from building_creator.application.services.road_proposal import FIELDS,VECTORS
    s=scene.bc_environment
    runtime_fields=(*FIELDS,'road_via_points','road_connect_segment_b_index')
    return tuple(tuple(getattr(s,k)) if k in VECTORS else getattr(s,k) for k in runtime_fields)

def observed(scene,env,city,report,changed=()):
    plan=load_environment_plan(scene)
    issues=reconcile(plan,EnvironmentAdapter(scene).bindings(env.building_id))
    if issues:raise ValueError('실제 환경의 직접 수정·누락을 먼저 확인하세요: '+str(issues[:2]))
    if city:
        if reconcile(city.plan(env.data['frames']),CityAdapter(scene).bindings(city.building_id)):raise ValueError('실제 건물 배치의 직접 수정·참조를 먼저 확인하세요.')
        from building_creator.blender.adapters.execution import load_plan,BlenderExecutionAdapter
        for bid in city.data['designs']:
            source=source_scene(bid);p=load_plan(bid)
            if source is None or p is None or reconcile(p,BlenderExecutionAdapter(source).bindings(bid)):raise ValueError('건물 원본의 직접 수정·참조를 먼저 보존하세요: '+bid)
    semantics={'road:'+rid for rid in report.get('affected_road_ids',report.get('road_ids',[report['road_id']]))}
    semantics.update('region:'+rid for rid in report.get('region_ids',[report['after']['region_id']]))
    if report.get('junction_id'):semantics.update('junction:'+key for key in report.get('junction_ids',[report['junction_id']]))
    semantics.update('crossing:'+x['junction_id']+':'+x['crossing_id'] for x in report.get('crossing_changes',[]))
    semantics.update('parcel:'+r['parcel_id'] for r in report['references'] if r.get('parcel_id'))
    reference_ids={e.component_id for e in plan.components if e.component['semantic'] in semantics}
    for obj in EnvironmentAdapter(scene).objects(env.building_id):
        cid=obj.get('bc_environment_component')
        if cid in reference_ids or cid in changed:
            if obj.get('bc_locked') or obj.get('bc_detached'):raise ValueError('잠금·분리된 실제 도로·경계·변경 지면입니다: '+str(cid))
        if cid not in changed:continue
        if obj.parent or obj.constraints or obj.animation_data:raise ValueError('변경 메시의 사용자 연결·애니메이션을 먼저 보존하세요: '+obj.name)
        if obj.get('bc_ground_copy'):continue  # Full source mesh/UV/attribute evidence is already validated.
        if obj.type=='LIGHT':
            entry=plan.component_index[cid]
            if entry.geometry_value('kind')!='ENV_LIGHT' or obj.data.animation_data or set(obj.data.keys())-{'bc_environment_owned'}:raise ValueError('환경 광원의 사용자 속성·애니메이션을 먼저 보존하세요: '+str(cid))
            continue
        if obj.type=='CURVE':
            from building_creator.blender.utility_contacts import verify_existing
            entry=plan.component_index[cid]
            if entry.geometry_value('kind')!='ENV_CURVE' or set(obj.data.keys())-{'bc_environment_owned'}:raise ValueError('전선 Curve의 사용자 데이터·부착물을 먼저 보존하세요: '+str(cid))
            verify_existing(obj,entry.payload['geometry']);continue
        entry=plan.component_index[cid];g=entry.payload['geometry'];expected={a['name'] for a in g.get('attributes',[])}
        if obj.get('bc_water_surface'):
            from building_creator.blender.water_runtime import verify_mesh
            verify_mesh(scene,env,entry)
            continue
        if obj.get('bc_cultivation_surface'):
            from building_creator.blender.cultivation_runtime import verify_mesh as verify_cultivation
            verify_cultivation(scene,env,entry)
            continue
        if obj.get('bc_coast_surface'):
            from building_creator.blender.coast_runtime import verify_mesh as verify_coast
            verify_coast(scene,env,entry)
            continue
        if obj.get('bc_facility_asset_copy') or obj.get('bc_boundary_asset_copy'):
            if obj.get('bc_facility_asset_copy'):
                fid=g.get('facility_id');facility=env.data.get('facilities',{}).get(fid,{})
                copied=facility.get('asset_copy')
                if g.get('facility_asset_binding')!=facility.get('asset_binding') or not copied:raise ValueError('복사 시설의 실제 자산 참조를 확인하세요: '+str(cid))
            else:
                from building_creator.core.fence_assets import KEY as FENCE_ASSETS
                fence=env.data.get('fences',{}).get(g.get('fence_id'),{})
                copied=fence.get('extensions',{}).get(FENCE_ASSETS,{}).get('panels',{}).get(g.get('fence_part'))
                asset=copied.get('asset',{}) if copied else {}
                binding={'asset_id':asset.get('asset_id'),'asset_version':asset.get('version'),'content_hash':asset.get('content_hash'),'binding_mode':'EXACT'}
                if not copied or g.get('boundary_asset_binding')!=binding:raise ValueError('복사 담장 자산의 실제 참조를 확인하세요: '+str(cid))
            uvs=set(g.get('uv_maps',{}))|({'BC Foliage'} if 'corner_uvs' in g else set())
            actual_uvs={layer.name for layer in obj.data.uv_layers}
            extras=[a.name for a in obj.data.attributes if a.name not in {'position','material_index','sharp_face','sharp_edge',*expected,*uvs} and not a.name.startswith('.') and not (a.name=='custom_normal' and 'corner_normals' in g)]
            extras.extend(k for k in obj.data.keys() if k not in {'bc_environment_owned','bc_mesh_layers_contract','bc_corner_normals_contract'})
            if extras or actual_uvs!=uvs or obj.data.shape_keys or obj.data.animation_data:
                raise ValueError('복사 시설의 추가 사용자 속성·UV·애니메이션을 먼저 보존하세요: '+str(cid)+' / '+', '.join(extras))
            from building_creator.blender.facility_asset_verification import verify
            verify(obj,g,copied)
            continue
        extra=[a.name for a in obj.data.attributes if a.name not in {'position','material_index','sharp_face','sharp_edge',*expected} and not a.name.startswith('.')]
        extra.extend(k for k in obj.data.keys() if k!='bc_environment_owned')
        if extra or obj.data.uv_layers or any(p.use_smooth!=g.get('smooth',False) for p in obj.data.polygons):raise ValueError('변경 메시의 사용자 속성·UV·표면 수정을 먼저 보존하세요: '+obj.name+' · '+', '.join(extra))
        edge=obj.data.attributes.get('sharp_edge')
        if edge and any(v.value for v in edge.data):raise ValueError('사용자 모서리 표면 수정을 먼저 보존하세요: '+obj.name)

def planned_surface(scene,document,plan,gid):
    from building_creator.blender.ground_sources import surface,value_surface
    target=root(document.data,gid);ground=document.data['grounds'][target]
    if ground['kind']=='EXTERNAL':return surface(scene,document,target,plan=plan)[0]
    from building_creator.application.services.road_proposal import mesh_values
    vertices,faces=mesh_values(document,plan,gid)
    return value_surface(vertices,faces)

# Synchronous compatibility calls and worker checks use the SAME pure logic.
from building_creator.application.services.road_proposal import contacts,protected_contacts


def consume(steps):
    while True:
        try:next(steps)
        except StopIteration as done:return done.value


def proposal(scene):return consume(proposal_steps(scene))


def proposal_steps(scene,cancelled=lambda:False,*,fields=None,compute=None,input_reader=inputs):
    from concurrent.futures import ThreadPoolExecutor
    from building_creator.core.environment import EnvironmentDocument
    from building_creator.core.city import CityDocument
    from building_creator.application.services.road_proposal import FIELDS,compute as road_compute
    from building_creator.application.services.transaction import Cancelled
    runtime_fields=fields or (*FIELDS,'road_via_points','road_connect_segment_b_index')
    signature=raw(scene);settings=input_reader(scene);values=dict(zip(runtime_fields,settings));compute=compute or road_compute
    def check():
        if cancelled():raise Cancelled('도로 미리보기 취소')
        if raw(scene)!=signature or input_reader(scene)!=settings:raise ValueError('도로 계산 중 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
    def work():
        env=EnvironmentDocument.loads(signature[0]) if signature[0] else None
        city=CityDocument.loads(signature[1]) if signature[1] else None
        if env is None or env.read_only:raise ValueError('편집 가능한 기존 환경 문서가 필요합니다.')
        return env,city,compute(env,city,values)
    pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-road-command')
    try:
        future=pool.submit(work)
        while not future.done():check();yield 'WAIT'
        check();env,city,p=future.result()
    finally:pool.shutdown(wait=False,cancel_futures=True)
    return (yield from prepare_steps(scene,p,signature,settings,input_reader,cancelled,source=(env,city)))


def support_steps(before,after,report,old_surface,new_surface,gid,check):
    from concurrent.futures import ThreadPoolExecutor
    from building_creator.application.services.main_thread_queries import MainThreadQueries
    from building_creator.application.services.road_proposal import QueriedSurface
    queries=MainThreadQueries();pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-road-coverage')
    # Only copied Python projection values enter the worker, never a BVH or RNA.
    old=QueriedSurface(old_surface.projection,queries,'OLD',gid)
    new=QueriedSurface(new_surface.projection,queries,'NEW',gid)
    def work():
        queries.check();contacts(after,report,new)
        queries.check();protected_contacts(before,after,report,old,new)
        queries.check()
    def measure(stage,identity,points):
        check()
        if identity!=gid or stage not in ('OLD','NEW'):raise ValueError('명시한 도로 접지 관찰 대상이 다릅니다.')
        sample=old_surface if stage=='OLD' else new_surface
        return [sample(x,y) for x,y in points]
    try:
        future=pool.submit(work)
        while not future.done():check();queries.drain(measure);yield 'WAIT'
        check();future.result()
    finally:queries.close();pool.shutdown(wait=False,cancel_futures=True)


def prepare(scene,p,signature,settings,input_reader):
    return consume(prepare_steps(scene,p,signature,settings,input_reader))


def prepare_steps(scene,p,signature,settings,input_reader,cancelled=lambda:False,*,source=None):
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.blender.road_crossing_runtime import contacts as crossing_contacts
    from building_creator.blender.adapters.restoration import value
    from building_creator.application.services.transaction import Cancelled
    from building_creator.application.services.prepared_environment import PreparedEnvironment
    from concurrent.futures import ThreadPoolExecutor
    env,city=source or (load_environment(scene),load_city(scene))
    def check():
        if cancelled():raise Cancelled('도로 미리보기 취소')
        if raw(scene)!=signature or input_reader(scene)!=settings:raise ValueError('도로 계산 중 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
    check();report=p['report'];p['before']=signature
    p.update(source_environment=env,source_city=city)
    if p['blocked']:
        try:observed(scene,env,city,report)
        except ValueError as exc:report['reasons'].append(str(exc))
        return p
    old_plan=load_environment_plan(scene);allowed={'road:'+rid for rid in report.get('affected_road_ids',report.get('road_ids',[report['road_id']]))};gid=root(env.data,report['after']['ground_id'])
    receipts={'link:'+r['ground_id'] for r in report.get('link_evidence_changes',[])}
    allowed.update(receipts)
    def removal_dependencies():
        if not report.get('removed_road_ids'):return
        import bpy
        def refers(value,obj):
            if isinstance(value,bpy.types.ID):return value==obj
            if hasattr(value,'items'):return any(refers(v,obj) for _,v in value.items())
            if isinstance(value,(list,tuple)):return any(refers(v,obj) for v in value)
            return False
        labels={'road:'+rid for rid in report['removed_road_ids']}
        ids={e.component_id for e in old_plan.components if e.component['semantic'] in labels}
        for obj in EnvironmentAdapter(scene).objects(env.building_id):
            if obj.get('bc_environment_component') not in ids:continue
            extra=set(obj.keys())-{'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
            if extra:raise ValueError('연결 도로의 사용자 속성을 먼저 보존하세요: '+str(obj.get('bc_environment_component'))+' / '+', '.join(sorted(extra)))
            if set(obj.users_collection)!={scene.collection}:raise ValueError('연결 도로의 사용자 컬렉션 연결을 먼저 보존하세요: '+str(obj.get('bc_environment_component')))
            if refers(dict(scene.items()),obj) or refers(dict(scene.collection.items()),obj):raise ValueError('장면·컬렉션의 사용자 데이터가 연결 도로를 참조합니다: '+str(obj.get('bc_environment_component')))
            users=bpy.data.user_map(subset={obj}).get(obj,set())
            if users-{scene,scene.collection}:raise ValueError('다른 Blender 자원이 연결 도로를 참조합니다. 자동 해제하지 않습니다: '+str(obj.get('bc_environment_component')))
    if report.get('junction_id'):allowed.update('junction:'+key for key in report.get('junction_ids',[report['junction_id']]))
    allowed.update('crossing:'+x['junction_id']+':'+x['crossing_id'] for x in report.get('crossing_changes',[]) if x['after'] is not None)
    try:
        # Exact existing parent/paint geometry and rigid transforms are checked
        # before replacement, including edits below legacy rounded signatures.
        crossing_contacts(scene,env,old_plan)
        pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-road-plan')
        def prepare_plan():
            plan,planner=prepare_environment(p['environment'],env,old_plan)
            return plan,PreparedEnvironment.capture(env,p['environment'],old_plan,plan,planner)
        try:
            future=pool.submit(prepare_plan)
            while not future.done():check();yield 'WAIT'
            check();plan,preparation=future.result()
        finally:pool.shutdown(wait=False,cancel_futures=True)
        changed=[];ground=[]
        for e in plan.components:
            old=old_plan.component_index.get(e.component_id);semantic=e.component['semantic']
            if old and old.payload['geometry']==e.payload['geometry']:continue
            if semantic in receipts:
                if old is None or {k:v for k,v in old.payload['geometry'].items() if k!='surface_evidence'}!={k:v for k,v in e.payload['geometry'].items() if k!='surface_evidence'}:raise ValueError('기존 지면 연결의 대상·형상은 자동 변경하지 않습니다: '+semantic)
            if semantic not in allowed and not (semantic.startswith('terrain:'+gid+':') or semantic=='mesh:'+gid):raise ValueError('기존 필지·대지·식생 등의 형상이 달라집니다. 자동 변경하지 않습니다: '+semantic)
            changed.append(e.component_id)
            if semantic not in allowed:ground.append({'component_id':e.component_id,'semantic':semantic,'vertices':len(e.geometry_value('vertices') or [])})
        removed=set(old_plan.component_index)-set(plan.component_index)
        allowed_removed={'road:'+rid for rid in report.get('removed_road_ids',[])}
        if any(old_plan.component_index[cid].component['semantic'] not in allowed_removed for cid in removed):raise ValueError('기존 환경 항목이 제거됩니다. 도로 편집을 차단합니다.')
        removal_dependencies();report['removed_components']=sorted(removed)
        report['ground_changes']=ground;report['changed_components']=changed
        if report.get('connection_id') and ground:raise ValueError('마을 간 연결은 기존 공유 지면을 자동 변형하지 않습니다. 먼저 지정 지면을 명시적으로 편집하세요: '+gid)
        protected={e.component_id for e in old_plan.components if e.component['semantic'] in allowed}
        observed(scene,env,city,report,set(changed)|protected)
        old_surface=planned_surface(scene,env,old_plan,gid);new_surface=planned_surface(scene,p['environment'],plan,gid)
        check();before_support={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}
        yield from support_steps(env,p['environment'],report,old_surface,new_surface,gid,check)
        # Fresh native validation after the worker yield, including actual user
        # edits/locks, is mandatory; an immutable worker result is no exemption.
        observed(scene,env,city,report,set(changed)|protected)
        if before_support!={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}:raise ValueError('도로 계산 중 실제 환경·사용자 속성이 달라졌습니다.')
        from building_creator.blender.facility_runtime import contacts as facility_contacts
        facility_contacts(scene,p['environment'],plan,planned=True)
        crossing_contacts(scene,p['environment'],plan,planned=True)
        if report.get('connection_id'):connection_contacts(scene,p['environment'],plan,report,planned=True)
        from building_creator.blender.ground_sources import validate_links
        from building_creator.core.ground_surface import definition
        from building_creator.blender.ground_sources import surface
        evidence=surface(scene,p['environment'],gid,plan=plan)[1] if p['environment'].data['grounds'][gid]['kind']=='EXTERNAL' else definition(p['environment'],gid)
        validate_links(scene,p['environment'],plan=plan,proposed={gid:(new_surface,evidence)})
    except ValueError as exc:report['reasons'].append(str(exc));p['blocked']=True;return p
    native={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    managed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached'}
    def guards():return {o.as_pointer():(value(dict(o.items())),tuple(map(tuple,o.matrix_world))) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    initial=guards()
    def validate():
        if raw(scene)!=signature or input_reader(scene)!=settings:raise ValueError('도로 미리보기 이후 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
        observed(scene,env,city,report,set(changed)|protected)
        removal_dependencies()
        if guards()!=initial or native!={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}:raise ValueError('도로 미리보기 이후 실제 환경·사용자 속성이 달라졌습니다.')
        crossing_contacts(scene,env,old_plan)
        crossing_contacts(scene,p['environment'],plan,planned=True)
    def after_apply_steps(adapter):
        from array import array
        from mathutils import Matrix,Euler,Vector
        if raw(scene)!=signature:raise ValueError('도로 적용 중 문서가 변경됐습니다.')
        removal_dependencies()
        for e in adapter.ground_plan.components:
            if e.geometry_value('kind') in ('ENV_GROUND_LINK','ENV_EXTERNAL'):continue
            objects=[o for o in adapter.objects(env.building_id) if o.get('bc_environment_component')==e.component_id and o not in adapter.pending_delete]
            if len(objects)!=1:raise ValueError('환경 결과 오브젝트가 누락·중복됐습니다: '+e.component_id)
            obj=objects[0]
            if e.component_id not in changed:
                if obj.as_pointer() in native and facts(obj)!=native[obj.as_pointer()]:raise ValueError('범위 밖의 기존 환경이 변경됐습니다: '+e.component_id)
                continue
            g=e.payload['geometry'];values=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',values)
            expected=array('f',[v for row in g['vertices'] for v in row]);frame=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
            if values.tobytes()!=expected.tobytes() or [list(f.vertices) for f in obj.data.polygons]!=g['faces'] or [f.material_index for f in obj.data.polygons]!=g.get('face_materials',[0]*len(g['faces'])) or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)) or obj.get('bc_environment_plan_hash')!=e.hash:raise ValueError('실제 도로·지면·횡단보도 결과가 계획과 다릅니다: '+e.component_id)
        for obj in adapter.objects(env.building_id):
            if obj in adapter.pending_delete or obj.as_pointer() not in initial:continue
            previous=initial[obj.as_pointer()][0];now=value(dict(obj.items()))
            if {k:v for k,v in previous.items() if k not in managed}!={k:v for k,v in now.items() if k not in managed}:raise ValueError('도로 공동 편집 중 기존 사용자 속성·부착물이 달라졌습니다.')
        from building_creator.blender.ground_sources import surface
        # Values just verified against the desired plan have not yet received
        # their final realized signature. Accept only these exact fresh facts;
        # the adapter still publishes and reconciles every native result.
        accepted={o['bc_environment_component']:digest(facts(o)) for o in adapter.touched if o.get('bc_environment_component') in changed}
        actual=surface(scene,p['environment'],gid,plan=adapter.ground_plan,accepted=accepted)[0]
        stamp={o.as_pointer():facts(o) for o in adapter.objects(env.building_id) if o not in adapter.pending_delete}
        yield from support_steps(env,p['environment'],report,old_surface,actual,gid,check)
        if stamp!={o.as_pointer():facts(o) for o in adapter.objects(env.building_id) if o not in adapter.pending_delete}:raise ValueError('도로 결과 검증 중 실제 환경·사용자 속성이 달라졌습니다.')
        crossing_contacts(scene,p['environment'],adapter.ground_plan,accepted=accepted)
        if report.get('connection_id'):connection_contacts(scene,p['environment'],adapter.ground_plan,report,accepted=accepted)
    def after_apply(adapter):return consume(after_apply_steps(adapter))
    validate.after_apply=after_apply;validate.after_apply_steps=after_apply_steps
    p.update(validate=validate,plan=plan,preparation=preparation);check()
    return p
