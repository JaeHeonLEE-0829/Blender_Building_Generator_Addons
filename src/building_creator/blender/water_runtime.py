"""Actual mesh/UV/motion and river-ground postconditions at the boundary."""
from array import array
from building_creator.core.values import digest


def verify_mesh(scene,document,entry,accepted=None,*,ctx=None):
    vkey=(entry.component_id,entry.hash)
    if ctx is not None and vkey in ctx.verified_water:
        return ctx.verified_water[vkey]
    from building_creator.blender.road_crossing_runtime import verified_mesh
    from building_creator.blender.observation import node_signature
    g=entry.payload['geometry']
    obj=verified_mesh(scene,document,entry,accepted,subject='수계',
                      objects_by_cid=ctx.objects_by_cid if ctx else None,
                      verified_cids=ctx.verified_cids if ctx else None)
    if obj.get('bc_water_surface')!=g['water_identity']:raise ValueError('수계 실제 소유 참조가 다릅니다: '+g['water_identity'])
    expected=set(g['uv_maps']);actual={uv.name for uv in obj.data.uv_layers}
    if expected!=actual:raise ValueError('수계의 사용자 UV 추가·삭제를 먼저 보존하세요: '+g['water_identity'])
    for name,values in g['uv_maps'].items():
        uv=obj.data.uv_layers[name];buffer=array('f',[0])*len(uv.data)*2;uv.data.foreach_get('uv',buffer)
        if buffer.tobytes()!=array('f',[v for face in values for p in face for v in p]).tobytes():raise ValueError('수계의 실제 흐름 UV가 계획과 다릅니다: '+g['water_identity'])
    extras=[a.name for a in obj.data.attributes if a.name not in {'position','material_index','sharp_face','sharp_edge',*expected} and not a.name.startswith('.')]
    extras.extend(k for k in obj.data.keys() if k not in ('bc_environment_owned','bc_mesh_layers_contract'))
    if extras or obj.data.shape_keys or obj.data.animation_data:raise ValueError('수계 메시의 사용자 속성·애니메이션을 먼저 보존하세요: '+g['water_identity'])
    if len(obj.modifiers)!=1 or obj.modifiers[0].type!='NODES':raise ValueError('수계 흐름의 실제 수정자 구성이 다릅니다: '+g['water_identity'])
    group=obj.modifiers[0].node_group;key=digest(['environment.water.motion',1,g['water_flow_speed']])
    node_cache=ctx.node_cache if ctx is not None else {}
    if group is None or group.get('bc_water_motion')!=key or group.get('bc_water_motion_fingerprint')!=node_signature(group,node_cache):raise ValueError('수계 흐름의 사용자 노드 수정을 먼저 보존하세요: '+g['water_identity'])
    if ctx is not None:ctx.verified_water[vkey]=obj
    return obj


