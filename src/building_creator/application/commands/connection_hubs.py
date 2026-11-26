"""Authoritative commands for Modular Connection Hubs and duplicate-connection replacement. No bpy."""
from __future__ import annotations

from copy import deepcopy
import math
from typing import Sequence

from building_creator.core.connection_hubs import (
    MATERIALS,
    STYLES,
    VERSION,
    compute_hub_center_z,
    discover_ports_around,
    validate_record,
)
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.frames import point
from building_creator.core.parcels import root
from building_creator.core.values import new_id


def _prune_dangling_hub_ports(data: dict) -> None:
    """Remove ports whose target road or bridge no longer exists; drop empty orphaned hubs if requested."""
    roads = data.get('roads', {})
    bridges = data.get('bridges', {})
    for hub in data.get('connection_hubs', {}).values():
        ports = hub.get('ports', [])
        hub['ports'] = [
            p
            for p in ports
            if (p.get('target_kind') == 'ROAD' and p.get('target_id') in roads)
            or (p.get('target_kind') == 'BRIDGE' and p.get('target_id') in bridges)
        ]


def _distinct_targets(ports: Sequence[dict]) -> int:
    """How many different roads/bridges a hub joins. One road passing through is still one."""
    return len({(p.get('target_kind'), p.get('target_id')) for p in ports})


def _default_radius_for_ports(ports: Sequence[dict], style: str) -> float:
    if not ports:
        return 2.4
    max_w = max(float(p.get('width', 2.4)) + 2.0 * float(p.get('sidewalk', 0.0)) for p in ports)
    if style == 'ROUNDABOUT':
        return round(min(12.0, max(3.6, max_w * 0.72 + 1.4)), 2)
    return round(min(7.5, max(1.9, max_w * 0.48 + 0.75)), 2)


def _refine_hub_center(
    env_data: dict,
    region_id: str,
    raw_center_local: Sequence[float],
    radius: float,
) -> list[float]:
    """Place a bridgehead hub cleanly centered on a passing highway or midpoint of road-bridge seam."""
    ports = discover_ports_around(env_data, region_id, raw_center_local, radius)
    br_ports = [p for p in ports if p['target_kind'] == 'BRIDGE']
    rd_ports = [p for p in ports if p['target_kind'] == 'ROAD']
    cx, cy, cz = float(raw_center_local[0]), float(raw_center_local[1]), float(raw_center_local[2])
    # If an INTERIOR highway passes right beside the bridgehead, center the hub right on the highway centerline
    # so the highway passes cleanly through open opposite gates while the bridge branches from the rim!
    pass_through = [p for p in rd_ports if p['target_end'] in ('INTERIOR_A', 'INTERIOR_B')]
    if len(pass_through) >= 2:
        pa, pb = pass_through[0]['point'], pass_through[1]['point']
        cx = (pa[0] + pb[0]) * 0.5
        cy = (pa[1] + pb[1]) * 0.5
        cz = (pa[2] + pb[2]) * 0.5
        return [round(cx, 5), round(cy, 5), round(cz, 5)]
    if br_ports and rd_ports:
        bp = br_ports[0]['point']
        rp = list(rd_ports[0]['point'])
        if rd_ports[0].get('trim'):
            # The road's end as drawn, not the mouth it was cut back to: the hub has to stay
            # within reach of both ends to find them again.
            ix, iy = (float(v) for v in rd_ports[0].get('into', rd_ports[0]['direction']))
            scale = math.hypot(ix, iy) or 1.0
            rp[0] -= ix / scale * rd_ports[0]['trim']
            rp[1] -= iy / scale * rd_ports[0]['trim']
        cx = (rp[0] + bp[0]) * 0.5
        cy = (rp[1] + bp[1]) * 0.5
    cz = compute_hub_center_z(ports, cz)
    return [round(cx, 5), round(cy, 5), round(cz, 5)]


