"""Environment edits return proposed documents; conflicts prevent all realization."""
from copy import deepcopy
import math
from building_creator.core.values import new_id
from building_creator.core.environment import conflicts, assert_editable, polygon_distance
from building_creator.core.city import corners
from building_creator.generators.environment import raw_height


class EnvironmentConflict(ValueError):
    def __init__(self, items):
        self.items = items
        super().__init__('; '.join(i['reason']+' ['+', '.join(i['ids'])+']' for i in items))


def validate_change(previous, desired):
    from building_creator.core.coasts import assert_change as assert_coast_change
    assert_coast_change(previous,desired)
    from building_creator.core.cultivation import assert_change as assert_cultivation_change
    assert_cultivation_change(previous,desired)
    from building_creator.core.ground_surface import refresh_links
    desired=refresh_links(desired)
    assert_editable(previous, desired)
    issues = conflicts(desired)
    if issues:
        raise EnvironmentConflict(issues)
    return desired


def apply_expression(environment, owner, expression):
    """Apply an explicit scene or village look without changing family/variant identity."""
    from building_creator.application.commands.vegetation_resources import KEY as copied_assets

    if expression not in ('ANIME', 'REALISTIC'):
        raise ValueError('지원하지 않는 환경 표현입니다.')
    if owner != 'SCENE' and owner not in environment.data.get('villages', {}):
        raise ValueError('선택한 마을이 없습니다. 편집 범위를 다시 지정하세요: ' + str(owner))

    def edit(data):
        previous_style = data['expression']
        previous_version = data.get('resource_version', 1)
        villages = data.get('villages', {})
        for gid, vegetation in data['vegetation'].items():
            ground_owner = data['grounds'][gid].get('owner_id')
            vegetation_owner = vegetation.get('owner_id', ground_owner)
            if owner != 'SCENE' and vegetation_owner != owner:
                continue
            current_style = villages.get(vegetation_owner, {}).get('expression', previous_style)
            version = vegetation.get('resource_version', 1)
            # A copied prototype is tied to its source expression and slot layout.
            package = vegetation.get('extensions', {}).get(copied_assets)
            if package is not None and package.get('expression') != expression:
                raise ValueError('복사한 식생 자원을 다른 표현으로 자동 교체하지 않습니다: ' + gid)
            upgrade = package is None and version < 4
            if (current_style != expression or upgrade) and any(
                    vegetation.get(key) for key in ('locked', 'detached', 'user_modified', 'overrides')):
                raise ValueError('보호된 식생의 표현과 자원을 유지합니다: ' + gid)
            if upgrade:
                vegetation['resource_version'] = 4

        for vid, village in villages.items():
            if owner != 'SCENE' and owner != vid:
                continue
            style = village.get('expression', previous_style)
            version = village.get('resource_version', previous_version)
            if (style != expression or version < 4) and any(
                    village.get(key) for key in ('locked', 'detached', 'user_modified', 'overrides')):
                raise ValueError('보호된 마을의 표현과 자원을 유지합니다: ' + vid)
            if style != expression:
                village['expression'] = expression
            if version < 4:
                village['resource_version'] = 4
        if owner == 'SCENE':
            data['expression'] = expression
            if previous_version < 4:
                data['resource_version'] = 4

    return environment.edited(edit)


def connect_placement(environment, city, pid, shape, ground_id, margin=3., follow=False, parcel_id=None):
    sid,site,linked=placement_connection(environment,city,pid,shape,ground_id,margin,follow,parcel_id)
    env=validate_change(environment,environment.edited(lambda d:d['sites'].__setitem__(sid,site)))
    return env,linked


