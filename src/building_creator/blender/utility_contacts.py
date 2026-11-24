"""Actual conductor clearance, evaluated in the current private/user scene.

No object/resource is created. Evaluated temporary meshes are always released.
Geometry and instance transforms are read once per synchronous check only.
"""
import math
from array import array
from mathutils import Vector,Matrix,Euler
from mathutils.bvhtree import BVHTree
from building_creator.core.utility_connections import layout,bounds,box_distance_squared
from building_creator.core.utility_clearance import queries,line_height,clipped_points,segment_triangle_distance,outside_joints,closed_oriented,volume_contains
from building_creator.core.parcels import root
from building_creator.blender.adapters.environment import load_environment_plan

def transform(g):
    f=g.get('frame',{'origin':[0,0,0],'yaw':0})
    return Matrix.Translation(Vector(f['origin']))@Euler((0,0,f['yaw']),'XYZ').to_matrix().to_4x4()

def verify_existing(obj,g):
    from building_creator.blender.environment_curves import verify
    from building_creator.blender.adapters.execution import material_fingerprint
    from building_creator.core.values import digest
    if g.get('blockout'):raise ValueError('전선 블록아웃은 값/GPU 미리보기로 사용하고 실제 확정은 원본 계획을 사용하세요: '+g['wire_id'])
    expected=digest(['environment.living',1,'facility_dark',g['expression']])
    if (len(obj.data.materials)!=1 or not obj.data.materials[0] or obj.data.materials[0].get('bc_material_key')!=expected or obj.data.materials[0].get('bc_material_fingerprint')!=material_fingerprint(obj.data.materials[0])):raise ValueError('전선의 실제 재질 사용자 편집을 먼저 보존하세요: '+g['wire_id'])
    verify(obj,g,list(obj.data.materials))

def static_world(obj):
    # Disabled viewport objects do not necessarily receive depsgraph transform
    # updates. matrix_basis reads the current authored transforms; never tag or
    # temporarily unhide somebody else's object to evaluate it.
    if obj.constraints or obj.animation_data or obj.rigid_body or (obj.parent and obj.parent_type!='OBJECT'):
        raise ValueError('숨긴 형상의 부모·제약·애니메이션 변환을 평가할 수 없습니다. 표시/평가를 켜세요: '+obj.name)
    basis=obj.matrix_basis.copy()
    return static_world(obj.parent)@obj.matrix_parent_inverse@basis if obj.parent else basis

def physical_objects(scene,graph):
    """Viewport evaluation is not the complete set of render obstacles.

    Read static missing meshes from current RNA. A render-only procedural
    result cannot be inferred from its unevaluated bounding box: require the
    user to make it evaluable instead of silently declaring it clear.
    """
    members={o.as_pointer() for o in scene.objects};seen=set()
    for item in graph.object_instances:
        if not item.show_self:continue
        obj=item.object.original
        if not item.is_instance:
            if obj.as_pointer() not in members:continue
            seen.add(obj.as_pointer())
        if any(m.show_render and not m.show_viewport for m in obj.modifiers):
            raise ValueError('렌더 전용 모디파이어의 전선 통과 여유를 평가할 수 없습니다. 뷰포트 평가를 켜고 다시 확인하세요: '+obj.name)
        yield item.object,obj,item.matrix_world.copy() if item.is_instance else obj.matrix_world.copy()
    for obj in scene.objects:
        if obj.as_pointer() in seen or obj.hide_render:continue
        collection_instance=obj.instance_type=='COLLECTION' and obj.instance_collection
        if obj.type in ('LIGHT','CAMERA','ARMATURE') or (obj.type=='EMPTY' and not collection_instance):continue
        if collection_instance or obj.type!='MESH' or obj.modifiers or obj.animation_data or obj.data.animation_data or obj.data.shape_keys:
            raise ValueError('렌더에는 표시되지만 현재 뷰포트에서 평가할 수 없는 형상입니다. 전선 통과 여유 확인을 위해 표시/평가를 켜세요: '+obj.name)
        yield None,obj,static_world(obj)