def propose_sync_hub_at_point(
    environment: EnvironmentDocument,
    city,
    region_id: str,
    center_world: Sequence[float],
    *,
    style: str | None = None,
    radius: float | None = None,
    material: str | None = None,
    hub_id: str | None = None,
    standalone: bool = False,
) -> dict:
    """Create or update a 3D Connection Hub around `center_world`, discovering all nearby roads & bridges.

    A hub exists to join things. Unless it is placed explicitly (`standalone`), a spot where
    fewer than two different roads/bridges meet gets no hub, and an automatic hub that has
    lost its second branch is removed instead of being left as a lone tower beside a road.
    """
    if environment is None or environment.read_only:
        raise ValueError('편집 가능한 환경 문서가 필요합니다.')
    d = environment.to_dict()
    region = d.get('regions', {}).get(region_id)
    if region is None:
        raise ValueError('연결점 모듈을 배치할 구역을 찾을 수 없습니다: ' + str(region_id))

    frame = d['frames'][region['frame_id']]
    physical_gid = root(d, region['ground_id'])
    local_pt = list(point(frame, [float(center_world[0]), float(center_world[1]), float(center_world[2])], inverse=True))

    d.setdefault('connection_hubs', {})
    _prune_dangling_hub_ports(d)

    # Reuse explicit hub_id or nearest existing hub within snap range
    existing_id = ''
    if hub_id and hub_id in d['connection_hubs']:
        existing_id = hub_id
    else:
        best_dist = math.inf
        for hid, h in d['connection_hubs'].items():
            if root(d, h['ground_id']) != physical_gid:
                continue
            h_fr = d['frames'][h['frame_id']]
            hw = point(h_fr, h['center'])
            dist = math.hypot(float(center_world[0]) - hw[0], float(center_world[1]) - hw[1])
            if dist <= max(3.6, float(h['radius']) + 1.5) and dist < best_dist:
                best_dist = dist
                existing_id = hid

    created = not bool(existing_id)
    if existing_id:
        hub = deepcopy(d['connection_hubs'][existing_id])
        if hub.get('locked') or hub.get('detached'):
            raise ValueError('잠금·분리된 연결점 모듈은 자동 변경하지 않습니다: ' + existing_id)
        hid = existing_id
        h_region = hub['region_id']
        use_style = style if style in STYLES else hub['style']
        use_radius = float(radius) if radius is not None else float(hub['radius'])
        ports = discover_ports_around(d, h_region, hub['center'], use_radius)
        if radius is None and ports:
            use_radius = max(use_radius, _default_radius_for_ports(ports, use_style))
        hub['style'] = use_style
        hub['radius'] = round(min(16.0, max(1.4, use_radius)), 3)
        if material in MATERIALS:
            hub['material'] = material
        hub['ports'] = discover_ports_around(d, h_region, hub['center'], hub['radius'])
        hub['center'] = [
            hub['center'][0],
            hub['center'][1],
            compute_hub_center_z(hub['ports'], hub['center'][2]),
        ]
    else:
        hid = new_id('chub')
        probe_r = float(radius) if radius is not None else 2.3
        refined_center = _refine_hub_center(d, region_id, local_pt, probe_r)
        ports = discover_ports_around(d, region_id, refined_center, probe_r)
        has_bridge = any(p['target_kind'] == 'BRIDGE' for p in ports)
        use_style = style if style in STYLES else ('BRIDGEHEAD' if has_bridge else 'PLAZA')
        use_radius = float(radius) if radius is not None else _default_radius_for_ports(ports, use_style)
        use_radius = round(min(16.0, max(1.4, use_radius)), 3)
        ports = discover_ports_around(d, region_id, refined_center, use_radius)
        refined_center[2] = compute_hub_center_z(ports, refined_center[2])
        has_highway = any(p['target_end'] in ('INTERIOR_A', 'INTERIOR_B') for p in ports)
        use_mat = material if material in MATERIALS else (
            'asphalt' if (use_style == 'ROUNDABOUT' or has_highway) else 'sidewalk'
        )
        hub = {
            'hub_version': VERSION,
            'hub_id': hid,
            'region_id': region_id,
            'ground_id': region['ground_id'],
            'owner_id': region['owner_id'],
            'frame_id': region['frame_id'],
            'center': refined_center,
            'radius': use_radius,
            'style': use_style,
            'material': use_mat,
            'ports': ports,
            'locked': False,
            'extensions': {},
        }

    if standalone:
        hub['standalone'] = True
    if not hub.get('standalone') and _distinct_targets(hub['ports']) < 2:
        if created:
            raise ValueError('도로·다리가 두 갈래 이상 만나는 곳에만 연결점 모듈을 만듭니다.')
        d['connection_hubs'].pop(hid)
        d['revision'] = int(d.get('revision', 0)) + 1
        return {
            'blocked': False,
            'environment': EnvironmentDocument(d),
            'city': city,
            'hub_id': hid,
            'hub': None,
            'created': False,
            'removed': True,
            'report': {'hub_id': hid, 'created': False, 'removed': True, 'port_count': len(hub['ports']), 'reasons': []},
        }

    validate_record(hub)
    d['connection_hubs'][hid] = hub
    d['revision'] = int(d.get('revision', 0)) + 1
    new_env = EnvironmentDocument(d)
    return {
        'blocked': False,
        'environment': new_env,
        'city': city,
        'hub_id': hid,
        'hub': deepcopy(hub),
        'created': created,
        'removed': False,
        'report': {'hub_id': hid, 'created': created, 'port_count': len(hub['ports']), 'reasons': []},
    }