def placement_connection(environment, city, pid, shape, ground_id, margin=3., follow=False, parcel_id=None,*,preserve_road=False):
    """City and environment proposals must be committed in one transaction."""
    p = city.data['placements'][pid]
    sid = p.get('site_id') or new_id('site')
    old_site = environment.data['sites'].get(sid, {})
    parcel_id=parcel_id or old_site.get('parcel_id')
    ground = environment.data['grounds'][ground_id]
    if environment.data['version'] in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):
        if p.get('frame_id')!=ground['frame_id']:
            raise ValueError('건물과 지면의 좌표계가 다릅니다. 명시적인 지면 연결이 필요합니다.')
    if ground['kind']=='EXTERNAL' or (ground['kind']=='LINK' and not parcel_id):
        raise ValueError('외부 지면 연결은 실측 접지 결과가 필요합니다. 지면 연결 도구를 사용하세요.')
    if ground['kind']=='LINK' and follow:raise ValueError('연결 지면은 보호 높이를 유지합니다. 지형 추종을 끄고 명시적인 접지 높이를 사용하세요.')
    height = p['position'][2]
    if follow:
        height = raw_height(ground, *p['position'][:2], [s for s in environment.data['strokes'] if s['ground_id'] == ground_id])
    polygon = [list(v[:2]) for v in corners({**p, 'clearance': 0}, shape, extra=margin)]
    from building_creator.core.environment import contains
    if not all(contains(ground['bounds'], *v) for v in polygon):
        raise ValueError('대지가 지면 범위를 벗어납니다. 환경 확장 또는 다른 지면 연결이 필요합니다: '+sid)
    if parcel_id:
        from building_creator.core.parcels import available,contains_polygon
        parcel=available(environment.data,parcel_id,sid)
        if ground_id!=parcel['ground_id'] or any(p.get(k)!=parcel.get(k) for k in ('owner_id','frame_id')):
            raise ValueError('건물·필지의 지면·소유권·좌표계가 다릅니다.')
        if old_site.get('parcel_id') and old_site['parcel_id']!=parcel_id:raise ValueError('기존 필지 참조를 조용히 변경하지 않습니다.')
        if not contains_polygon(parcel['polygon'],polygon):raise ValueError('건물의 보호 대지가 필지 범위 밖입니다. 축소하지 말고 다른 위치·설계를 선택하세요.')
    site = {**deepcopy(old_site), 'ground_id': ground_id, 'placement_id': pid,
            'polygon': polygon, 'height': height, 'blend': old_site.get('blend', 3.), 'margin': margin,
            'locked': old_site.get('locked', False), 'extensions': deepcopy(old_site.get('extensions', {}))}
    if environment.data['version'] in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):
        site.update(frame_id=ground['frame_id'],owner_id=p['owner_id'])
    if parcel_id:site['parcel_id']=parcel_id
    if old_site.get('access_manual'):
        from building_creator.application.commands.parcel_movement import close
        if not close(site['polygon'],old_site['polygon']) or site['height']!=old_site['height']:
            raise ValueError('수동 진입로가 연결된 보호 대지·출입 앵커를 자동 이동하지 않습니다. 명시적 필지 이동·진입 편집이 필요합니다: '+sid)
    # Access leads from the nearest road edge to the selected front of the plot.
    # Complex corner entries remain explicit authored paths, never guessed on edit.
    from building_creator.core.water_frontage import KEY as WATER_FRONTAGE
    water_front=environment.data.get('parcels',{}).get(parcel_id,{}).get('extensions',{}).get(WATER_FRONTAGE) if parcel_id else None
    if water_front is not None:
        from building_creator.core.water_frontage import validate_reference
        validate_reference(environment.data,environment.data['parcels'][parcel_id])
        if not old_site.get('access_manual'):
            from building_creator.application.commands.water_frontage import internal_access
            site['access']=internal_access(environment,parcel_id,p,shape,site);site['access_terrain_start']=0
        linked=city.connect_site(pid,environment.building_id,sid)
        if follow:linked=linked.edited(lambda d:d['placements'][pid]['position'].__setitem__(2,height))
        return sid,site,linked
    if not old_site.get('access_manual'):
        x, y = p['position'][:2]
        from building_creator.core.environment import segment_distance
        nearest = None
        from building_creator.core.road_frontage import KEY,SUPPORTED,CURVED_VERSION,resolve
        front=environment.data.get('parcels',{}).get(parcel_id,{}).get('extensions',{}).get(KEY,{}) if parcel_id else {}
        selected=front if front.get('version') in SUPPORTED and (not old_site or preserve_road) else None
        for rid,road in environment.data['roads'].items():
            if selected and rid!=selected['road_id']:continue
            if road['ground_id'] != ground_id:
                continue
            selected_segment=resolve(road,selected)+1 if selected else None
            for segment,(a,b) in enumerate(zip(road['points'], road['points'][1:]),1):
                if selected and segment!=selected_segment:continue
                curved_entry=bool(selected and selected['version']==CURVED_VERSION)
                if curved_entry:
                    from building_creator.core.curve_frontage import segment_profile,_ray_edge,_offset
                    from building_creator.core.roads import support
                    entry=selected['entry'];profile=segment_profile(road,segment-1)
                    edge=road['width']/2+road.get('sidewalk',0);sign=1 if selected['side']=='LEFT' else -1
                    if selected.get('entry_target',{}).get('version')=='1.0.0':
                        # An explicitly reconnected access may have a bend outside
                        # the parcel. Validate its chosen point on the actual edge.
                        target=entry['road_edge'];boundary=[_offset(row,edge,sign) for row in zip(profile[0],profile[1])]
                        if min(segment_distance(*target,a,b)[0] for a,b in zip(boundary,boundary[1:]))>1e-7:
                            raise ValueError('명시적으로 재연결한 진입점이 선택 곡선의 보도 경계 밖입니다: '+rid)
                    else:target=_ray_edge(entry['front'],entry['direction'],profile[0],profile[1],edge,sign)
                    if math.dist(target,entry['road_edge'])>1e-7:raise ValueError('곡선 도로의 명시적 진입점이 실제 보도 경계와 다릅니다: '+rid)
                    gap,level=support(road,*target)
                    if gap>1e-6:raise ValueError('곡선 도로의 지정 진입점에서 실제 표면을 확인할 수 없습니다: '+rid)
                    distance=math.dist([x,y],target)
                    if distance<1e-9:raise ValueError('곡선 도로 진입점과 건물 중심이 겹칩니다: '+rid)
                    dx,dy=(x-target[0])/distance,(y-target[1])/distance
                    start=[*target,level+.15]
                else:distance,t=segment_distance(x,y,a,b)
                if nearest is None or distance < nearest[0]:
                    if not curved_entry:
                        q = [a[k]+t*(b[k]-a[k]) for k in range(3)]
                        dx, dy = (x-q[0])/max(distance, 1e-9), (y-q[1])/max(distance, 1e-9)
                        edge = road['width']/2+road.get('sidewalk', 0)
                        start = [q[0]+dx*edge, q[1]+dy*edge, q[2]+.15]
                    # Intersect the ray from the building center with the polygon.
                    low, high = 0., distance
                    for _ in range(32):
                        mid = (low+high)/2
                        if polygon_distance(x-dx*mid, y-dy*mid, polygon) <= 0:
                            low = mid
                        else:
                            high = mid
                    end = [x-dx*low, y-dy*low, height]
                    if math.dist(start[:2], end[:2]) > .25:
                        access=[start,end]
                        if ground.get('surface_version',1)>=2 and math.dist(start[:2],end[:2])>5:
                            # Level landing before the pad keeps the final terrain
                            # interpolation cells below the entrance slab.
                            access=[start,[end[0]-dx*2.5,end[1]-dy*2.5,height],end]
                        if ground.get('surface_version',1)>=2:
                            front=shape.get('front',-math.pi/2)
                            angle=p['yaw']+shape.get('angle',0)+front
                            distance_to_wall=min(shape['width']/2/max(abs(math.cos(front)),1e-9),
                                                 shape['depth']/2/max(abs(math.sin(front)),1e-9))
                            door=[x+math.cos(angle)*distance_to_wall,y+math.sin(angle)*distance_to_wall,height]
                            # Only auto-connect an entrance facing this road. A
                            # rear/side-road route needs explicit authored access.
                            if (start[0]-door[0])*math.cos(angle)+(start[1]-door[1])*math.sin(angle)>=0:
                                access.append(door)
                        nearest = (distance, access)
        if nearest:
            site['access'] = nearest[1]
    linked = city.connect_site(pid, environment.building_id, sid)
    if follow:
        linked = linked.edited(lambda d: d['placements'][pid]['position'].__setitem__(2, height))
    return sid, site, linked


