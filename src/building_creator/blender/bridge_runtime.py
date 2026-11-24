"""Actual native bridge mesh, foundation and unrelated-resource validation."""
from building_creator.core.bridges import shape
from building_creator.core.environment import bounds_of,intersects
from building_creator.core.regions import overlap,cross
from building_creator.core.frames import point
from building_creator.core.ground_surface import uncovered_area,contact_points,mesh_height,clip_halfplane,polygon_area


def contacts(scene,document,plan,*,planned=False,accepted=None):
    if not document.data.get('bridges'):return
    from building_creator.blender.road_crossing_runtime import verified_mesh
    from building_creator.blender.facility_runtime import user_obstacles
    from building_creator.blender.adapters.city import roots
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import envelope
    from mathutils import Vector
    obstacles=user_obstacles(scene);soils={}
    for bid,b in sorted(document.data['bridges'].items()):
        spec=shape(b);frame=document.data['frames'][b['frame_id']];areas=[[point(frame,p)[:2] for p in poly] for poly in [spec['footprint']]+[p['polygon'] for p in spec['supports']]];lo=min(f['bottom'] for f in b['foundations'].values())+frame['origin'][2];hi=max(p[2] for p in spec['path'])+b['rail_height']+.15+frame['origin'][2]
        for label,poly,z0,z1 in obstacles:
            if z1>=lo and z0<=hi and any(overlap(area,poly)>1e-8 for area in areas):raise ValueError('교량·진입·기초가 실제 사용자 자원과 충돌합니다: '+bid+' / '+label)
        for obj in roots(scene):
            poly=[list(obj.matrix_world@Vector([p[0],p[1],0]))[:2] for p in envelope(load_plan(obj['bc_city_design_id']))]
            if any(overlap(area,poly)>1e-8 for area in areas):raise ValueError('교량·진입·기초가 실제 건물 형상과 충돌합니다: '+bid+' / '+obj['bc_city_placement_id'])
        entries={e.geometry_value('bridge_part_id'):e for e in plan.components if e.geometry_value('bridge_id')==bid}
        if set(entries)!=set(spec['part_ids']):raise ValueError('교량 실제 부품 계획이 누락·중복됐습니다: '+bid)
        if planned:continue
        native={pid:verified_mesh(scene,document,e,accepted,subject='교량 부품') for pid,e in entries.items()}
        soil_key=b['ground_id'],b['frame_id']
        if soil_key not in soils:
            triangles=[]
            for entry in plan.components:
                if not entry.component['semantic'].startswith('terrain:'+b['ground_id']+':'):continue
                obj=verified_mesh(scene,document,entry,accepted,subject='교량 지면');vertices=[list(v.co) for v in obj.data.vertices]
                for face in obj.data.polygons:
                    tri=[vertices[i] for i in face.vertices]
                    if len(tri)!=3 or cross(*tri)<=0:raise ValueError('교량 지면 삼각형이 퇴화·반전됐습니다: '+bid)
                    triangles.append(tri)
            soils[soil_key]=triangles
        triangles=soils[soil_key]
        for part in spec['supports']:
            near=[t for t in triangles if intersects(bounds_of(part['polygon']),bounds_of(t))]
            if uncovered_area(part['polygon'],near)>1e-7:raise ValueError('실제 교량 기초 아래 지면이 끊겼습니다: '+part['part_id'])
            mesh={'vertices':[p for t in near for p in t],'triangles':[[3*i,3*i+1,3*i+2] for i in range(len(near))]};low=min(mesh_height(mesh,*p) for p in contact_points(part['polygon'],near));obj=native[part['part_id']];bottom=min(v.co.z for v in obj.data.vertices)
            if bottom+.2>low+.001:raise ValueError('실제 교량 기초가 노출되거나20cm 매입을 유지하지 못합니다: '+part['part_id'])
            if abs(bottom-b['foundations'][part['part_id']]['bottom'])>.001:raise ValueError('실제 교량 기초 높이가 저장된 결정과1mm 이상 다릅니다: '+part['part_id'])
        deck=native[spec['part_ids'][0]];g=entries[spec['part_ids'][0]].payload['geometry'];under=b['deck_height']-b['deck_thickness']
        if b['kind']=='ROAD':
            import math
            from building_creator.core.bridges import port_profile
            profile=port_profile(b)
            for p,ref in zip(b['points'],b['road_endpoints']):
                e=next((e for e in plan.components if e.component['semantic']=='road:'+ref['road_id']),None)
                if e is None:raise ValueError('교량에 연결한 실제 도로 계획이 없습니다: '+ref['road_id'])
                road=verified_mesh(scene,document,e,accepted,subject='교량 진입 도로')
                for offset,height in profile:
                    target=[p[0]+spec['normal'][0]*offset,p[1]+spec['normal'][1]*offset,p[2]+height]
                    if any(not any(math.dist(target,v.co)<=.001 for v in obj.data.vertices) for obj in (road,deck)):raise ValueError('실제 도로교의 차도·보도 접합이1mm 이내로 이어지지 않습니다: '+bid+' / '+ref['road_id'])
        # Verify native underside vertices at both interior span sections.
        for vertex,expected in zip(deck.data.vertices,g['vertices']):
            if abs(expected[2]-under)<1e-9 and abs(vertex.co.z-under)>.001:raise ValueError('교량 실제 상판 하부 높이가1mm 이상 다릅니다: '+bid)
        for entry in plan.components:
            if entry.geometry_value('water_identity') not in b['water_ids']:continue
            from building_creator.blender.water_runtime import verify_mesh
            water=verify_mesh(scene,document,entry,accepted);wg=entry.payload['geometry'];levels=[]
            for face,index in zip(water.data.polygons,wg['face_materials']):
                if wg['materials'][index]!='river_water':continue
                piece=[list(water.data.vertices[i].co) for i in face.vertices]
                for a,c in zip(spec['footprint'],spec['footprint'][1:]+spec['footprint'][:1]):piece=clip_halfplane(piece,a,c)
                if polygon_area(piece)>1e-10:levels.extend(p[2] for p in piece)
            if levels and under-max(levels)-b['wave_allowance']<b['water_clearance']-.001:raise ValueError('실제 상판·수면의 지정 여유 공간이 부족합니다: '+bid)