def propose_hub_edit(
    environment: EnvironmentDocument,
    city,
    hub_id: str,
    *,
    style: str | None = None,
    radius: float | None = None,
    material: str | None = None,
    z_offset: float = 0.0,
    refresh_ports: bool = True,
) -> dict:
    """Edit an existing 3D Connection Hub's architectural style, radius, material, or elevation."""
    if environment is None or environment.read_only:
        raise ValueError('편집 가능한 환경 문서가 필요합니다.')
    d = environment.to_dict()
    hub = d.get('connection_hubs', {}).get(hub_id)
    if hub is None:
        raise ValueError('수정할 연결점 모듈을 찾을 수 없습니다: ' + str(hub_id))
    if hub.get('locked') or hub.get('detached'):
        raise ValueError('잠금·분리된 연결점 모듈은 수정할 수 없습니다: ' + str(hub_id))

    _prune_dangling_hub_ports(d)
    if style in STYLES:
        hub['style'] = style
    if radius is not None:
        hub['radius'] = round(min(16.0, max(1.4, float(radius))), 3)
    if material in MATERIALS:
        hub['material'] = material
    if refresh_ports:
        hub['ports'] = discover_ports_around(d, hub['region_id'], hub['center'], hub['radius'])
    if abs(float(z_offset)) > 1e-6:
        hub['center'] = [hub['center'][0], hub['center'][1], round(float(hub['center'][2]) + float(z_offset), 5)]

    validate_record(hub)
    d['revision'] = int(d.get('revision', 0)) + 1
    return {
        'blocked': False,
        'environment': EnvironmentDocument(d),
        'city': city,
        'hub_id': hub_id,
        'hub': deepcopy(hub),
        'report': {'hub_id': hub_id, 'port_count': len(hub['ports']), 'reasons': []},
    }


def propose_hub_remove(environment: EnvironmentDocument, city, hub_id: str) -> dict:
    """Cleanly delete a Connection Hub from the environment document."""
    if environment is None or environment.read_only:
        raise ValueError('편집 가능한 환경 문서가 필요합니다.')
    d = environment.to_dict()
    hubs = d.get('connection_hubs', {})
    hub = hubs.get(hub_id)
    if hub is None:
        raise ValueError('삭제할 연결점 모듈을 찾을 수 없습니다: ' + str(hub_id))
    if hub.get('locked') or hub.get('detached'):
        raise ValueError('잠금·분리된 연결점 모듈은 삭제할 수 없습니다: ' + str(hub_id))
    hubs.pop(hub_id)
    d['revision'] = int(d.get('revision', 0)) + 1
    return {
        'blocked': False,
        'environment': EnvironmentDocument(d),
        'city': city,
        'hub_id': hub_id,
        'report': {'hub_id': hub_id, 'removed': True, 'reasons': []},
    }


