"""Procedural 3D architectural geometry for Modular Connection Hubs. No bpy.

Produces watertight `ENV_MESH` geometry for Bridgehead Plazas, Multi-Angle Plazas,
and Roundabouts:
- Paved 24-gon deck with beveled stone coping & deep masonry retaining skirt into terrain
- Open-gate perimeter raised curbs, safety railings, and architectural stone gate bollards
- Seamless flared 3D transition aprons/ramps OR crisp architectural stone steps with cheek
  walls and handrails whenever a hub bridges an elevation drop (e.g., road rim -> canyon bridge).
"""
from __future__ import annotations

import math
from typing import Sequence

from building_creator.core.connection_hubs import validate_record


def _wrap_angle_diff(a: float, b: float) -> float:
    """Smallest signed angular difference `a - b` in `[-pi, pi]`."""
    d = (a - b + math.pi) % math.tau - math.pi
    return d


class _MeshBuilder:
    """Lightweight deterministic mesh builder with per-face material roles."""

    def __init__(self) -> None:
        self.vertices: list[list[float]] = []
        self.faces: list[list[int]] = []
        self.roles: list[str] = []

    def add_vert(self, x: float, y: float, z: float) -> int:
        idx = len(self.vertices)
        self.vertices.append([round(float(x), 6), round(float(y), 6), round(float(z), 6)])
        return idx

    def add_face(self, indices: Sequence[int], role: str) -> None:
        if len(indices) >= 3:
            self.faces.append([int(i) for i in indices])
            self.roles.append(role)

    def add_quad_box_oriented(
        self,
        p0: Sequence[float],
        p1: Sequence[float],
        half_w: float,
        z_bot0: float,
        z_top0: float,
        z_bot1: float,
        z_top1: float,
        *,
        top_role: str = 'curb',
        side_role: str = 'retaining',
        cap_start: bool = True,
        cap_end: bool = True,
    ) -> None:
        """Oriented sloped/level rectangular prism between 2D points `p0 -> p1`."""
        dx, dy = float(p1[0]) - float(p0[0]), float(p1[1]) - float(p0[1])
        length = math.hypot(dx, dy)
        if length <= 1e-5 or half_w <= 1e-5:
            return
        nx, ny = -dy / length, dx / length
        # 4 bottom verts (0:0L, 1:0R, 2:1R, 3:1L), 4 top verts (4:0L, 5:0R, 6:1R, 7:1L)
        b0l = self.add_vert(p0[0] + nx * half_w, p0[1] + ny * half_w, z_bot0)
        b0r = self.add_vert(p0[0] - nx * half_w, p0[1] - ny * half_w, z_bot0)
        b1r = self.add_vert(p1[0] - nx * half_w, p1[1] - ny * half_w, z_bot1)
        b1l = self.add_vert(p1[0] + nx * half_w, p1[1] + ny * half_w, z_bot1)

        t0l = self.add_vert(p0[0] + nx * half_w, p0[1] + ny * half_w, z_top0)
        t0r = self.add_vert(p0[0] - nx * half_w, p0[1] - ny * half_w, z_top0)
        t1r = self.add_vert(p1[0] - nx * half_w, p1[1] - ny * half_w, z_top1)
        t1l = self.add_vert(p1[0] + nx * half_w, p1[1] + ny * half_w, z_top1)

        self.add_face((t0l, t0r, t1r, t1l), top_role)
        self.add_face((b0r, b0l, b1l, b1r), side_role)
        self.add_face((b0l, t0l, t1l, b1l), side_role)
        self.add_face((b0r, b1r, t1r, t0r), side_role)
        if cap_start:
            self.add_face((b0l, b0r, t0r, t0l), side_role)
        if cap_end:
            self.add_face((b1r, b1l, t1l, t1r), side_role)

    def add_post(
        self,
        cx: float,
        cy: float,
        z_bot: float,
        z_top: float,
        size: float,
        role: str,
        *,
        yaw: float = 0.0,
    ) -> None:
        hs = size * 0.5
        c, s = math.cos(yaw), math.sin(yaw)
        corners = ((-hs, -hs), (hs, -hs), (hs, hs), (-hs, hs))
        b = [self.add_vert(cx + x * c - y * s, cy + x * s + y * c, z_bot) for x, y in corners]
        t = [self.add_vert(cx + x * c - y * s, cy + x * s + y * c, z_top) for x, y in corners]
        self.add_face((t[0], t[1], t[2], t[3]), role)
        self.add_face((b[3], b[2], b[1], b[0]), role)
        for i in range(4):
            j = (i + 1) % 4
            self.add_face((b[i], b[j], t[j], t[i]), role)

    def add_tapered_prism(
        self,
        p0: Sequence[float],
        p1: Sequence[float],
        half_w0: float,
        half_w1: float,
        z_bot0: float,
        z_top0: float,
        z_bot1: float,
        z_top1: float,
        *,
        top_role: str,
        side_role: str,
        cap_start: bool = True,
        cap_end: bool = True,
    ) -> None:
        """Tapered 4-sided deck/ramp prism smoothly connecting `w0` -> `w1` and `z0` -> `z1`."""
        dx, dy = float(p1[0]) - float(p0[0]), float(p1[1]) - float(p0[1])
        length = math.hypot(dx, dy)
        if length <= 1e-5:
            return
        nx, ny = -dy / length, dx / length
        b0l = self.add_vert(p0[0] + nx * half_w0, p0[1] + ny * half_w0, z_bot0)
        b0r = self.add_vert(p0[0] - nx * half_w0, p0[1] - ny * half_w0, z_bot0)
        b1r = self.add_vert(p1[0] - nx * half_w1, p1[1] - ny * half_w1, z_bot1)
        b1l = self.add_vert(p1[0] + nx * half_w1, p1[1] + ny * half_w1, z_bot1)

        t0l = self.add_vert(p0[0] + nx * half_w0, p0[1] + ny * half_w0, z_top0)
        t0r = self.add_vert(p0[0] - nx * half_w0, p0[1] - ny * half_w0, z_top0)
        t1r = self.add_vert(p1[0] - nx * half_w1, p1[1] - ny * half_w1, z_top1)
        t1l = self.add_vert(p1[0] + nx * half_w1, p1[1] + ny * half_w1, z_top1)

        self.add_face((t0l, t0r, t1r, t1l), top_role)
        self.add_face((b0r, b0l, b1l, b1r), side_role)
        self.add_face((b0l, t0l, t1l, b1l), side_role)
        self.add_face((b0r, b1r, t1r, t0r), side_role)
        if cap_start:
            self.add_face((b0l, b0r, t0r, t0l), side_role)
        if cap_end:
            self.add_face((b1r, b1l, t1l, t1r), side_role)

    def add_prism(
        self,
        outline: Sequence[Sequence[float]],
        z_bottom: float,
        *,
        top_role: str,
        side_role: str,
    ) -> None:
        """Closed prism under a planar top outline of `(x, y, z)` points, down to `z_bottom`."""
        points = [(float(x), float(y), float(z)) for x, y, z in outline]
        if len(points) < 3:
            return
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
        if abs(area) <= 1e-9:
            return
        if area < 0.0:
            points.reverse()
        top = [self.add_vert(*v) for v in points]
        bottom = [self.add_vert(v[0], v[1], z_bottom) for v in points]
        self.add_face(top, top_role)
        self.add_face(list(reversed(bottom)), side_role)
        for i in range(len(points)):
            j = (i + 1) % len(points)
            self.add_face((bottom[i], bottom[j], top[j], top[i]), side_role)

    def build(self, *, hub_id: str, style: str, region_id: str, ground_id: str) -> dict:
        materials = list(dict.fromkeys(self.roles))
        index = {role: i for i, role in enumerate(materials)}
        return {
            'kind': 'ENV_MESH',
            'vertices': self.vertices,
            'faces': self.faces,
            'materials': materials,
            'face_materials': [index[role] for role in self.roles],
            'smooth': False,
            'hub_id': hub_id,
            'hub_style': style,
            'region_id': region_id,
            # Not 'ground_id': a geometry payload carrying that key IS the ground
            # mesh to every surface reader (road contacts, terrain application,
            # ground editing). A hub stands on the ground; with that key its curbs
            # and gate posts were sampled as terrain and every later edit of a
            # road under a hub failed its ground-contact check.
            'hub_ground_id': ground_id,
        }