def contacts(scene,document,plan,*,planned=False,accepted=None,ctx=None):
    if not document.data.get('water_edges'):return
    from building_creator.core.water_surface import layout
    from building_creator.core.environment import bounds_of,intersects,SpatialIndex
    from building_creator.core.ground_surface import barycentric
    from building_creator.core.frames import forward_projection
    from building_creator.core.regions import overlap,cross
    from building_creator.blender.road_crossing_runtime import verified_mesh
    from building_creator.blender.facility_runtime import user_obstacles
    from building_creator.blender.adapters.city import roots
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import envelope
    from mathutils import Vector
    expected=layout(document.data)
    entries={e.component['semantic']:e for e in plan.components if '"water_identity":' in e.canonical_payload and e.geometry_value('water_identity')}
    if set(expected)!=set(entries):raise ValueError('수계 구간·합류부의 실제 계획이 누락·중복됐습니다.')
    soils={};frame_projs={}
    if ctx is not None:
        obstacles=ctx.user_obstacles_with_bounds
        b_items,b_index=ctx.building_envelopes
    else:
        obstacles=[(label,poly,lo,hi,bounds_of(poly)) for label,poly,lo,hi in user_obstacles(scene)]
        bodies={};b_items=[];b_index=SpatialIndex(cell=16.)
        for obj in roots(scene):
            bid=obj['bc_city_design_id']
            if bid not in bodies:bodies[bid]=envelope(load_plan(bid))
            poly=[list(obj.matrix_world@Vector([p[0],p[1],0]))[:2] for p in bodies[bid]]
            box=bounds_of(poly);bi=len(b_items)
            b_items.append((obj['bc_city_placement_id'],poly,box));b_index.insert(bi,box)
    for key,spec in expected.items():
        entry=entries[key];g=entry.payload['geometry'];identity=spec['identity'];frame_id=spec['frame_id']
        frame=document.data['frames'][frame_id]
        proj=frame_projs.get(frame_id)
        if proj is None:proj=forward_projection(frame);frame_projs[frame_id]=proj
        world=[proj(p)[:2] for p in spec['outline']];wbox=bounds_of(world)
        lo=min(v[2] for v in g['vertices'])+frame['origin'][2];hi=max(v[2] for v in g['vertices'])+frame['origin'][2]
        for label,poly,z0,z1,obox in obstacles:
            if z1>=lo and z0<=hi+2.35 and intersects(wbox,obox) and overlap(world,poly)>1e-7:raise ValueError('수계 하상·강변이 실제 사용자 자원과 충돌합니다: '+identity+' / '+label)
        for bi in b_index.query(wbox):
            pid,poly,bbox=b_items[bi]
            if intersects(wbox,bbox) and overlap(world,poly)>1e-7:raise ValueError('수계가 실제 건물 형상과 충돌합니다: '+identity+' / '+pid)
        if planned:continue
        obj=verify_mesh(scene,document,entry,accepted,ctx=ctx);vertices=[list(v.co) for v in obj.data.vertices]
        soil_key=spec['ground_id'],frame_id
        if ctx is not None:
            triangles,index=ctx.terrain_triangles_index(
                spec['ground_id'],frame_id,subject='수계 지면',
                error_message='수계 지면의 실제 삼각형이 퇴화·반전됐습니다: '+identity,
            )
        else:
            if soil_key not in soils:
                triangles=[];index=SpatialIndex(cell=1.)
                for candidate in plan.components:
                    if not candidate.component['semantic'].startswith('terrain:'+spec['ground_id']+':'):continue
                    actual=verified_mesh(scene,document,candidate,accepted,subject='수계 지면');coords=[list(v.co) for v in actual.data.vertices]
                    for face in actual.data.polygons:
                        tri=[coords[i] for i in face.vertices]
                        if len(tri)!=3:raise ValueError('수계 지면의 실제 삼각형이 퇴화·반전됐습니다: '+identity)
                        area2=cross(*tri)
                        if area2==0:continue  # zero-area face: no coverage, no support (see terrain_triangles_index)
                        if area2<0:raise ValueError('수계 지면의 실제 삼각형이 퇴화·반전됐습니다: '+identity)
                        i=len(triangles);triangles.append(tri);index.insert(i,bounds_of(tri))
                soils[soil_key]=triangles,index
            triangles,index=soils[soil_key]
        for i,burial in enumerate(g['water_burial']):
            x,y,z=vertices[i];levels=[]
            for tid in index.query([x-1e-7,y-1e-7,x+1e-7,y+1e-7]):
                tri=triangles[tid];weights=barycentric(x,y,*tri)
                if weights is not None:levels.append(sum(p[2]*w for p,w in zip(tri,weights)))
            if not levels or abs(max(levels)-(z-burial))>.001:raise ValueError('수계의 실제 하상·강변과 지형 접합이1mm를 넘거나 지면이 끊겼습니다: '+identity+' / '+str(i))
        start=g['water_profile_vertices'];count=g['water_profile_faces']
        for face in list(obj.data.polygons)[count:count+len(spec['water_faces'])]:
            if cross(*(vertices[i] for i in face.vertices))<=0:raise ValueError('실제 수면 삼각형이 퇴화·반전됐습니다: '+identity)
        for actual,authored in zip(vertices[start:start+len(spec['water_vertices'])],spec['water_vertices']):
            if abs(actual[2]-authored[2])>.01:raise ValueError('수계 연결부의 실제 수면 오차가1cm를 넘습니다: '+identity)