def propose_auto_hubs_for_seams(
    environment: EnvironmentDocument,
    city,
    *,
    region_id: str | None = None,
) -> dict:
    """Refresh all existing hubs and automatically add BRIDGEHEAD modules at bare road-bridge seams."""
    if environment is None or environment.read_only:
        raise ValueError('편집 가능한 환경 문서가 필요합니다.')

    cur_env = environment
    d = cur_env.to_dict()
    frames = d.get('frames', {})
    created_ids: list[str] = []
    updated_ids: list[str] = []

    # 1. Refresh existing hubs first so deleted/moved ports are synced
    for hid in sorted(list(d.get('connection_hubs', {}).keys())):
        hub = d['connection_hubs'][hid]
        if region_id and hub.get('region_id') != region_id:
            continue
        if hub.get('locked') or hub.get('detached'):
            continue
        res = propose_hub_edit(cur_env, city, hid, refresh_ports=True)
        cur_env = res['environment']
        updated_ids.append(hid)

    cur_env = refresh_hub_ports(cur_env)['environment']
    pruned = prune_lonely_hubs(cur_env)
    cur_env = pruned['environment']
    updated_ids = [hid for hid in updated_ids if hid not in pruned['pruned_hub_ids']]

    # 2. Scan every bridge landing that sits near a road (<= 4.5m)
    d = cur_env.to_dict()
    for bid, br in sorted(d.get('bridges', {}).items()):
        rid = br.get('region_id', '')
        if region_id and rid != region_id:
            continue
        pts = br.get('points', ())
        if len(pts) != 2:
            continue
        br_fr = frames[br['frame_id']]
        for ep in pts:
            ep_w = point(br_fr, ep)
            # Check if any road is within 4.5m of this landing
            ports = discover_ports_around(cur_env.data, rid, ep, 2.3, search_extra=4.2)
            has_road = any(p['target_kind'] == 'ROAD' for p in ports)
            if not has_road:
                continue
            try:
                res = propose_sync_hub_at_point(cur_env, city, rid, ep_w, style='BRIDGEHEAD')
            except ValueError:
                continue
            cur_env = res['environment']
            if res.get('removed'):
                continue
            if res['created']:
                created_ids.append(res['hub_id'])
            elif res['hub_id'] not in updated_ids:
                updated_ids.append(res['hub_id'])

    # New hubs may have picked up an end a neighbour already serves: settle each end on one hub.
    cur_env = refresh_hub_ports(cur_env)['environment']
    late = prune_lonely_hubs(cur_env)
    cur_env = late['environment']
    pruned = {'pruned_hub_ids': pruned['pruned_hub_ids'] + late['pruned_hub_ids']}
    created_ids = [hid for hid in created_ids if hid not in late['pruned_hub_ids']]
    updated_ids = [hid for hid in updated_ids if hid not in late['pruned_hub_ids']]
    return {
        'blocked': False,
        'environment': cur_env,
        'city': city,
        'created_ids': created_ids,
        'updated_ids': updated_ids,
        'pruned_hub_ids': pruned['pruned_hub_ids'],
        'report': {'created': created_ids, 'updated': updated_ids, 'pruned': pruned['pruned_hub_ids'], 'reasons': []},
    }


def _prune_orphaned_hubs(data: dict) -> list[str]:
    """Remove unlocked Connection Hubs that have <= 1 distinct road/bridge target left after a delete."""
    pruned: list[str] = []
    hubs = data.get('connection_hubs', {})
    for hid in list(hubs.keys()):
        hub = hubs[hid]
        if hub.get('locked') or hub.get('detached') or hub.get('standalone'):
            continue
        if _distinct_targets(hub.get('ports', ())) <= 1:
            hubs.pop(hid, None)
            pruned.append(hid)
    return pruned


