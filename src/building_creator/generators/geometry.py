"""Pure deterministic mesh construction; vertices are in component-local meters."""
import math


def box(size, center=(0, 0, 0), material='wall'):
    x, y, z = (v / 2 for v in size)
    vertices = [[center[0]+a*x, center[1]+b*y, center[2]+c*z]
                for a, b, c in [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
                                (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]]
    return {'vertices': vertices, 'faces': [[0,3,2,1],[4,5,6,7],[0,1,5,4],
            [1,2,6,5],[2,3,7,6],[3,0,4,7]], 'material': material}


def prism(polygon, bottom, top, material='wall'):
    if len(polygon) < 3 or top <= bottom:
        raise ValueError('Invalid footprint prism')
    n = len(polygon)
    area = sum(polygon[i][0]*polygon[(i+1)%n][1]-polygon[(i+1)%n][0]*polygon[i][1] for i in range(n))
    if abs(area) < 1e-8:
        raise ValueError('Degenerate footprint')
    if area < 0:
        polygon = list(reversed(polygon))
    vertices = [[x,y,z] for z in (bottom,top) for x,y in polygon]
    return {'vertices': vertices, 'faces': [list(reversed(range(n))), list(range(n,2*n))] +
            [[i,(i+1)%n,(i+1)%n+n,i+n] for i in range(n)], 'material': material}


def tube(points, radius, material='metal', sides=8):
    if radius <= 0 or len(points) < 2:
        raise ValueError('Invalid route dimensions')
    vertices, faces = [], []
    for a, b in zip(points, points[1:]):
        d = [b[i]-a[i] for i in range(3)]
        length = math.sqrt(sum(v*v for v in d))
        if length < 1e-8:
            continue
        d = [v/length for v in d]
        ref = (0,0,1) if abs(d[2]) < .9 else (0,1,0)
        u = [d[1]*ref[2]-d[2]*ref[1],d[2]*ref[0]-d[0]*ref[2],d[0]*ref[1]-d[1]*ref[0]]
        norm = math.sqrt(sum(v*v for v in u))
        u = [v/norm for v in u]
        v = [d[1]*u[2]-d[2]*u[1],d[2]*u[0]-d[0]*u[2],d[0]*u[1]-d[1]*u[0]]
        start = len(vertices)
        for p in (a,b):
            for k in range(sides):
                angle = k*math.tau/sides
                vertices.append([p[i]+radius*(math.cos(angle)*u[i]+math.sin(angle)*v[i]) for i in range(3)])
        faces.extend([[start+k,start+(k+1)%sides,start+(k+1)%sides+sides,start+k+sides] for k in range(sides)])
        faces.extend([list(reversed(range(start,start+sides))),list(range(start+sides,start+2*sides))])
    return {'vertices': vertices, 'faces': faces, 'material': material}


def combine(parts):
    vertices, faces, materials, face_materials = [], [], [], []
    for part in parts:
        offset = len(vertices)
        vertices.extend(part['vertices'])
        faces.extend([[i+offset for i in face] for face in part['faces']])
        if 'material' in part:
            material = part['material']
            if material not in materials:materials.append(material)
            face_materials.extend([materials.index(material)] * len(part['faces']))
        else:
            mapping=[]
            for material in part['materials']:
                if material not in materials:materials.append(material)
                mapping.append(materials.index(material))
            face_materials.extend(mapping[i] for i in part['face_materials'])
    return {'kind': 'MESH', 'vertices': vertices, 'faces': faces,
            'materials': materials, 'face_materials': face_materials}
