"""Cap a convex generated solid at an explicit vertical half-plane, without bpy."""
import math
from building_creator.core.fence_seams import distance


def clipped(mesh, clip):
    vertices = mesh['vertices']; values = [distance(clip, p) for p in vertices]
    if all(v >= -1e-12 for v in values):
        return mesh
    if not any(v > 1e-12 for v in values):
        return {**mesh, 'vertices': [], 'faces': []}
    points = [list(v) for v in vertices]; crossings = {}; cap = set(); faces = []
    def crossing(i, j):
        if abs(values[i]) <= 1e-12:
            cap.add(i); return i
        if abs(values[j]) <= 1e-12:
            cap.add(j); return j
        key = tuple(sorted((i, j)))
        if key not in crossings:
            t = values[i]/(values[i]-values[j])
            q = [vertices[i][k]+t*(vertices[j][k]-vertices[i][k]) for k in range(3)]
            crossings[key] = len(points); points.append(q)
        index = crossings[key]; cap.add(index); return index
    for face in mesh['faces']:
        out = []
        for i, j in zip(face, face[1:]+face[:1]):
            inside_i, inside_j = values[i] >= -1e-12, values[j] >= -1e-12
            if inside_i: out.append(i)
            if inside_i != inside_j: out.append(crossing(i, j))
        out = list(dict.fromkeys(out))
        if len(out) >= 3: faces.append(out)
    if len(cap) >= 3:
        a, b = clip['a'], clip['b']; u = [b[k]-a[k] for k in (0, 1)]; length = math.hypot(*u); u = [v/length for v in u]
        center = [sum(points[i][k] for i in cap)/len(cap) for k in range(3)]
        # u cross +Z is the outward normal for the left/interior half-plane.
        ordered = sorted(cap, key=lambda i: math.atan2(points[i][2]-center[2], sum((points[i][k]-center[k])*u[k] for k in (0, 1))))
        if clip['sign'] < 0: ordered.reverse()
        faces.append(ordered)
    used = sorted({i for face in faces for i in face}); remap = {v: i for i, v in enumerate(used)}
    return {**mesh, 'vertices': [points[i] for i in used], 'faces': [[remap[i] for i in f] for f in faces]}