def refresh_hub_ports(environment: EnvironmentDocument) -> dict:
    """Re-read what every automatic hub joins, after a road or bridge was moved, re-laid or widened.

    A hub remembers where each branch met it. Left alone, a hub beside a re-laid bridge keeps
    paving the old landing while a second hub is built at the new one. Each bridge or road end
    is served by one hub only, the nearest, so two hubs on the same road never pave it twice.
    """
    d = environment.to_dict()
    hubs = d.get('connection_hubs', {})
    before = {hid: (deepcopy(hub.get('ports')), list(hub.get('center', ()))) for hid, hub in hubs.items()}
    _prune_dangling_hub_ports(d)
    fresh: dict[str, list[dict]] = {}
    for hid, hub in sorted(hubs.items()):
        if hub.get('locked') or hub.get('detached'):
            continue
        fresh[hid] = discover_ports_around(d, hub['region_id'], hub['center'], hub['radius'])
    owner: dict[tuple, tuple] = {}
    for hid, ports in fresh.items():
        cx, cy = hubs[hid]['center'][0], hubs[hid]['center'][1]
        ends = [p for p in ports if p['target_end'] in ('START', 'END')]
        reaches = [math.hypot(p['point'][0] - cx, p['point'][1] - cy) for p in ends]
        # A junction that has seated a road worked its cut out from all of its ends together:
        # it keeps them together, before any plain hub, the junction with more ends first.
        junction = any(p.get('trim') or p.get('merged') for p in ports)
        for port, reach in zip(ends, reaches):
            key = (port['target_kind'], port['target_id'], port['target_end'])
            rank = (0, -len(ends), sum(reaches), hid) if junction else (1, 0, reach, hid)
            if key not in owner or rank < owner[key]:
                owner[key] = rank
    changed: list[str] = []
    for hid, ports in fresh.items():
        hub = hubs[hid]
        kept = [
            port for port in ports
            if port['target_end'] not in ('START', 'END')
            or owner[(port['target_kind'], port['target_id'], port['target_end'])][-1] == hid
        ]
        center = [hub['center'][0], hub['center'][1], compute_hub_center_z(kept, hub['center'][2])]
        hub['ports'] = kept
        hub['center'] = center
    for hid, hub in hubs.items():
        if (hub.get('ports'), list(hub.get('center', ()))) != before[hid]:
            changed.append(hid)
    if not changed:
        return {'environment': environment, 'changed_hub_ids': []}
    d['revision'] = int(d.get('revision', 0)) + 1
    return {'environment': EnvironmentDocument(d), 'changed_hub_ids': changed}


def released_ends(environment: EnvironmentDocument, target_kind: str, target_id: str) -> list[tuple]:
    """Landings a junction holds only because of the road or bridge about to be removed: (region, kind, id, end, world point)."""
    from building_creator.core.frames import point

    d = environment.data
    result = []
    for hub in d.get('connection_hubs', {}).values():
        ports = hub.get('ports', ())
        if not any(p.get('target_kind') == target_kind and p.get('target_id') == target_id for p in ports):
            continue
        frame = d['frames'][d['regions'][hub['region_id']]['frame_id']]
        for p in ports:
            if p.get('merged') and p.get('target_id') != target_id:
                result.append((hub['region_id'], p['target_kind'], p['target_id'], p['target_end'], [float(v) for v in point(frame, p['point'])]))
    return result


def settle_hubs(environment: EnvironmentDocument, city, released: Sequence[tuple] = ()) -> EnvironmentDocument:
    """After a road or bridge is gone: every hub reads its branches again and lonely hubs go.

    A road cut back for the joint with what was removed comes back to its drawn end, and a
    landing the junction had taken from its own joint beside the road gets that joint again.
    """
    env = prune_lonely_hubs(refresh_hub_ports(environment)['environment'])['environment']
    again = False
    for region_id, kind, tid, end_name, world in released:
        d = env.data
        if tid not in d.get('bridges' if kind == 'BRIDGE' else 'roads', {}):
            continue
        if any(
            p.get('target_kind') == kind and p.get('target_id') == tid and p.get('target_end') == end_name
            for hub in d.get('connection_hubs', {}).values() for p in hub.get('ports', ())
        ):
            continue
        try:
            env = propose_sync_hub_at_point(env, city, region_id, world)['environment']
            again = True
        except ValueError:
            continue
    if again:
        env = prune_lonely_hubs(refresh_hub_ports(env)['environment'])['environment']
    return env


