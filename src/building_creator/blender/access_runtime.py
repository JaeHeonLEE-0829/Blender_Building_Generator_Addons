"""Physical path support and unchanged plant-root checks at the Blender boundary."""
from building_creator.core.frames import point
from building_creator.core.parcels import root

def safety(scene,before,desired,plan,report,*,actual=False,accepted=None):
    if report['action'] not in ('ACCESS','ACCESS_SURFACE'):return
    from building_creator.blender.road_runtime import planned_surface
    from building_creator.blender.ground_sources import surface
    from building_creator.blender.adapters.environment import load_environment_plan
    from building_creator.core.environment import segment_distance,polygon_distance
    from building_creator.core.vegetation import plant_radius
    from building_creator.core.regions import triangles
    old_plan=load_environment_plan(scene);cache={}
    for sid in report['site_ids']:
        site=desired.data['sites'][sid];frame=desired.data['frames'][site['frame_id']];gid=root(desired.data,site['ground_id'])
        source=desired.data['grounds'][site['ground_id']];source=source.get('template',source)
        version=source.get('surface_version',1)
        if version<2:raise ValueError('이전 얇은 진입판은 명시적인 기초 업그레이드가 필요합니다. 기존 형상을 조용히 교체하지 않습니다: '+sid)
        thickness=.36 if version>=3 else .32
        if gid not in cache:
            old=planned_surface(scene,before,old_plan,gid)
            new=surface(scene,desired,gid,plan=plan,accepted=accepted)[0] if actual else planned_surface(scene,desired,plan,gid)
            cache[gid]=(old,new)
        old,new=cache[gid];vehicle=report['action']=='ACCESS_SURFACE';first=0 if vehicle else len(report['immutable_prefix_point_ids'])-1
        for index,poly in enumerate(report['access_corridors'],first):
            world=[point(frame,v) for v in poly];a,b=[point(frame,v) for v in site['access'][index:index+2]]
            for tri in triangles(world):new.covered(tri)
            for x,y in new.contact_points(world):
                _,t=segment_distance(x,y,a,b);level=a[2]+t*(b[2]-a[2]);gap=level-new(x,y)
                if gap<-.011 or gap>thickness-.021:raise ValueError('편집한 진입로의 실제 지면 돌출·기초 접지를 유지할 수 없습니다: '+sid)
        for entry in old_plan.components:
            if entry.geometry_value('kind')!='ENV_SCATTER':continue
            sem=entry.component['semantic'];plant_gid=sem.split(':')[1] if sem.startswith('scatter:') else None
            if plant_gid not in before.data['grounds'] or root(before.data,plant_gid)!=gid:continue
            g=entry.payload['geometry'];other=g.get('frame',{'origin':[0,0,0],'yaw':0})
            for kind,rows in g['groups'].items():
                for row in rows:
                    world=point(other,row[:3]);local=point(frame,world,inverse=True);identity=str(row[6] if len(row)>6 else row[:3])
                    if any(polygon_distance(*local[:2],poly)<plant_radius(kind,row[3])-1e-6 for poly in report['access_corridors']):raise ValueError('편집한 진입로가 실제 기존 식생과 충돌합니다: '+identity)
                    if abs(old(*world[:2])-new(*world[:2]))>.001:raise ValueError('기존 식생 뿌리의 실제 지면 높이가 달라집니다. 자동 이동·재배치하지 않습니다: '+identity)
        if vehicle:
            from building_creator.blender.facility_runtime import user_obstacles
            from building_creator.core.regions import overlap
            from building_creator.core.access_surface import end_index
            obstacles=user_obstacles(scene)
            for label,poly,z0,z1 in obstacles:
                for index,corridor in enumerate(report['access_corridors'][:end_index(site)]):
                    a,b=[point(frame,v) for v in site['access'][index:index+2]];low=min(a[2],b[2])+.02;high=max(a[2],b[2])+.02+4.
                    if z1>=low and z0<=high and overlap(poly,[point(frame,v) for v in corridor])>1e-7:raise ValueError('실제 사용자 자원이 차량 진입 통과·4m 상부 여유와 충돌합니다: '+sid+' / '+label)
            from building_creator.blender.vehicle_entry_runtime import safety as entry_safety
            entry_safety(scene,desired,plan,sid,site,soil=new,planned=not actual,accepted=accepted,obstacles=obstacles)
            from building_creator.blender.facility_runtime import contacts as facility_contacts
            from building_creator.blender.utility_contacts import contacts as wire_contacts
            facility_contacts(scene,desired,plan,planned=not actual,accepted=accepted)
            wire_contacts(scene,desired,plan,planned=not actual,planned_ground_ids=(gid,),accepted=accepted)