def height_stroke(document, ground_id, center, radius, amount):
    stroke = {'stroke_id': new_id('stroke'), 'ground_id': ground_id, 'center': list(center[:2]),
              'radius': radius, 'amount': amount}
    if document.data['version'] in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):
        from building_creator.core.frames import resolve,point
        ground=document.data['grounds'][ground_id]
        stroke.update(owner_id=ground['owner_id'],frame_id=ground['frame_id'])
        stroke['center']=point(resolve(document.data['frames'],ground['frame_id']),center[:2],inverse=True)
    if document.data['grounds'][ground_id]['kind']=='MESH':
        g=document.data['grounds'][ground_id]
        if not any(math.dist(v[:2],stroke['center'])<radius for v in g['mesh']['vertices']):
            raise ValueError('브러시 범위 안에 지면 정점이 없습니다. 복사본을 세분화하거나 반경을 늘리세요.')
    for app in document.data['grounds'][ground_id].get('applications',{}).values():
        a,b,c,d=app['bounds'];x,y=stroke['center']
        if math.hypot(max(a-x,0,x-c),max(b-y,0,y-d))<radius:raise ValueError('적용된 마을과 경계 영역은 보호됩니다. 다른 영역을 편집하거나 적용을 Undo로 되돌리세요.')
    return validate_change(document, document.edited(lambda d: d['strokes'].append(stroke)))


def road_edit(document, road_id, **changes):
    return validate_change(document, document.edited(lambda d: d['roads'][road_id].update(changes)))