def prune_lonely_hubs(environment: EnvironmentDocument) -> dict:
    """Drop automatic hubs that no longer join two different roads/bridges."""
    d = environment.to_dict()
    _prune_dangling_hub_ports(d)
    pruned = _prune_orphaned_hubs(d)
    if not pruned:
        return {'environment': environment, 'pruned_hub_ids': []}
    d['revision'] = int(d.get('revision', 0)) + 1
    return {'environment': EnvironmentDocument(d), 'pruned_hub_ids': pruned}


def propose_remove_entity(
    environment: EnvironmentDocument,
    city,
    target_kind: str,
    target_id: str,
    *,
    prune_orphan_hubs: bool = False,
) -> dict:
    """Remove an existing BRIDGE, ROAD, or HUB cleanly (pruning hub ports & junctions)."""
    if environment is None or environment.read_only:
        raise ValueError('편집 가능한 환경 문서가 필요합니다.')

    kind = str(target_kind).upper()
    if kind == 'HUB':
        res = propose_hub_remove(environment, city, target_id)
        res.update(removed_kind='HUB', removed_id=target_id, pruned_hub_ids=[])
        return res

    d = environment.to_dict()

    # First detach any Connection Hub port referencing this target so bridge/road `_unused` passes
    for hub in d.get('connection_hubs', {}).values():
        hub['ports'] = [
            p
            for p in hub.get('ports', [])
            if not (p.get('target_kind') == kind and p.get('target_id') == target_id)
        ]

    if kind == 'BRIDGE':
        br = d.get('bridges', {}).get(target_id)
        if br is None:
            raise ValueError('삭제할 기존 교량을 찾을 수 없습니다: ' + str(target_id))
        if any(br.get(k) for k in ('locked', 'detached', 'user_modified', 'overrides')):
            raise ValueError('잠금·보호된 기존 교량은 삭제할 수 없습니다: ' + str(target_id))
        from building_creator.core.bridges import deck_guests

        guests = deck_guests(d, br)
        if guests:
            raise ValueError(
                '이 다리 상판에 이어진 다른 다리가 있습니다. 이어진 다리를 먼저 삭제하세요: '
                + ', '.join(g[-6:] for g in guests)
            )
        d['bridges'].pop(target_id)
        pruned_hubs = _prune_orphaned_hubs(d) if prune_orphan_hubs else []
        d['revision'] = int(d.get('revision', 0)) + 1
        return {
            'blocked': False,
            'environment': EnvironmentDocument(d),
            'city': city,
            'removed_kind': 'BRIDGE',
            'removed_id': target_id,
            'pruned_hub_ids': pruned_hubs,
        }

    if kind == 'ROAD':
        road = d.get('roads', {}).get(target_id)
        if road is None:
            raise ValueError('삭제할 기존 도로를 찾을 수 없습니다: ' + str(target_id))
        if any(road.get(k) for k in ('locked', 'detached', 'user_modified', 'overrides')):
            raise ValueError('잠금·보호된 기존 도로는 삭제할 수 없습니다: ' + str(target_id))
        # Refuse silently breaking an existing ROAD bridge binding
        for bid, br in d.get('bridges', {}).items():
            if any(ref.get('road_id') == target_id for ref in br.get('road_endpoints', ())):
                raise ValueError(f'도로교({bid[-6:]})가 이 도로에 직접 결합되어 있어 먼저 교량을 삭제해야 합니다.')
        # Clean up any road_junctions referencing this road
        for jid in list(d.get('road_junctions', {}).keys()):
            j = d['road_junctions'][jid]
            if any(m.get('road_id') == target_id for m in j.get('members', ())):
                d['road_junctions'].pop(jid)
        d['roads'].pop(target_id)
        pruned_hubs = _prune_orphaned_hubs(d) if prune_orphan_hubs else []
        d['revision'] = int(d.get('revision', 0)) + 1
        return {
            'blocked': False,
            'environment': EnvironmentDocument(d),
            'city': city,
            'removed_kind': 'ROAD',
            'removed_id': target_id,
            'pruned_hub_ids': pruned_hubs,
        }

    raise ValueError('지원하지 않는 삭제 대상 종류입니다: ' + str(target_kind))