def contacts(scene,document,plan,*,planned=False,planned_components=(),planned_instances=(),instances_only=False,planned_ground_ids=(),accepted=None,ctx=None):
    spans=document.data.get('utility_spans',{})
    if not spans:return
    import numpy as np
    from building_creator.blender.ground_sources import surface
    from building_creator.blender.road_crossing_runtime import verified_mesh
    from building_creator.core.utility_connections import validate,validate_world_curves
    from building_creator.core.environment import SpatialIndex
    validate(document)
    if ctx is not None:
        adapter_objects=ctx.objects_by_cid
        by_semantic=ctx.plan_by_semantic
        verified_cids=ctx.verified_cids
    else:
        adapter_objects={}
        for o in scene.objects:
            if o.get('bc_environment_id')==document.building_id:adapter_objects.setdefault(o.get('bc_environment_component'),[]).append(o)
        by_semantic={}
        for e in plan.components:
            by_semantic.setdefault(e.component['semantic'],[]).append(e)
        verified_cids=set()
    targets=[];grounds={}
    for sid,v in sorted(spans.items()):
        for c in layout(document.data,v):
            entries=by_semantic.get('wire:'+c['wire_id'],())
            if len(entries)!=1:raise ValueError('전선 Curve 계획의 누락·중복입니다: '+sid+' / '+c['wire_id'])
            entry=entries[0];g=entry.payload['geometry'];matrix=transform(g)
            if planned:points=[list(matrix@Vector(p)) for p in g['points']]
            else:
                matches=adapter_objects.get(entry.component_id,[])
                if len(matches)!=1:raise ValueError('실제 전선 Curve가 누락·중복됐습니다: '+sid+' / '+c['wire_id'])
                obj=matches[0];verify_existing(obj,g);points=[list(obj.matrix_world@Vector(p.co[:3])) for p in obj.data.splines[0].points]
            radius=array('f',[g['radius']])[0];regions=queries(points,radius);gid=root(document.data,c['ground_id'])
            if gid not in grounds:
                if planned and gid in planned_ground_ids:
                    from building_creator.blender.road_runtime import planned_surface
                    grounds[gid]=planned_surface(scene,document,plan,gid)
                else:grounds[gid]=surface(scene,document,gid,plan=plan,accepted=accepted,ctx=ctx)[0]
            sampler=grounds[gid]
            for region in regions:
                sampler.covered(region['polygon'])
                # These extrema include all triangle edges and narrow peaks;
                # no fixed coarser sample spacing can hide an obstacle.
                for p in clipped_points(region['polygon'],sampler.support_triangles(region['polygon'])):
                    if line_height(region,p)-radius-p[2]<v['clearance']['ground']:raise ValueError('실제 지면 위 전선 통과 여유가 부족합니다: '+sid+' / '+c['wire_id']+' / '+gid)
            targets.append({**c,'span_id':sid,'points':points,'radius':radius,'regions':regions,'bounds':bounds(points),'clearance':v['clearance']})
        for fid in (v['source_facility_id'],v['target_facility_id']):
            entries=by_semantic.get('facility:'+fid,())
            if len(entries)!=1:raise ValueError('전신주 실제 계획이 누락·중복됐습니다: '+fid)
            # Pole bodies are fixed and never part of this wire edit.
            entry=entries[0]
            if not (planned and entry.component_id in planned_components and not adapter_objects.get(entry.component_id)):
                verified_mesh(scene,document,entry,accepted,subject='전신주',objects_by_cid=adapter_objects,verified_cids=verified_cids)
    validate_world_curves(targets)
    wire_index=SpatialIndex(cell=16.)
    for ti,c in enumerate(targets):
        cb=c['bounds'];pad=c['radius']+.25+1e-6
        wire_index.insert(ti,(cb[0][0]-pad,cb[0][1]-pad,cb[1][0]+pad,cb[1][1]+pad))
    # Geometry Nodes plant instances are present in this real evaluated graph.
    # Membership/instance behavior was checked against388 actual frozen plants.
    graph=scene.view_layers[0].depsgraph;old=load_environment_plan(scene);entries={**(old.component_index if old else {}),**plan.component_index};geometry_cache={};local_bounds_cache={}
    candidates=[];host_semantics={'facility:'+c[k] for c in targets for k in ('source_facility_id','target_facility_id')}
    for evaluated,obj,matrix in (() if instances_only else physical_objects(scene,graph)):
        if obj.type in ('LIGHT','CAMERA','EMPTY','ARMATURE'):continue
        entry=entries.get(obj.get('bc_environment_component')) if obj.get('bc_environment_id')==document.building_id else None;semantic=entry.component['semantic'] if entry else ''
        if semantic.startswith(('wire:','scatter:','region:','parcel:')):continue
        if entry:
            raw_payload=entry.canonical_payload
            if ('"kind":"ENV_EXTERNAL"' in raw_payload or '"kind":"ENV_GROUND_LINK"' in raw_payload or '"kind":"ENV_LIGHT"' in raw_payload) and entry.geometry_value('kind') in ('ENV_EXTERNAL','ENV_GROUND_LINK','ENV_LIGHT'):continue
        direct=(obj.type=='MESH' and not obj.modifiers and not obj.animation_data and not obj.data.animation_data and not obj.data.shape_keys)
        key=('raw',obj.data.as_pointer()) if direct else ('evaluated',evaluated.as_pointer())
        if direct:
            if key not in local_bounds_cache:
                # Untagged prototype/direct vertex edits can precede depsgraph
                # evaluation. Read exact current RNA coordinates and derive the
                # 8 local AABB corners; defer triangulation until broadphase hit.
                mesh=obj.data;n_verts=len(mesh.vertices)
                if n_verts==0:local_bounds_cache[key]=()
                else:
                    arr=np.empty(n_verts*3,dtype=np.float32)
                    mesh.vertices.foreach_get('co',arr)
                    pts=arr.reshape((n_verts,3))
                    lo=pts.min(axis=0);hi=pts.max(axis=0)
                    x0,y0,z0=float(lo[0]),float(lo[1]),float(lo[2])
                    x1,y1,z1=float(hi[0]),float(hi[1]),float(hi[2])
                    local_bounds_cache[key]=(
                        (x0,y0,z0),(x1,y0,z0),(x0,y1,z0),(x1,y1,z0),
                        (x0,y0,z1),(x1,y0,z1),(x0,y1,z1),(x1,y1,z1),
                    )
            corners=local_bounds_cache[key]
        else:corners=evaluated.bound_box
        if not len(corners):continue
        box=bounds([list(matrix@Vector(v)) for v in corners]);is_road=semantic.startswith(('road:','junction:'));is_ground=semantic.startswith(('terrain:','mesh:'))
        candidates.append((0 if is_road or is_ground else 2 if semantic in host_semantics else 1,evaluated,obj,entry,semantic,matrix,box,is_road,is_ground,key))
    for cid in planned_components:
        entry=plan.component_index.get(cid)
        if not entry or entry.geometry_value('kind')=='ENV_LIGHT':continue
        g=entry.payload['geometry'];semantic=entry.component['semantic']
        is_road=semantic.startswith(('road:','junction:'))
        if g.get('kind')!='ENV_MESH' or not (is_road or (semantic.startswith('facility:') and g.get('living_kind'))):raise ValueError('전선과의 미리보기 통과 여유를 확인할 수 없는 변경 형상입니다: '+cid)
        # Fixed living assets are convex planar primitive faces. Float32 is
        # identical to the native mesh upload; both quad diagonals conservatively
        # cover any native triangulation after rounding. No preview ID/mesh is
        # allocated and actual post-flush geometry remains separately mandatory.
        vertices=[list(Vector(v)) for v in g['vertices']];faces=[]
        for face in g['faces']:
            if len(face)==4:faces.extend([[face[0],face[1],face[2]],[face[0],face[2],face[3]],[face[0],face[1],face[3]],[face[1],face[2],face[3]]])
            elif len(face)==3:faces.append(list(face))
            elif is_road:
                # Road end caps are often concave n-gons. Blender tessellates
                # their true outline; a fan could invent or omit coverage.
                from mathutils.geometry import tessellate_polygon
                polygon=[Vector(vertices[i]) for i in face]
                indices={tuple(vertices[i]):i for i in face}
                if len(indices)!=len(face):raise ValueError('도로 계획 면의 중복 점을 검사할 수 없습니다: '+cid)
                normal=(polygon[1]-polygon[0]).cross(polygon[2]-polygon[0])
                if normal.length>1e-10 and any(abs(normal.normalized().dot(v-polygon[0]))>1e-5 for v in polygon[3:]):raise ValueError('평면이 아닌 도로 계획 면의 전선 여유를 검사할 수 없습니다: '+cid)
                # Blender 5.2 can return polygon-local integer indices; older
                # builds can return the input vectors. Preserve both forms.
                faces.extend([[face[v] if isinstance(v,int) else indices[tuple(v)] for v in tri] for tri in tessellate_polygon([polygon])])
            else:faces.extend([[face[0],face[i],face[i+1]] for i in range(1,len(face)-1)])
        matrix=transform(g);key=('planned-component',cid);geometry_cache[key]=[vertices,faces,None];box=bounds([list(matrix@Vector(v)) for v in vertices]);candidates.append((0 if is_road else 1,None,None,entry,semantic,matrix,box,is_road,False,key))
    for item in planned_instances:
        semantic=item.get('label','vegetation:'+item['id']);matrix=item['matrix'];vertices=item['vertices'];faces=item['faces']
        if not vertices or not faces:continue
        key=('planned-vegetation',item['id']);geometry_cache[key]=[vertices,faces,None]
        box=bounds([list(matrix@Vector(v)) for v in vertices])
        candidates.append((1,None,None,None,semantic,matrix,box,False,False,key))
    # Validate terrain/roads, then unrelated physical objects, then explicitly
    # connected terminal hardware. No object is omitted by this stage order.
    for _,evaluated,obj,entry,semantic,matrix,box,is_road,is_ground,key in sorted(candidates,key=lambda v:v[0]):
        possible=[]
        for ti in wire_index.query((box[0][0],box[0][1],box[1][0],box[1][1])):
            c=targets[ti]
            if is_road or is_ground:
                if any(box[1][k]<c['bounds'][0][k]-c['radius'] or box[0][k]>c['bounds'][1][k]+c['radius'] for k in (0,1)):continue
                minimum=c['clearance']['road' if is_road else 'ground']
                if c['bounds'][0][2]-c['radius']-box[1][2]>=minimum:continue
                possible.append(c);continue
            host=semantic in ('facility:'+c['source_facility_id'],'facility:'+c['target_facility_id']);minimum=c['radius']+(0 if host else .25)
            if box_distance_squared(box,c['bounds'])<minimum*minimum:possible.append(c)
        if not possible:continue
        label=semantic or ('사용자/평가 인스턴스 '+obj.name)
        if obj is not None and obj.type not in ('MESH','CURVE','SURFACE','FONT','META'):raise ValueError('전선 근처의 실제 형상/통과 여유를 안전하게 확인할 수 없는 자원입니다. 자동 제거하지 않습니다: '+label)
        if key not in geometry_cache:
            if key[0]=='raw':
                mesh=obj.data;mesh.calc_loop_triangles()
                geometry_cache[key]=[[list(v.co) for v in mesh.vertices],[list(t.vertices) for t in mesh.loop_triangles],None]
            else:
                mesh=None
                try:
                    mesh=evaluated.to_mesh(preserve_all_data_layers=False,depsgraph=graph)
                    if mesh is None:raise ValueError('평가 메시가 없습니다: '+label)
                    mesh.calc_loop_triangles();vertices=[list(v.co) for v in mesh.vertices];faces=[list(t.vertices) for t in mesh.loop_triangles];geometry_cache[key]=[vertices,faces,None]
                finally:
                    if mesh is not None:evaluated.to_mesh_clear()
        entry_geom=geometry_cache[key]
        vertices,faces=entry_geom[0],entry_geom[1]
        if not faces:continue
        world=[list(matrix@Vector(v)) for v in vertices];triangles=[[world[i] for i in face] for face in faces]
        if is_road or is_ground:
            if entry and not (planned and entry.component_id in planned_components and not adapter_objects.get(entry.component_id)):
                verified_mesh(scene,document,entry,accepted,subject='전선 아래 도로·지면',objects_by_cid=adapter_objects,verified_cids=verified_cids)
            upward=[t for t in triangles if (t[1][0]-t[0][0])*(t[2][1]-t[0][1])-(t[1][1]-t[0][1])*(t[2][0]-t[0][0])>1e-12]
            for c in possible:
                minimum=c['clearance']['road' if is_road else 'ground']
                for region in c['regions']:
                    for p in clipped_points(region['polygon'],upward):
                        if line_height(region,p)-c['radius']-p[2]<minimum:raise ValueError('실제 도로/지면 위 전선 높이 여유가 부족합니다: '+c['span_id']+' / '+c['wire_id']+' / '+label)
            continue
        tree=BVHTree.FromPolygons(world,faces,all_triangles=True)
        closed=entry_geom[2]
        if closed is None:
            closed=closed_oriented(faces)
            entry_geom[2]=closed
        for c in possible:
            joins=[]
            if semantic=='facility:'+c['source_facility_id']:joins.append(c['points'][0])
            if semantic=='facility:'+c['target_facility_id']:joins.append(c['points'][-1])
            if closed and not joins and any(volume_contains(p,triangles) for p in (c['points'][0],c['points'][-1])):raise ValueError('전선이 실제 닫힌 건물·사용자 메시 내부에 있어 통과 여유 충돌입니다: '+c['span_id']+' / '+c['wire_id']+' / '+label)
            clearance=c['radius']+(0 if joins else .25)
            for a,b in zip(c['points'],c['points'][1:]):
                for start,end in outside_joints(a,b,joins):
                    center=Vector([(start[k]+end[k])/2 for k in range(3)]);radius=math.dist(start,end)/2+clearance
                    for _,_,index,_ in tree.find_nearest_range(center,radius):
                        if segment_triangle_distance(start,end,*triangles[index])<clearance:raise ValueError('전선의 실제 건물·식생·담장·전신주/사용자 자원 통과 여유 충돌입니다. 자동 이동·삭제하지 않습니다: '+c['span_id']+' / '+c['wire_id']+' / '+label)