def _convex_outline(points: Sequence[Sequence[float]]) -> list[tuple[float, float, float]]:
    """Counter-clockwise convex outline of `(x, y, z)` points in plan; z rides along."""
    best: dict[tuple[float, float], float] = {}
    for x, y, z in points:
        key = (round(float(x), 6), round(float(y), 6))
        best[key] = max(best.get(key, -math.inf), float(z))
    pts = sorted(best)
    if len(pts) < 3:
        return []

    def turn(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 1e-9:
            lower.pop()
        lower.append(p)
    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 1e-9:
            upper.pop()
        upper.append(p)
    ring = lower[:-1] + upper[:-1]
    return [(x, y, best[(x, y)]) for x, y in ring] if len(ring) >= 3 else []


def _sample_ground_z(ground: dict, strokes: Sequence[dict], x: float, y: float, fallback: float) -> float:
    if ground.get('kind') == 'TERRAIN':
        from building_creator.generators.environment import raw_height
        try:
            return float(raw_height(ground, x, y, strokes))
        except Exception:
            return float(fallback)
    return float(fallback)


def _build_port_transition(
    mb: _MeshBuilder,
    cx: float,
    cy: float,
    cz: float,
    radius: float,
    base_z: float,
    port: dict,
    style: str,
    deck_role: str,
    ground: dict,
    strokes: Sequence[dict],
) -> None:
    """Build a seamless flared ramp, road-merge apron, or stone staircase from hub rim to `port`."""
    px, py, pz = float(port['point'][0]), float(port['point'][1]), float(port['point'][2])
    dx, dy = float(port['direction'][0]), float(port['direction'][1])
    dlen = math.hypot(dx, dy)
    if dlen <= 1e-6:
        return
    ux, uy = dx / dlen, dy / dlen
    nx, ny = -uy, ux

    port_total_w = float(port['width']) + 2.0 * float(port.get('sidewalk', 0.0))
    half_port = max(0.65, port_total_w * 0.5)
    is_highway_gate = port['target_end'] in ('INTERIOR_A', 'INTERIOR_B')
    half_hub = half_port if is_highway_gate else min(radius * 0.84, half_port + 0.24)

    # Start embedded 22cm inside the hub rim so there is zero hairline crack
    rim_start = max(0.30, radius - 0.22)
    s0 = (cx + ux * rim_start, cy + uy * rim_start)

    # Target point projects slightly past the port face (+0.18m collar overlap) so bridge/road
    # edges tuck cleanly into the portal without exposing any sliver or vertical wedge.
    rel_along = (px - cx) * ux + (py - cy) * uy
    rel_lat = (px - cx) * nx + (py - cy) * ny
    if port['target_kind'] == 'BRIDGE':
        target_along = max(rim_start + 0.45, rel_along + 0.16)
        target_z = pz + 0.015
    elif port['target_end'] in ('INTERIOR', 'INTERIOR_A', 'INTERIOR_B'):
        target_along = max(rim_start + 0.45, rel_along + 0.28)
        target_z = pz + 0.015
    else:
        target_along = max(rim_start + 0.45, rel_along + 0.22)
        target_z = pz + 0.015

    # Respect slight lateral offset of port center so apron aims dead-center at target
    end_pt = (cx + ux * target_along + nx * (rel_lat * 0.85), cy + uy * target_along + ny * (rel_lat * 0.85))
    off = math.hypot(px - cx, py - cy)
    if port['target_kind'] == 'BRIDGE' and off > 0.3 and abs(rel_lat) > 0.35:
        # The bridge does not aim at the hub centre (an oblique landing beside a
        # through road). Leaving the rim along the bridge direction would start the
        # apron far around the rim from the toe and run it diagonally across the
        # walkway. Leave the rim where the toe actually is instead.
        rx, ry = (px - cx) / off, (py - cy) / off
        start = max(0.30, min(rim_start, off - 0.25))
        s0 = (cx + rx * start, cy + ry * start)
        end_pt = (px + ux * 0.16, py + uy * 0.16)
        half_port *= 1.25
        half_hub = half_port
    span_len = math.hypot(end_pt[0] - s0[0], end_pt[1] - s0[1])
    if span_len < 0.25:
        return

    # Local unit axes along the actual portal vector s0 -> end_pt
    pux = (end_pt[0] - s0[0]) / span_len
    puy = (end_pt[1] - s0[1]) / span_len
    pnx, pny = -puy, pux

    dz = target_z - cz
    is_staircase = (
        port['target_kind'] == 'BRIDGE'
        and abs(dz) > 0.24
        and span_len >= 0.50
    )

    if is_staircase:
        # Crisp architectural stone steps bridging elevation drop cleanly onto bridge deck!
        n_steps = max(2, min(14, int(round(abs(dz) / 0.17))))
        for i in range(n_steps):
            t0 = i / n_steps
            t1 = (i + 1) / n_steps
            st_a = (s0[0] + pux * (span_len * t0), s0[1] + puy * (span_len * t0))
            st_b = (s0[0] + pux * (span_len * t1), s0[1] + puy * (span_len * t1))
            hw_a = half_hub + (half_port - half_hub) * t0
            hw_b = half_hub + (half_port - half_hub) * t1
            # Descending steps: each tread sits slightly lower; ascending steps: rises progressively
            step_z = cz + dz * ((i + 0.5) / n_steps) if dz > 0 else cz + dz * ((i + 1) / n_steps)
            mb.add_tapered_prism(
                st_a,
                st_b,
                hw_a,
                hw_b,
                base_z,
                step_z,
                base_z,
                step_z,
                top_role='sidewalk',
                side_role='retaining',
            )
            # Subtle stone nosing strip at the front edge of each tread
            nose_t0 = max(t0, t1 - (0.09 / max(span_len, 0.3)))
            na = (s0[0] + pux * (span_len * nose_t0), s0[1] + puy * (span_len * nose_t0))
            nhw_a = half_hub + (half_port - half_hub) * nose_t0
            mb.add_tapered_prism(
                na,
                st_b,
                nhw_a,
                hw_b,
                step_z - 0.04,
                step_z + 0.012,
                step_z - 0.04,
                step_z + 0.012,
                top_role='curb',
                side_role='curb',
            )

        # Flanking sloped masonry cheek walls + dark metal handrails along the stairs
        for side in (-1.0, 1.0):
            cw0 = (s0[0] + pnx * side * (half_hub + 0.11), s0[1] + pny * side * (half_hub + 0.11))
            cw1 = (end_pt[0] + pnx * side * (half_port + 0.11), end_pt[1] + pny * side * (half_port + 0.11))
            mb.add_quad_box_oriented(
                cw0,
                cw1,
                0.13,
                base_z,
                cz + 0.24,
                base_z,
                target_z + 0.24,
                top_role='curb',
                side_role='retaining',
            )
            # Sloped metal handrail + posts above cheek wall
            mb.add_quad_box_oriented(
                cw0,
                cw1,
                0.038,
                cz + 0.96,
                cz + 1.03,
                target_z + 0.96,
                target_z + 1.03,
                top_role='fence_metal_dark',
                side_role='fence_metal_dark',
            )
            mb.add_quad_box_oriented(
                cw0,
                cw1,
                0.028,
                cz + 0.56,
                cz + 0.61,
                target_z + 0.56,
                target_z + 0.61,
                top_role='fence_metal_dark',
                side_role='fence_metal_dark',
            )
            post_cnt = max(2, int(math.ceil(span_len / 1.4)) + 1)
            for k in range(post_cnt):
                tk = k / max(1, post_cnt - 1)
                ppx = cw0[0] + (cw1[0] - cw0[0]) * tk
                ppy = cw0[1] + (cw1[1] - cw0[1]) * tk
                ppz = cz + dz * tk
                mb.add_post(ppx, ppy, ppz + 0.20, ppz + 1.02, 0.07, 'fence_metal_dark')
        return

    # Smooth graded paved transition ramp / road-merge apron
    is_highway_gate = port['target_end'] in ('INTERIOR_A', 'INTERIOR_B')
    top_role = 'asphalt' if (is_highway_gate or (port['target_kind'] == 'ROAD' and style == 'ROUNDABOUT')) else deck_role
    segs = max(2, int(math.ceil(span_len / 1.5)))
    for i in range(segs):
        t0 = i / segs
        t1 = (i + 1) / segs
        a = (s0[0] + pux * (span_len * t0), s0[1] + puy * (span_len * t0))
        b = (s0[0] + pux * (span_len * t1), s0[1] + puy * (span_len * t1))
        hw_a = half_hub + (half_port - half_hub) * t0
        hw_b = half_hub + (half_port - half_hub) * t1
        # Smoothstep ease-in/out elevation profile so apron meets deck and road tangentially
        e0 = t0 * t0 * (3.0 - 2.0 * t0)
        e1 = t1 * t1 * (3.0 - 2.0 * t1)
        za = cz + dz * e0
        zb = cz + dz * e1
        mb.add_tapered_prism(
            a,
            b,
            hw_a,
            hw_b,
            base_z,
            za,
            base_z,
            zb,
            top_role=top_role,
            side_role='retaining',
            cap_start=(i == 0),
            cap_end=(i == segs - 1),
        )

    # Flanking tapered curb wings along the portal edges (flush low curb on highway pass-throughs)
    curb_h = 0.05 if (is_highway_gate or port['target_end'] == 'INTERIOR') else 0.14
    for side in (-1.0, 1.0):
        cw0 = (s0[0] + pnx * side * (half_hub + 0.08), s0[1] + pny * side * (half_hub + 0.08))
        cw1 = (end_pt[0] + pnx * side * (half_port + 0.08), end_pt[1] + pny * side * (half_port + 0.08))
        mb.add_quad_box_oriented(
            cw0,
            cw1,
            0.09,
            base_z,
            cz + curb_h,
            base_z,
            target_z + curb_h,
            top_role='curb',
            side_role='retaining',
        )
        # Add safety rail only on bridge portals or genuine canyon drop-offs (never blocking flat highway shoulders)
        mid_gz = _sample_ground_z(ground, strokes, (cw0[0] + cw1[0]) * 0.5, (cw0[1] + cw1[1]) * 0.5, cz)
        # A short level apron ends where the bridge's own railing begins; a second
        # stub rail there only doubles the posts.
        if span_len < 1.0 and abs(dz) <= 0.24 and port['target_kind'] == 'BRIDGE':
            continue
        if not is_highway_gate and (port['target_kind'] == 'BRIDGE' or ((cz + target_z) * 0.5 - mid_gz > 0.75)):
            mb.add_quad_box_oriented(
                cw0,
                cw1,
                0.035,
                cz + 0.92,
                cz + 0.99,
                target_z + 0.92,
                target_z + 0.99,
                top_role='fence_metal_dark',
                side_role='fence_metal_dark',
            )
            for tk in (0.0, 0.5, 1.0):
                ppx = cw0[0] + (cw1[0] - cw0[0]) * tk
                ppy = cw0[1] + (cw1[1] - cw0[1]) * tk
                ppz = cz + dz * tk
                mb.add_post(ppx, ppy, ppz + curb_h - 0.02, ppz + 0.98, 0.07, 'fence_metal_dark')


def _corner_run(a, da, b, db, target_radius: float, reach: float, steps: int = 6) -> list[tuple[float, float]]:
    """The edge of a joint from end-face corner `a` round to corner `b`, as `steps + 3` points.

    The two branches' edges run back from their end faces (against `da`, `db`). Where those lines
    meet, the corner between them is rounded: an outer corner as widely as the nearer end face
    allows, an inner one with a turning radius. Where they do not meet, the edge is straight.
    """
    count = steps + 3
    straight = [(a[0] + (b[0] - a[0]) * k / (count - 1), a[1] + (b[1] - a[1]) * k / (count - 1)) for k in range(count)]
    cross = da[0] * db[1] - da[1] * db[0]
    if abs(cross) < 0.09:
        return straight
    ex, ey = b[0] - a[0], b[1] - a[1]
    t = (ex * db[1] - ey * db[0]) / -cross
    s = (-da[0] * ey + da[1] * ex) / -cross
    if t < -1e-6 or s < -1e-6 or max(t, s) > reach:
        return straight
    x = (a[0] - da[0] * t, a[1] - da[1] * t)
    phi = math.acos(max(-1.0, min(1.0, da[0] * db[0] + da[1] * db[1])))
    if not math.radians(8) <= phi <= math.radians(172):
        return straight
    tangent = min(t, s)
    if cross > 0.0:
        # An inner corner (the paving wraps round it): a turning radius, no more.
        tangent = min(tangent, target_radius / math.tan(phi / 2.0))
    radius = tangent * math.tan(phi / 2.0)
    bx, by = da[0] + db[0], da[1] + db[1]
    norm = math.hypot(bx, by)
    centre = (x[0] + bx / norm * tangent / math.cos(phi / 2.0), x[1] + by / norm * tangent / math.cos(phi / 2.0))
    first = (x[0] + da[0] * tangent, x[1] + da[1] * tangent)
    last = (x[0] + db[0] * tangent, x[1] + db[1] * tangent)
    a0 = math.atan2(first[1] - centre[1], first[0] - centre[0])
    a1 = math.atan2(last[1] - centre[1], last[0] - centre[0])
    sweep = (a1 - a0 + math.pi) % math.tau - math.pi
    arc = [(centre[0] + math.cos(a0 + sweep * k / steps) * radius, centre[1] + math.sin(a0 + sweep * k / steps) * radius) for k in range(steps + 1)]
    return [(a[0], a[1])] + arc + [(b[0], b[1])]


def _corner_meets(a, da, b, db, reach: float) -> bool:
    """Whether the two edges of `_corner_run` meet in a corner (else the run is straight)."""
    cross = da[0] * db[1] - da[1] * db[0]
    if abs(cross) < 0.09:
        return False
    ex, ey = b[0] - a[0], b[1] - a[1]
    t = (ex * db[1] - ey * db[0]) / -cross
    s = (-da[0] * ey + da[1] * ex) / -cross
    if t < -1e-6 or s < -1e-6 or max(t, s) > reach:
        return False
    phi = math.acos(max(-1.0, min(1.0, da[0] * db[0] + da[1] * db[1])))
    return math.radians(8) <= phi <= math.radians(172)


def _simple_outline(points: Sequence[Sequence[float]]) -> bool:
    """A counter-clockwise outline whose edges do not cross each other."""
    # Points a rounding error apart are one point (an arc that starts on a mouth's corner).
    points = [q for index, q in enumerate(points) if math.dist(q[:2], points[index - 1][:2]) > 1e-6]
    count = len(points)
    if count < 3 or sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(points, list(points[1:]) + [points[0]])) <= 1e-6:
        return False

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    for i in range(count):
        p, q = points[i], points[(i + 1) % count]
        for j in range(i + 2, count):
            if (j + 1) % count == i:
                continue
            r, s = points[j], points[(j + 1) % count]
            if side(p, q, r) * side(p, q, s) < -1e-12 and side(r, s, p) * side(r, s, q) < -1e-12:
                return False
    return True


