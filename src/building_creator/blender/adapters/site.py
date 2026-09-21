"""Read-only conversion of a planar source boundary into Blueprint footprint data."""
from collections import Counter, defaultdict
import math

import bpy
from mathutils.geometry import interpolate_bezier

from building_creator.blender.adapters.execution import main_thread
from building_creator.core.values import digest
from building_creator.generators.site.footprint import validate_polygon


def _mesh_loop(mesh, matrix):
    uses=Counter()
    for face in mesh.polygons:
        vertices=list(face.vertices)
        uses.update(tuple(sorted((a,b))) for a,b in zip(vertices,vertices[1:]+vertices[:1]))
    if any(count>2 for count in uses.values()):
        raise ValueError('Site mesh has non-manifold edges')
    edges=[tuple(edge.vertices) for edge in mesh.edges if uses[tuple(sorted(edge.vertices))] in (0,1)]
    if not edges:
        raise ValueError('Site mesh requires one open surface boundary or a closed wire loop')
    neighbours=defaultdict(list)
    for a,b in edges:
        neighbours[a].append(b); neighbours[b].append(a)
    if any(len(adjacent)!=2 for adjacent in neighbours.values()):
        raise ValueError('Site boundary must be a closed loop without branches')
    start=min(neighbours,key=lambda index:tuple(matrix@mesh.vertices[index].co))
    sequence=[start]; previous=None; current=start
    while True:
        choices=[index for index in neighbours[current] if index!=previous]
        following=min(choices,key=lambda index:tuple(matrix@mesh.vertices[index].co))
        if following==start:
            break
        if following in sequence or len(sequence)>=4096:
            raise ValueError('Site boundary is invalid or exceeds the 4096-point limit')
        sequence.append(following); previous,current=current,following
    if len(sequence)!=len(neighbours):
        raise ValueError('Site boundary must contain one loop; holes and disconnected islands are unsupported')
    return [matrix@mesh.vertices[index].co for index in sequence]


def capture_site_boundary(source_object, *, tolerance=1e-4):
    """Return validated world-XY polygon plus observational source/elevation metadata.

    Source height is explicitly recorded; footprint authoring projects to the
    building's ground plane. Source data and transforms are never changed.
    """
    main_thread()
    if source_object is None or source_object.type not in ('MESH','CURVE'):
        raise ValueError('Select a mesh boundary or a closed Poly/Bezier curve')
    if not math.isfinite(tolerance) or tolerance<=0:
        raise ValueError('Site tolerance must be positive and finite')
    matrix=source_object.matrix_world.copy()
    if source_object.type=='MESH':
        evaluated=source_object.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh=evaluated.to_mesh()
        try:
            points=_mesh_loop(mesh,evaluated.matrix_world)
        finally:
            evaluated.to_mesh_clear()
    else:
        if len(source_object.data.splines)!=1:
            raise ValueError('Site curve must contain exactly one closed spline')
        spline=source_object.data.splines[0]
        if not spline.use_cyclic_u:
            raise ValueError('Site curve must be closed / 대지 경계 커브는 닫힌 커브여야 합니다 (Edit Mode > Toggle Cyclic)')
        if spline.type=='POLY':
            points=[matrix@point.co.xyz for point in spline.points]
        elif spline.type=='BEZIER':
            anchors=list(spline.bezier_points)
            # Site authoring needs a stable footprint, not render-resolution tessellation.
            # Bound Bezier sampling so a default circle does not become dozens of tiny facades.
            steps=max(2,min(5,source_object.data.resolution_u+1))
            if len(anchors)*(steps-1)>4096:
                raise ValueError('Site curve sampling exceeds the 4096-point limit')
            points=[]
            for a,b in zip(anchors,anchors[1:]+anchors[:1]):
                points.extend(matrix@point for point in interpolate_bezier(a.co,a.handle_right,b.handle_left,b.co,steps)[:-1])
        else:
            raise ValueError('Site curves currently require Poly or Bezier splines')
    cleaned=[]
    for point in points:
        if not all(math.isfinite(value) for value in point):
            raise ValueError('Site boundary contains non-finite coordinates')
        if not cleaned or (point-cleaned[-1]).length>1e-6:
            cleaned.append(point)
    if len(cleaned)>1 and (cleaned[0]-cleaned[-1]).length<=1e-6:
        cleaned.pop()
    if not cleaned or max(point.z for point in cleaned)-min(point.z for point in cleaned)>tolerance:
        raise ValueError('Site boundary must be planar and parallel to the ground plane')
    polygon=validate_polygon([[point.x,point.y] for point in cleaned])
    width=max(point[0] for point in polygon)-min(point[0] for point in polygon)
    depth=max(point[1] for point in polygon)-min(point[1] for point in polygon)
    return {'polygon':polygon,'width':width,'depth':depth,
            'source':{'kind':source_object.type,'boundary_hash':digest(polygon),
                      'source_elevation':sum(point.z for point in cleaned)/len(cleaned),
                      'projection':'WORLD_XY_TO_BUILDING_GROUND'}}
