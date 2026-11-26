"""Actual native bridge mesh, foundation and unrelated-resource validation."""
from building_creator.core.bridges import shape
from building_creator.core.environment import bounds_of,intersects
from building_creator.core.regions import overlap,cross
from building_creator.core.frames import point
from building_creator.core.ground_surface import uncovered_area,contact_points,mesh_height,clip_halfplane,polygon_area


def contacts(scene,document,plan,*,planned=False,accepted=None,ctx=None):
    if not document.data.get('bridges'):return
    from building_creator.blender.road_crossing_runtime import verified_mesh
    from building_creator.blender.facility_runtime import user_obstacles
    from building_creator.blender.adapters.city import roots
    from building_creator.blender.adapters.execution import load_plan
    from building_creator.core.parcel_layout import envelope
    from building_creator.core.environment import SpatialIndex
    from building_creator.core.frames import forward_projection
    from mathutils import Vector
    soils={};frame_projs={}
    objects_by_cid=ctx.objects_by_cid if ctx is not None else None
    verified_cids=ctx.verified_cids if ctx is not None else set()
    if ctx is not None:
        obstacles=ctx.user_obstacles_with_bounds
        b_items,b_index=ctx.building_envelopes
        by_semantic=ctx.plan_by_semantic
    else:
        obstacles=[(label,poly,lo,hi,bounds_of(poly)) for label,poly,lo,hi in user_obstacles(scene)]
        bodies={};b_items=[];b_index=SpatialIndex(cell=16.)
        for obj in roots(scene):
            bid_design=obj['bc_city_design_id']
            if bid_design not in bodies:bodies[bid_design]=envelope(load_plan(bid_design))
            poly=[list(obj.matrix_world@Vector([p[0],p[1],0]))[:2] for p in bodies[bid_design]]
            box=bounds_of(poly);bi=len(b_items)
            b_items.append((obj['bc_city_placement_id'],poly,box));b_index.insert(bi,box)
        by_semantic={}
        for e in plan.components:by_semantic.setdefault(e.component['semantic'],[]).append(e)
    bridge_entries={};water_entries={}
    for e in plan.components:
        raw=e.canonical_payload
        if '"bridge_id":' in raw:
            ebid=e.geometry_value('bridge_id')
            if ebid is not None:
                bridge_entries.setdefault(ebid,{})[e.geometry_value('bridge_part_id')]=e
        if '"water_identity":' in raw:
            wid=e.geometry_value('water_identity')
            if wid is not None:
                water_entries.setdefault(wid,[]).append(e)
    for bid,b in sorted(document.data['bridges'].items()):
        spec=shape(b);frame_id=b['frame_id'];frame=document.data['frames'][frame_id]
        proj=frame_projs.get(frame_id)
        if proj is None:proj=forward_projection(frame);frame_projs[frame_id]=proj
        areas=[[proj(p)[:2] for p in poly] for poly in [spec['footprint']]+[p['polygon'] for p in spec['supports']]]
        area_boxes=[bounds_of(area) for area in areas]
        ubox=(min(box[0] for box in area_boxes),min(box[1] for box in area_boxes),max(box[2] for box in area_boxes),max(box[3] for box in area_boxes))
        lo=min(f['bottom'] for f in b['foundations'].values())+frame['origin'][2];hi=max(p[2] for p in spec['path'])+b['rail_height']+.15+frame['origin'][2]
        for label,poly,z0,z1,obox in obstacles:
            if z1>=lo and z0<=hi and intersects(ubox,obox) and any(intersects(ab,obox) and overlap(area,poly)>1e-8 for area,ab in zip(areas,area_boxes)):raise ValueError('교량·진입·기초가 실제 사용자 자원과 충돌합니다: '+bid+' / '+label)
        for bi in b_index.query(ubox):
            pid,poly,bbox=b_items[bi]
            if any(intersects(ab,bbox) and overlap(area,poly)>1e-8 for area,ab in zip(areas,area_boxes)):raise ValueError('교량·진입·기초가 실제 건물 형상과 충돌합니다: '+bid+' / '+pid)
        entries=bridge_entries.get(bid,{})
        if set(entries)!=set(spec['part_ids']):raise ValueError('교량 실제 부품 계획이 누락·중복됐습니다: '+bid)
        if planned:continue
        native={pid:verified_mesh(scene,document,e,accepted,subject='교량 부품',objects_by_cid=objects_by_cid,verified_cids=verified_cids) for pid,e in entries.items()}
        soil_key=b['ground_id'],frame_id
        if ctx is not None:
            triangles,soil_index=ctx.terrain_triangles_index(
                b['ground_id'],frame_id,subject='교량 지면',
                error_message='교량 지면 삼각형이 퇴화·반전됐습니다: '+bid,
            )
        else:
            if soil_key not in soils:
                triangles=[];soil_index=SpatialIndex(cell=1.)
                for entry in plan.components:
                    if not entry.component['semantic'].startswith('terrain:'+b['ground_id']+':'):continue
                    obj=verified_mesh(scene,document,entry,accepted,subject='교량 지면',objects_by_cid=objects_by_cid,verified_cids=verified_cids);vertices=[list(v.co) for v in obj.data.vertices]
                    for face in obj.data.polygons:
                        tri=[vertices[i] for i in face.vertices]
                        if len(tri)!=3:raise ValueError('교량 지면 삼각형이 퇴화·반전됐습니다: '+bid)
                        area2=cross(*tri)
                        if area2==0:continue  # zero-area face: no coverage, no support (see terrain_triangles_index)
                        if area2<0:raise ValueError('교량 지면 삼각형이 퇴화·반전됐습니다: '+bid)
                        ti=len(triangles);triangles.append(tri);soil_index.insert(ti,bounds_of(tri))
                soils[soil_key]=(triangles,soil_index)
            triangles,soil_index=soils[soil_key]
        for part in spec['supports']:
            near=[triangles[ti] for ti in soil_index.query(bounds_of(part['polygon']))]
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
                road_matches=by_semantic.get('road:'+ref['road_id'],())
                e=road_matches[0] if road_matches else None
                if e is None:raise ValueError('교량에 연결한 실제 도로 계획이 없습니다: '+ref['road_id'])
                road=verified_mesh(scene,document,e,accepted,subject='교량 진입 도로',objects_by_cid=objects_by_cid,verified_cids=verified_cids)
                for offset,height in profile:
                    target=[p[0]+spec['normal'][0]*offset,p[1]+spec['normal'][1]*offset,p[2]+height]
                    if any(not any(math.dist(target,v.co)<=.001 for v in obj.data.vertices) for obj in (road,deck)):raise ValueError('실제 도로교의 차도·보도 접합이1mm 이내로 이어지지 않습니다: '+bid+' / '+ref['road_id'])
        # Verify native underside vertices at both interior span sections.
        for vertex,expected in zip(deck.data.vertices,g['vertices']):
            if abs(expected[2]-under)<1e-9 and abs(vertex.co.z-under)>.001:raise ValueError('교량 실제 상판 하부 높이가1mm 이상 다릅니다: '+bid)
        from building_creator.blender.water_runtime import verify_mesh
        for wid in b['water_ids']:
            for entry in water_entries.get(wid,()):
                water=verify_mesh(scene,document,entry,accepted,ctx=ctx);wg=entry.payload['geometry'];levels=[]
                for face,index in zip(water.data.polygons,wg['face_materials']):
                    if wg['materials'][index]!='river_water':continue
                    piece=[list(water.data.vertices[i].co) for i in face.vertices]
                    for a,c in zip(spec['footprint'],spec['footprint'][1:]+spec['footprint'][:1]):piece=clip_halfplane(piece,a,c)
                    if polygon_area(piece)>1e-10:levels.extend(p[2] for p in piece)
                if levels and under-max(levels)-b['wave_allowance']<b['water_clearance']-.001:raise ValueError('실제 상판·수면의 지정 여유 공간이 부족합니다: '+bid)