def _ear_triangles(points: Sequence[Sequence[float]]) -> list[tuple[int, int, int]] | None:
    """Triangles of a simple counter-clockwise outline (ear clipping), or None where that fails."""
    def area2(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    left = list(range(len(points)))
    triangles: list[tuple[int, int, int]] = []
    while len(left) > 3:
        for k in range(len(left)):
            i0, i1, i2 = left[k - 1], left[k], left[(k + 1) % len(left)]
            p, q, r = points[i0], points[i1], points[i2]
            turn = area2(p, q, r)
            if abs(turn) <= 1e-10:
                left.pop(k)
                break
            if turn < 0.0:
                continue
            # Another corner of the outline in or on this triangle (not one lying on its own corners).
            if any(
                min(area2(p, q, points[j]), area2(q, r, points[j]), area2(r, p, points[j])) >= -1e-10
                and min(math.dist(points[j][:2], c[:2]) for c in (p, q, r)) > 1e-9
                for j in left if j not in (i0, i1, i2)
            ):
                continue
            triangles.append((i0, i1, i2))
            left.pop(k)
            break
        else:
            return None
    if len(left) == 3 and abs(area2(points[left[0]], points[left[1]], points[left[2]])) > 1e-10:
        triangles.append((left[0], left[1], left[2]))
    return triangles


def _level_joint(mb: '_MeshBuilder', ports: Sequence[dict], port_z: Sequence[float], base_z: float, drivable, ground_z) -> bool:
    """Pave the ground between any number of branch ends that meet at one level, at any angle.

    Going round the joint, the left edge of each branch is led to the right edge of the next:
    straight where they face each other, round a corner where they turn. Roadways get one
    surface of asphalt from mouth to mouth; where they carry sidewalks, a raised band follows
    the outside of every turn, and a parapet or rail stands wherever the ground falls away
    below the joint. Returns False where the ends overlap so that no outline comes of it.
    """
    count = len(ports)
    branches = []
    for port, z in zip(ports, port_z):
        ux, uy = (float(v) for v in port.get('into', port['direction']))
        norm = math.hypot(ux, uy) or 1.0
        ux, uy = ux / norm, uy / norm
        # The end face, 20 cm under the start of the bridge or road.
        px, py = float(port['point'][0]) + ux * 0.20, float(port['point'][1]) + uy * 0.20
        walk = float(port.get('sidewalk', 0.0))
        outer = max(0.65, float(port['width']) * 0.5 + walk)
        inner = float(port['width']) * 0.5 if walk > 0.0 else outer
        branches.append({'p': (px, py), 'd': (ux, uy), 'n': (-uy, ux), 'outer': outer, 'inner': inner, 'z': float(z), 'port': port})
    cx = sum(b['p'][0] for b in branches) / count
    cy = sum(b['p'][1] for b in branches) / count
    branches.sort(key=lambda b: math.atan2(b['p'][1] + b['d'][1] * 2.0 - cy, b['p'][0] + b['d'][0] * 2.0 - cx))
    roadway = all(drivable(b['port']) for b in branches)
    banded = roadway and any(b['inner'] < b['outer'] - 1e-6 for b in branches)
    reach = 3.0 * max(b['outer'] for b in branches) + 8.0

    def corner(b, half, side):
        return (b['p'][0] + b['n'][0] * half * side, b['p'][1] + b['n'][1] * half * side)

    def climb(run):
        """How far along a run each of its points lies, 0 to 1 by distance: heights follow the ground covered, not the count of points."""
        lengths = [0.0]
        for v, w in zip(run, run[1:]):
            lengths.append(lengths[-1] + math.dist(v, w))
        return [0.0 if lengths[-1] <= 1e-9 else length / lengths[-1] for length in lengths]

    rings = {}
    for name in ('outer', 'inner') if banded else ('outer',):
        ring = []
        for index, b in enumerate(branches):
            nxt = branches[(index + 1) % count]
            # The roadway's edge turns where the outer edge turns, and runs straight where it does:
            # each choosing for itself can put the roadway outside the outline.
            turns = _corner_meets(corner(b, b['outer'], 1.0), b['d'], corner(nxt, nxt['outer'], -1.0), nxt['d'], reach)
            run = _corner_run(corner(b, b[name], 1.0), b['d'], corner(nxt, nxt[name], -1.0), nxt['d'], 1.5 if roadway else 0.6, reach if turns else -1.0)
            ring.append([(x, y, b['z'] + (nxt['z'] - b['z']) * part) for (x, y), part in zip(run, climb(run))])
        rings[name] = ring
    # Round the joint: each branch's mouth (right corner, left corner), then the run to the next.
    outline = [v for index, run in enumerate(rings['outer']) for v in [(*corner(branches[index], branches[index]['outer'], -1.0), branches[index]['z'])] + run[:-1]]
    if not _simple_outline(outline):
        return False
    lift = 0.012
    walk_top = 0.15 + lift
    surface = outline
    if banded:
        surface = [v for index, run in enumerate(rings['inner']) for v in [(*corner(branches[index], branches[index]['inner'], -1.0), branches[index]['z'])] + run[:-1]]
        if not _simple_outline(surface):
            banded, surface = False, outline
    triangles = _ear_triangles(surface)
    floor = _ear_triangles(outline)
    if triangles is None or floor is None:
        return False

    top = [mb.add_vert(x, y, z + lift) for x, y, z in surface]
    for i0, i1, i2 in triangles:
        mb.add_face((top[i0], top[i1], top[i2]), 'asphalt' if roadway else 'sidewalk')
    if banded:
        for outer_run, inner_run in zip(rings['outer'], rings['inner']):
            for (o0, o1), (i0, i1) in zip(zip(outer_run, outer_run[1:]), zip(inner_run, inner_run[1:])):
                if math.dist(o0[:2], o1[:2]) <= 1e-6 and math.dist(i0[:2], i1[:2]) <= 1e-6:
                    continue
                quad = [mb.add_vert(o0[0], o0[1], o0[2] + walk_top), mb.add_vert(o1[0], o1[1], o1[2] + walk_top),
                        mb.add_vert(i1[0], i1[1], i1[2] + walk_top), mb.add_vert(i0[0], i0[1], i0[2] + walk_top)]
                mb.add_face((quad[0], quad[1], quad[2]), 'sidewalk')
                mb.add_face((quad[0], quad[2], quad[3]), 'sidewalk')
                # The curb between band and roadway.
                low = [mb.add_vert(i0[0], i0[1], i0[2] + lift), mb.add_vert(i1[0], i1[1], i1[2] + lift)]
                mb.add_face((quad[2], low[1], low[0], quad[3]), 'curb')
    # Masonry underneath, closed all round and below. Along a turn it stands to the top of the
    # sidewalk band; across a mouth only where that branch has a sidewalk: over the roadway it
    # stops at the roadway, or it would stand as a step across the lanes.
    def wall(v, w, rise_v, rise_w):
        if math.dist(v[:2], w[:2]) > 1e-6:
            mb.add_face([mb.add_vert(v[0], v[1], base_z), mb.add_vert(w[0], w[1], base_z),
                         mb.add_vert(w[0], w[1], w[2] + rise_w), mb.add_vert(v[0], v[1], v[2] + rise_v)], 'retaining')

    for b, run in zip(branches, rings['outer']):
        if banded:
            face = [(*corner(b, half, side), b['z']) for half, side in ((b['outer'], -1.0), (b['inner'], -1.0), (b['inner'], 1.0), (b['outer'], 1.0))]
            wall(face[0], face[1], walk_top, walk_top)
            wall(face[1], face[2], lift, lift)
            wall(face[2], face[3], walk_top, walk_top)
        else:
            wall((*corner(b, b['outer'], -1.0), b['z']), (*corner(b, b['outer'], 1.0), b['z']), lift, lift)
        for v, w in zip(run, run[1:]):
            wall(v, w, walk_top if banded else lift, walk_top if banded else lift)
    bottom = [mb.add_vert(x, y, base_z) for x, y, _z in outline]
    for i0, i1, i2 in floor:
        mb.add_face((bottom[i0], bottom[i2], bottom[i1]), 'retaining')
    # Between two roadways the centre line is carried round the turn.
    if roadway and count == 2:
        first, second = branches
        centre = _corner_run(first['p'], first['d'], second['p'], second['d'], 1e6, reach, steps=10)

        def on_roadway(x, y, fallback):
            """Height of the roadway under a point: the line is painted on the asphalt as it is built."""
            for i0, i1, i2 in triangles:
                a, b2, c = surface[i0], surface[i1], surface[i2]
                den = (b2[1] - c[1]) * (a[0] - c[0]) + (c[0] - b2[0]) * (a[1] - c[1])
                if abs(den) < 1e-12:
                    continue
                u = ((b2[1] - c[1]) * (x - c[0]) + (c[0] - b2[0]) * (y - c[1])) / den
                v2 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / den
                if min(u, v2, 1.0 - u - v2) >= -1e-6:
                    return u * a[2] + v2 * b2[2] + (1.0 - u - v2) * c[2]
            return fallback

        # In pieces of a quarter metre, so it lies on every facet it crosses.
        fine = []
        for (x0, y0), (x1, y1) in zip(centre, centre[1:]):
            pieces = max(1, math.ceil(math.dist((x0, y0), (x1, y1)) / 0.25))
            fine.extend((x0 + (x1 - x0) * k / pieces, y0 + (y1 - y0) * k / pieces) for k in range(pieces))
        fine.append(centre[-1])
        line = [(x, y, on_roadway(x, y, first['z'] + (second['z'] - first['z']) * part) + lift + 0.008) for (x, y), part in zip(fine, climb(fine))]
        for v, w in zip(line, line[1:]):
            length = math.dist(v[:2], w[:2])
            if length <= 1e-4:
                continue
            ox, oy = -(w[1] - v[1]) / length * 0.045, (w[0] - v[0]) / length * 0.045
            quad = [mb.add_vert(v[0] - ox, v[1] - oy, v[2]), mb.add_vert(w[0] - ox, w[1] - oy, w[2]),
                    mb.add_vert(w[0] + ox, w[1] + oy, w[2]), mb.add_vert(v[0] + ox, v[1] + oy, v[2])]
            mb.add_face(quad, 'marking')
    # A guard along each side where the ground falls away below the joint.
    for index, run in enumerate(rings['outer']):
        b, nxt = branches[index], branches[(index + 1) % count]
        middle = run[len(run) // 2]
        # A stub shorter than a stride only doubles the posts of the bridge's own railing.
        if sum(math.dist(v[:2], w[:2]) for v, w in zip(run, run[1:])) < 1.0:
            continue
        if middle[2] - ground_z(middle[0], middle[1], middle[2]) <= 0.75:
            continue
        foot = walk_top if banded else lift
        for v, w in zip(run, run[1:]):
            length = math.dist(v[:2], w[:2])
            if length <= 0.05:
                continue
            # Set in from the edge, on the paved side (the outline runs counter-clockwise).
            inx, iny = -(w[1] - v[1]) / length, (w[0] - v[0]) / length
            p0 = (v[0] + inx * 0.125, v[1] + iny * 0.125)
            p1 = (w[0] + inx * 0.125, w[1] + iny * 0.125)
            if roadway:
                mb.add_quad_box_oriented(p0, p1, 0.125, v[2] + foot, v[2] + foot + 0.7, w[2] + foot, w[2] + foot + 0.7, top_role='retaining', side_role='retaining')
            mb.add_quad_box_oriented(p0, p1, 0.035, v[2] + foot + 0.98, v[2] + foot + 1.05, w[2] + foot + 0.98, w[2] + foot + 1.05, top_role='fence_metal_dark', side_role='fence_metal_dark')
            mb.add_post(p0[0], p0[1], v[2] + foot + (0.7 if roadway else 0.0), v[2] + foot + 1.0, 0.07, 'fence_metal_dark')
        mb.add_post(p1[0], p1[1], run[-1][2] + foot + (0.7 if roadway else 0.0), run[-1][2] + foot + 1.0, 0.07, 'fence_metal_dark')
    return True


def geometry(data: dict, hub: dict) -> dict:
    """Generate complete watertight 3D `ENV_MESH` geometry for a Modular Connection Hub."""
    validate_record(hub)
    hid = hub['hub_id']
    gid = hub['ground_id']
    rid = hub['region_id']
    ground = data['grounds'][gid]
    strokes = [st for st in data.get('strokes', ()) if st.get('ground_id') == gid]

    cx, cy, cz = float(hub['center'][0]), float(hub['center'][1]), float(hub['center'][2])
    radius = float(hub['radius'])
    style = hub['style']
    deck_role = hub['material']
    ports = hub.get('ports', [])
    # Slight +1.5cm architectural wearing-course lift prevents z-fighting on overlapping road surfaces
    cz_deck = cz + 0.015

    # Sample terrain around perimeter and port points so foundation skirt ALWAYS embeds solidly
    n_sides = 24
    ring_xy: list[tuple[float, float]] = []
    ring_gz: list[float] = []
    min_z = cz - 2.0
    for i in range(n_sides):
        ang = i * math.tau / n_sides
        rx = cx + math.cos(ang) * radius
        ry = cy + math.sin(ang) * radius
        ring_xy.append((rx, ry))
        gz = _sample_ground_z(ground, strokes, rx, ry, cz - 1.5)
        ring_gz.append(gz)
        min_z = min(min_z, gz)
    for port in ports:
        pt = port['point']
        min_z = min(min_z, float(pt[2]), _sample_ground_z(ground, strokes, pt[0], pt[1], pt[2]))

    base_z = min(cz - max(2.2, radius * 0.45), min_z - 1.8)

    mb = _MeshBuilder()

    # A level bridge meeting the side of a through road needs no plaza. A disc on
    # the carriageway with curbs, gate posts and rails only clutters the shoulder;
    # the joint is a plain landing pad from the road edge to the bridge toe.
    through = [p for p in ports if p['target_end'] in ('INTERIOR_A', 'INTERIOR_B')]
    bridge_ports = [p for p in ports if p['target_kind'] == 'BRIDGE']
    other_roads = [p for p in ports if p['target_kind'] == 'ROAD' and p not in through]

    def _drivable(port: dict) -> bool:
        """Cars use this branch: a road, or a bridge that carries a road (recorded on its port)."""
        return port['target_kind'] == 'ROAD' or bool(port.get('paved'))

    def _flush_with_road(port: dict) -> bool:
        # On a sloping road, or beside a sidewalk, the landing is level when it is flush
        # with the road surface where its toe is, not when it equals the hub centre height.
        from building_creator.generators.bridges import road_landing_height
        anchor = float(port.get('anchor_z', port['point'][2]))
        if abs(anchor - cz) <= 0.30:
            return True
        ref = {'width': float(port['width']), 'sidewalk': float(port.get('sidewalk', 0.0)), 'ground_id': gid, 'frame_id': hub['frame_id']}
        road_z = road_landing_height(data, ref, port['point'])
        if road_z is None:
            return False
        # As the road is laid, or as its record alone gives it (an older landing).
        return abs(anchor - road_z) <= 0.06 or abs(anchor - road_landing_height(data, ref, port['point'], laid=False)) <= 0.06

    if (
        len(through) >= 2
        and bridge_ports
        and all(_flush_with_road(p) for p in bridge_ports)
        # Road ends meeting the through road here belong to its junction, not to this joint.
        and all(abs(float(p.get('anchor_z', p['point'][2])) - cz) <= 0.30 for p in other_roads)
    ):
        tx, ty = float(through[0]['direction'][0]), float(through[0]['direction'][1])
        tlen = math.hypot(tx, ty) or 1.0
        tx, ty = tx / tlen, ty / tlen
        half_road = float(through[0]['width']) * 0.5 + float(through[0].get('sidewalk', 0.0))
        for port in bridge_ports:
            px, py, pz = (float(v) for v in port['point'])
            ux, uy = float(port['direction'][0]), float(port['direction'][1])
            ulen = math.hypot(ux, uy) or 1.0
            ux, uy = ux / ulen, uy / ulen
            side = (px - cx) * (-ty) + (py - cy) * tx
            sign = 1.0 if side >= 0.0 else -1.0
            nx, ny = -ty * sign, tx * sign
            joint = port.get('joint')
            if joint:
                # The bridge's own deck reaches the road here, rounded corners and all. What is
                # left for the hub is the masonry under it and the ramp into the gutter.
                for outline in joint['supports']:
                    floor = min(base_z, min(_sample_ground_z(ground, strokes, v[0], v[1], v[2]) for v in outline) - 1.0)
                    mb.add_prism(outline, floor, top_role='retaining', side_role='retaining')
                if joint.get('ramp'):
                    mb.add_prism(joint['ramp'], min(v[2] for v in joint['ramp']) - 0.12, top_role='asphalt', side_role='asphalt')
                continue
            half_port = max(0.65, float(port['width']) * 0.5 + float(port.get('sidewalk', 0.0)))
            top = pz + 0.012
            paving = 'asphalt' if _drivable(port) else 'sidewalk'
            # Exactly the ground between the road and the bridge's end face: each corner of the
            # end face, and the point 25 cm inside the road edge straight across from it. A
            # bridge arriving at an angle gets a wedge. (A box squared to the road also covered
            # the deck itself, and stood above it wherever the deck dipped away from the road.)
            face = []
            for lateral in (half_port, -half_port):
                fx, fy = px - uy * lateral, py + ux * lateral
                out = (fx - cx) * nx + (fy - cy) * ny
                face.append((fx, fy, out))
            curb = [(fx - nx * max(0.0, out - half_road + 0.25), fy - ny * max(0.0, out - half_road + 0.25)) for fx, fy, out in face]
            mb.add_prism(
                [(curb[0][0], curb[0][1], top), (curb[1][0], curb[1][1], top), (face[1][0], face[1][1], top), (face[0][0], face[0][1], top)],
                base_z, top_role=paving, side_role='retaining',
            )
            walk = float(through[0].get('sidewalk', 0.0))
            if paving == 'asphalt' and walk > 0.0:
                # A driveway across the sidewalk: from the carriageway edge up to the landing.
                low = top - 0.15 + 0.01
                lane = [(x - nx * (walk - 0.25 + 0.05), y - ny * (walk - 0.25 + 0.05)) for x, y in curb]
                mb.add_prism(
                    [(lane[0][0], lane[0][1], low), (lane[1][0], lane[1][1], low), (curb[1][0], curb[1][1], top), (curb[0][0], curb[0][1], top)],
                    base_z, top_role='asphalt', side_role='retaining',
                )
        return mb.build(hub_id=hid, style=style, region_id=rid, ground_id=gid)

    # Ends that already meet at one level (bridge to bridge on open ground, a road
    # starting at a bridge landing, roads branching from a joint) need only the ground
    # between their end faces paved. A roundabout is an explicit request for the disc.
    port_z = [float(p.get('anchor_z', p['point'][2])) for p in ports]
    spread = max(port_z) - min(port_z) if port_z else 0.0
    # Ends a gentle slope apart are joined like ends at one level: the paving between them
    # carries the difference (a road cut back to its mouth stands higher than where it ended).
    gentle = all(
        abs(za - zb) <= max(0.30, 0.10 * math.dist(a['point'][:2], b['point'][:2]))
        for i, (a, za) in enumerate(zip(ports, port_z)) for b, zb in list(zip(ports, port_z))[i + 1:]
    )
    if not through and len(ports) >= 2 and style != 'ROUNDABOUT' and spread > 0.30 and gentle:
        if _level_joint(mb, ports, port_z, base_z, _drivable, lambda x, y, z: _sample_ground_z(ground, strokes, x, y, z)):
            return mb.build(hub_id=hid, style=style, region_id=rid, ground_id=gid)
        mb = _MeshBuilder()
    if not through and len(ports) >= 2 and style != 'ROUNDABOUT' and spread <= 0.30:
        if _level_joint(mb, ports, port_z, base_z, _drivable, lambda x, y, z: _sample_ground_z(ground, strokes, x, y, z)):
            return mb.build(hub_id=hid, style=style, region_id=rid, ground_id=gid)
        # Ends that overlap so that no outline comes of them: the plain pad between their corners.
        mb = _MeshBuilder()
        corners = []
        for port, z in zip(ports, port_z):
            px, py = float(port['point'][0]), float(port['point'][1])
            ux, uy = float(port['direction'][0]), float(port['direction'][1])
            ulen = math.hypot(ux, uy) or 1.0
            ux, uy = ux / ulen, uy / ulen
            half = max(0.65, float(port['width']) * 0.5 + float(port.get('sidewalk', 0.0)))
            # The end face itself, and 20 cm under the start of the bridge or road.
            for along in (0.0, 0.20):
                for side in (-1.0, 1.0):
                    corners.append((px + ux * along - uy * side * half, py + uy * along + ux * side * half, z + 0.012))
        outline = _convex_outline(corners)
        if len(outline) >= 3:
            role = 'asphalt' if all(_drivable(p) for p in ports) else 'sidewalk'
            mid = mb.add_vert(
                sum(v[0] for v in outline) / len(outline),
                sum(v[1] for v in outline) / len(outline),
                sum(v[2] for v in outline) / len(outline),
            )
            low = mb.add_vert(mb.vertices[mid][0], mb.vertices[mid][1], base_z)
            top = [mb.add_vert(*v) for v in outline]
            bottom = [mb.add_vert(v[0], v[1], base_z) for v in outline]
            for i in range(len(outline)):
                j = (i + 1) % len(outline)
                mb.add_face((mid, top[i], top[j]), role)
                mb.add_face((bottom[i], bottom[j], top[j], top[i]), 'retaining')
                mb.add_face((low, bottom[j], bottom[i]), 'retaining')
            return mb.build(hub_id=hid, style=style, region_id=rid, ground_id=gid)

    # 1. Main circular/24-gon paved deck + deep stone retaining foundation skirt
    top_center = mb.add_vert(cx, cy, cz_deck)
    bot_center = mb.add_vert(cx, cy, base_z)
    top_ring = [mb.add_vert(x, y, cz_deck) for x, y in ring_xy]
    lip_ring = [mb.add_vert(cx + (x - cx) * 1.03, cy + (y - cy) * 1.03, cz_deck - 0.14) for x, y in ring_xy]
    bot_ring = [mb.add_vert(cx + (x - cx) * 1.05, cy + (y - cy) * 1.05, base_z) for x, y in ring_xy]

    for i in range(n_sides):
        j = (i + 1) % n_sides
        # Top paved fan
        mb.add_face((top_center, top_ring[i], top_ring[j]), deck_role)
        # Beveled coping apron
        mb.add_face((top_ring[i], lip_ring[i], lip_ring[j], top_ring[j]), 'curb')
        # Deep battered retaining wall skirt
        mb.add_face((lip_ring[i], bot_ring[i], bot_ring[j], lip_ring[j]), 'retaining')
        # Watertight bottom cap
        mb.add_face((bot_center, bot_ring[j], bot_ring[i]), 'retaining')

    # 2. Style-specific decorative centerpiece
    if style == 'ROUNDABOUT' and radius >= 2.2:
        island_r = radius * 0.38
        island_z = cz + 0.18
        ic = mb.add_vert(cx, cy, island_z)
        ib = [mb.add_vert(cx + math.cos(i * math.tau / n_sides) * island_r, cy + math.sin(i * math.tau / n_sides) * island_r, cz - 0.02) for i in range(n_sides)]
        it = [mb.add_vert(cx + math.cos(i * math.tau / n_sides) * (island_r - 0.10), cy + math.sin(i * math.tau / n_sides) * (island_r - 0.10), island_z) for i in range(n_sides)]
        for i in range(n_sides):
            j = (i + 1) % n_sides
            mb.add_face((ic, it[i], it[j]), 'sidewalk')
            mb.add_face((ib[i], ib[j], it[j], it[i]), 'curb')
        # Central stone bollard/pedestal
        mb.add_post(cx, cy, island_z - 0.02, island_z + 0.65, min(0.55, island_r * 0.45), 'curb')
    elif style == 'PLAZA':
        # Subtle stone coping border ring inlaid at 78% radius
        r_in = radius * 0.74
        r_out = radius * 0.84
        z_inlay = cz + 0.008
        in_ring = [mb.add_vert(cx + math.cos(i * math.tau / n_sides) * r_in, cy + math.sin(i * math.tau / n_sides) * r_in, z_inlay) for i in range(n_sides)]
        out_ring = [mb.add_vert(cx + math.cos(i * math.tau / n_sides) * r_out, cy + math.sin(i * math.tau / n_sides) * r_out, z_inlay) for i in range(n_sides)]
        for i in range(n_sides):
            j = (i + 1) % n_sides
            mb.add_face((in_ring[i], out_ring[i], out_ring[j], in_ring[j]), 'curb')

    # 3. Determine open angular gates for every connected port
    open_sectors: list[tuple[float, float, bool]] = []
    for port in ports:
        dx, dy = float(port['direction'][0]), float(port['direction'][1])
        ang = math.atan2(dy, dx)
        port_w = float(port['width']) + 2.0 * float(port.get('sidewalk', 0.0))
        is_highway = port['target_end'] in ('INTERIOR_A', 'INTERIOR_B')
        pad = 0.42 if is_highway else 0.25
        half_ang = min(math.pi * 0.46, math.atan2(port_w * 0.55 + pad, max(0.8, radius)))
        # A bridge that meets the rim off-axis (an oblique landing beside a through
        # road) arrives where its toe is, not where its direction would leave the
        # centre. Open the rim there, wider for the slanted end face, so no curb,
        # rail or gate post is left standing in the walkway.
        off_x, off_y = float(port['point'][0]) - cx, float(port['point'][1]) - cy
        off = math.hypot(off_x, off_y)
        if port['target_kind'] == 'BRIDGE' and off > 0.3:
            toe_ang = math.atan2(off_y, off_x)
            slant = abs(math.sin(_wrap_angle_diff(ang, toe_ang)))
            ang = toe_ang
            half_ang = min(math.pi * 0.46, half_ang * (1.0 + 0.8 * slant) + 0.5 * (math.tau / n_sides))
        open_sectors.append((ang, half_ang, port['target_kind'] == 'BRIDGE'))

    def _is_seg_open(seg_idx: int) -> bool:
        mid_ang = (seg_idx + 0.5) * math.tau / n_sides
        return any(abs(_wrap_angle_diff(mid_ang, p_ang)) <= h_ang for p_ang, h_ang, _ in open_sectors)

    def _near_bridge_gate(ang: float) -> bool:
        return any(
            is_br and abs(_wrap_angle_diff(ang, p_ang)) <= h_ang + (math.tau / n_sides) * 1.25
            for p_ang, h_ang, is_br in open_sectors
        )

    closed_flags = [not _is_seg_open(i) for i in range(n_sides)]

    # 4. Perimeter raised curbs, drop-off railings & bridgehead entrance bollards
    curb_r = max(0.5, radius - 0.14)
    for i in range(n_sides):
        if not closed_flags[i]:
            continue
        j = (i + 1) % n_sides
        a0 = i * math.tau / n_sides
        a1 = j * math.tau / n_sides
        p0 = (cx + math.cos(a0) * curb_r, cy + math.sin(a0) * curb_r)
        p1 = (cx + math.cos(a1) * curb_r, cy + math.sin(a1) * curb_r)
        mb.add_quad_box_oriented(
            p0,
            p1,
            0.13,
            cz - 0.03,
            cz + 0.15,
            cz - 0.03,
            cz + 0.15,
            top_role='curb',
            side_role='curb',
        )
        # Safety railing ONLY on genuine cliff drop-offs (>0.75m above terrain)
        drop = cz - min(ring_gz[i], ring_gz[j])
        if drop > 0.75:
            mb.add_quad_box_oriented(
                p0,
                p1,
                0.038,
                cz + 0.98,
                cz + 1.05,
                cz + 0.98,
                cz + 1.05,
                top_role='fence_metal_dark',
                side_role='fence_metal_dark',
            )
            mb.add_quad_box_oriented(
                p0,
                p1,
                0.028,
                cz + 0.56,
                cz + 0.61,
                cz + 0.56,
                cz + 0.61,
                top_role='fence_metal_dark',
                side_role='fence_metal_dark',
            )
            if i % 2 == 0 or not closed_flags[(i - 1) % n_sides]:
                mb.add_post(p0[0], p0[1], cz + 0.14, cz + 1.04, 0.075, 'fence_metal_dark', yaw=a0)
            if not closed_flags[(i + 1) % n_sides]:
                mb.add_post(p1[0], p1[1], cz + 0.14, cz + 1.04, 0.075, 'fence_metal_dark', yaw=a1)

        # Architectural stone entrance bollards flanking bridge gateways (never jutting into flat road shoulders!)
        prev_closed = closed_flags[(i - 1) % n_sides]
        next_closed = closed_flags[(i + 1) % n_sides]
        # A hub that a road passes straight through is a road widening, not a plaza:
        # gate posts there would stand on the shoulders of the through road.
        plaza_gates = style == 'PLAZA' and not any(p['target_end'] in ('INTERIOR_A', 'INTERIOR_B') for p in ports)
        if not prev_closed and (_near_bridge_gate(a0) or plaza_gates):
            mb.add_post(p0[0], p0[1], cz - 0.02, cz + 0.78, 0.26, 'curb', yaw=a0)
            mb.add_post(p0[0], p0[1], cz + 0.78, cz + 0.85, 0.30, 'retaining', yaw=a0)
        if not next_closed and (_near_bridge_gate(a1) or plaza_gates):
            mb.add_post(p1[0], p1[1], cz - 0.02, cz + 0.78, 0.26, 'curb', yaw=a1)
            mb.add_post(p1[0], p1[1], cz + 0.78, cz + 0.85, 0.30, 'retaining', yaw=a1)

    # 5. Seamless 3D transition aprons / staircases for every connected port
    for port in ports:
        _build_port_transition(
            mb,
            cx,
            cy,
            cz_deck,
            radius,
            base_z,
            port,
            style,
            deck_role,
            ground,
            strokes,
        )

    return mb.build(hub_id=hid, style=style, region_id=rid, ground_id=gid)
