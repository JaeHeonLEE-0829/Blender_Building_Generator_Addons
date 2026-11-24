"""Fresh actual support/obstacle checks for explicit industrial service links."""
from building_creator.core.frames import point


def safety(scene,document,plan,*,planned=False,accepted=None):
    from array import array
    from mathutils import Vector
    from building_creator.core.industrial_service import records,bound,overlap_area as overlap
    from building_creator.core.ground_surface import clip_halfplane,polygon_area
    from building_creator.blender.ground_sources import value_surface,surface
    from building_creator.blender.road_crossing_runtime import verified_mesh
    from building_creator.blender.vehicle_entry_runtime import safety as entry_safety
    from building_creator.blender.facility_runtime import user_obstacles
    from building_creator.blender.adapters.city import roots
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import envelope
    from building_creator.core.utility_connections import layout as wires
    from building_creator.core.environment import polygon_distance
    from building_creator.core.fences import rectangle
    found=list(records(document.data));results=[]
    if not found:return results
    from building_creator.blender.facility_runtime import contacts as facility_contacts
    from building_creator.blender.utility_contacts import contacts as wire_contacts
    facility_contacts(scene,document,plan,planned=planned,accepted=accepted)
    wire_contacts(scene,document,plan,planned=planned,accepted=accepted)
    obstacles=user_obstacles(scene)
    buildings=[(obj['bc_city_placement_id'],[list(obj.matrix_world@Vector([*v,0])) for v in envelope(load_plan(obj['bc_city_design_id']))]) for obj in roots(scene)]
    for pid,yard,use,value in found:
        q=bound(document.data,pid,yard,use,value);sid=q['site_id'];site=document.data['sites'][sid];frame=document.data['frames'][site['frame_id']]
        soil=surface(scene,document,site['ground_id'],plan=plan,accepted=accepted)[0]
        # Reuse all existing continuous entry and full physical site-triangle
        # foundation checks, including newly joined exterior paving triangles.
        entry_safety(scene,document,plan,sid,site,soil=soil,planned=planned,accepted=accepted,obstacles=obstacles)
        semantics={'site:'+sid,'yard:'+yard['yard_id']};entries=[e for e in plan.components if e.component['semantic'] in semantics]
        if len(entries)!=2:raise ValueError('서비스 연결의 명시 대지·마당 계획이 누락·중복됐습니다: '+sid+' / '+yard['yard_id'])
        vertices=[];triangles=[]
        for e in entries:
            matches=[o for o in scene.objects if o.get('bc_environment_id')==document.building_id and o.get('bc_environment_component')==e.component_id]
            if len(matches)!=1:raise ValueError('서비스 연결의 기존 실현 대상이 누락·중복됐습니다: '+e.component_id)
            obj=matches[0]
            if obj.type!='MESH' or obj.parent or obj.children or obj.constraints or obj.modifiers or obj.animation_data or obj.data.animation_data or obj.data.shape_keys:raise ValueError('서비스 연결 대상의 사용자 부착물·변형을 먼저 보존하세요: '+e.component_id)
            g=e.payload['geometry']
            if planned:
                coords=array('f',[v for p in g['vertices'] for v in p]);points=[list(coords[i:i+3]) for i in range(0,len(coords),3)];faces=g['faces'];indices=g['face_materials']
            else:
                obj=verified_mesh(scene,document,e,accepted,subject='서비스 연결 포장');points=[list(v.co) for v in obj.data.vertices];faces=[list(f.vertices) for f in obj.data.polygons];indices=[f.material_index for f in obj.data.polygons]
            start=len(vertices);vertices.extend(points)
            for f,index in zip(faces,indices):
                if g['materials'][index] not in ('sidewalk','retaining','rock'):continue
                for i in range(1,len(f)-1):
                    t=[f[0],f[i],f[i+1]];a,b,c=[points[k] for k in t]
                    if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-10:triangles.append([start+k for k in t])
        floor=value_surface(vertices,triangles);max_grade=0.;levels=[]
        for segment in q['segments']:
            poly=segment['clearance_polygon'];floor.covered(poly);samples=floor.contact_points(poly);levels.extend(floor(x,y) for x,y in samples)
            for t in floor.support_triangles(poly):
                piece=[v[:2] for v in t]
                for a,b in zip(poly,poly[1:]+poly[:1]):piece=clip_halfplane(piece,a,b)
                if polygon_area(piece)<=1e-12:continue
                a,b,c=t;nz=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);nx=(b[1]-a[1])*(c[2]-a[2])-(b[2]-a[2])*(c[1]-a[1]);ny=(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2]);grade=(nx*nx+ny*ny)**.5/nz;max_grade=max(max_grade,grade)
                if grade>.08:raise ValueError('실제 서비스 연결 지지 삼각형이8% 종단/횡단 경사를 벗어납니다: '+sid+' / '+segment['role'])
            world=[point(frame,p) for p in poly];low=min(floor(x,y) for x,y in samples)+frame['origin'][2];high=max(floor(x,y) for x,y in samples)+frame['origin'][2]+q['asset']['clearance'][0]['dimensions'][2]
            for label,body,z0,z1 in obstacles:
                if z1>=low and z0<=high and overlap(world,body)>1e-7:raise ValueError('실제 사용자 자원이 서비스 연결의 차량/상부 여유와 충돌합니다: '+label+' / '+segment['role'])
            for placement,body in buildings:
                if overlap(world,body)>1e-7:raise ValueError('실제 건물·부품 여유가 서비스 동선을 막습니다: '+placement+' / '+segment['role'])
            for span_id,span in document.data.get('utility_spans',{}).items():
                for curve in wires(document.data,span):
                    ps=[point(curve['frame'],p) for p in curve['points']];radius=curve['asset']['radius']
                    for a,b in zip(ps,ps[1:]):
                        if max(a[2],b[2])+radius<low or min(a[2],b[2])-radius>high:continue
                        hit=overlap(world,rectangle(a,b,radius))>1e-7 if __import__('math').dist(a[:2],b[:2])>1e-8 else polygon_distance(*a[:2],world)<=radius
                        if hit:raise ValueError('실제 전선이 서비스 연결의4m 상부 여유와 충돌합니다: '+span_id+' / '+curve['wire_id'])
        results.append({'yard_id':yard['yard_id'],'site_id':sid,'continuous_BOX_and_G1_route':not bool(q.get('gear_stops')),'continuous_BODY_pose_with_explicit_gear_stops':True,'gear_stops':q.get('gear_stops',[]),'segments':len(q['segments']),'max_grade':max_grade,'floor_min':min(levels),'floor_max':max(levels),'route':q,'floor':floor})
    return results
