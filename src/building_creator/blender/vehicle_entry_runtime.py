"""Actual continuous-footprint support for the derived vehicle-entry apron."""
from building_creator.core.frames import point
from building_creator.core.parcels import root


def safety(scene,document,plan,site_id,site,*,soil,planned=False,accepted=None,obstacles=()):
    from array import array
    from building_creator.core.vehicle_entry import derived
    from building_creator.blender.road_crossing_runtime import verified_mesh
    from building_creator.blender.ground_sources import value_surface,surface
    from building_creator.core.ground_surface import barycentric,clip_halfplane,polygon_area
    from building_creator.core.regions import overlap
    value=derived(document.data,site)
    if value is None:return
    from building_creator.core.access_surface import profile
    sid=site_id
    if document.data['sites'].get(sid)!=site:raise ValueError('명시한 차량 진입 대지 참조가 다릅니다: '+sid)
    # Unknown children of managed meshes are omitted from the generic
    # unmanaged-obstacle query. Refuse their unmapped dependency explicitly;
    # never silently move/rebuild them or infer an attachment identity.
    from building_creator.core.fences import layout
    from building_creator.core.fence_topology import identities
    semantics={'site:'+sid,'road:'+profile(site)['road_id']}
    for fence in document.data.get('fences',{}).values():
        if fence.get('gate',{}).get('gate_id')==profile(site)['gate_id']:semantics.update(identities(fence,layout(document.data,fence)))
    targets={e.component_id:e.component['semantic'] for e in plan.components if e.component['semantic'] in semantics}
    for obj in scene.objects:
        cid=obj.get('bc_environment_component')
        if obj.get('bc_environment_id')!=document.building_id or cid not in targets:continue
        if obj.type!='MESH' or obj.children or obj.parent or obj.constraints or obj.modifiers or obj.animation_data or obj.data.animation_data or obj.data.shape_keys:raise ValueError('선택한 차량 진입 대상의 사용자 부착물·변형 연결을 먼저 보존하세요: '+cid+' / '+targets[cid]+' / '+str([c.name for c in obj.children]))
    frame=document.data['frames'][site['frame_id']];vertices=[];triangles=[];site_tops=[]
    for semantic in ('site:'+sid,'road:'+profile(site)['road_id']):
        matches=[e for e in plan.components if e.component['semantic']==semantic]
        if len(matches)!=1:raise ValueError('차량 진입의 실제 도로/포장 계획이 누락·중복됐습니다: '+semantic)
        e=matches[0];g=e.payload['geometry']
        if planned:
            raw=array('f',[x for p in g['vertices'] for x in p]);current=[list(raw[i:i+3]) for i in range(0,len(raw),3)];faces=g['faces'];indices=g['face_materials']
        else:
            obj=verified_mesh(scene,document,e,accepted,subject='차량 진입 앞치마');current=[list(v.co) for v in obj.data.vertices];faces=[list(f.vertices) for f in obj.data.polygons];indices=[f.material_index for f in obj.data.polygons]
        offset=len(vertices);vertices.extend(current)
        for face,material in zip(faces,indices):
            if g['materials'][material] not in ('asphalt','sidewalk'):continue
            for i in range(1,len(face)-1):
                t=[face[0],face[i],face[i+1]];a,b,c=[current[j] for j in t]
                if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-10:
                    triangles.append([offset+j for j in t])
                    if semantic.startswith('site:'):site_tops.append([a,b,c])
    floors=value_surface(vertices,triangles);bodies=[value['clearance_polygon'],value['straight_clearance_polygon']];paving=value['paving_polygon']
    for body in bodies:floors.covered(body)
    floor_levels=[floors(x,y) for body in bodies for x,y in floors.contact_points(body)]
    if not floor_levels:raise ValueError('연속 회전의 실제 도로/포장 지지면이 없습니다: '+sid)
    # Keep support and volume proof separate. Complete BOX footprint coverage
    # is checked, but tyre articulation/vehicle dynamics is not inferred.
    max_grade=0.
    for triangle in (t for body in bodies for t in floors.support_triangles(body)):
        relevant=False
        for body in bodies:
            piece=[p[:2] for p in triangle]
            for a,b in zip(body,body[1:]+body[:1]):piece=clip_halfplane(piece,a,b)
            relevant|=polygon_area(piece)>1e-12
        if not relevant:continue
        a,b,c=triangle;nz=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);nx=(b[1]-a[1])*(c[2]-a[2])-(b[2]-a[2])*(c[1]-a[1]);ny=(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2])
        if nz<=0:raise ValueError('차량 진입 지지면의 실제 법선이 잘못됐습니다: '+sid)
        grade=(nx*nx+ny*ny)**.5/nz;max_grade=max(max_grade,grade)
        if grade>.08:raise ValueError('실제 차량 진입 지지 삼각형의8% 경사 제한을 벗어납니다: '+sid)
    if planned:
        # Read actual old soil as well: a direct mesh edit cannot be accepted
        # merely because a generated replacement has the expected grade.
        surface(scene,document,root(document.data,site['ground_id']),plan=plan)
    gaps=[]
    for triangle in site_tops:
        # The authority's ideal polygon can be micrometres outside its actual
        # float32 upload. Verify the complete physical top triangles instead;
        # never accept that difference via a larger tolerance or skipped edge.
        world=[point(frame,p) for p in triangle];soil.covered(world);a=world[0];relative=[[p[0]-a[0],p[1]-a[1],p[2]] for p in world]
        for x,y in soil.contact_points(world):
            weights=barycentric(x-a[0],y-a[1],*relative)
            if weights is None:raise ValueError('실제 진입 포장 삼각형의 지면 교점을 재현할 수 없습니다: '+sid)
            level=sum(p[2]*w for p,w in zip(world,weights))-.02;gap=level-soil(x,y);gaps.append(gap)
            if gap<-.011 or gap>.36-.021:raise ValueError('차량 앞치마의 실제 지면 돌출·기초 접지를 유지할 수 없습니다: '+sid)
    world_bodies=[[point(frame,p) for p in body] for body in bodies];low=min(floor_levels)+frame['origin'][2];high=max(floor_levels)+frame['origin'][2]+value['clearance_height']
    for label,poly,z0,z1 in obstacles:
        if z1>=low and z0<=high and any(overlap(world_body,poly)>1e-7 for world_body in world_bodies):raise ValueError('실제 사용자 자원이 연속 차량 회전·상부 여유와 충돌합니다: '+sid+' / '+label)
    return {'site_id':sid,'continuous_BOX_footprint_covered':True,'rear_stop':value['rear_stop'],'stop_margin':value['stop_margin'],'max_grade':max_grade,'floor_min':min(floor_levels),'floor_max':max(floor_levels),'foundation_gap_min':min(gaps),'foundation_gap_max':max(gaps),'scope':'Geometric continuous turn and straight BOX footprint to explicit stop/headroom; tyre articulation/dynamics and downstream turn/loading route remain separate.'}
