"""Read-only ground discovery; object names are labels, never binding identities."""
from mathutils import Vector
import math
from building_creator.core.environment import ground_choice


def coverage(scene,obj,footprint,spacing=2.):
    """Read-only, evaluated surface sampling for an explicit external reference.

    A bounding box alone also covers holes, islands and roofs with missing faces.
    Keep the candidate visible on failure, never replace it with a generated floor.
    """
    from mathutils.bvhtree import BVHTree
    from building_creator.core.environment import bounds_of,polygon_distance
    graph=scene.view_layers[0].depsgraph
    evaluated=obj.evaluated_get(graph);mesh=evaluated.to_mesh()
    try:
        vertices=[evaluated.matrix_world@v.co for v in mesh.vertices]
        if not vertices:return {'covered':False,'missing':list(footprint),'samples':0}
        tree=BVHTree.FromPolygons(vertices,[list(p.vertices) for p in mesh.polygons])
        top=max(v.z for v in vertices)+1;length=top-min(v.z for v in vertices)+2
        x0,y0,x1,y1=bounds_of(footprint)
        nx,ny=max(1,math.ceil((x1-x0)/spacing)),max(1,math.ceil((y1-y0)/spacing))
        points=list(footprint)+[[(x0+(i+.5)*(x1-x0)/nx),(y0+(j+.5)*(y1-y0)/ny)] for i in range(nx) for j in range(ny)]
        missing=[];count=0
        for x,y,*_ in points:
            if polygon_distance(x,y,footprint)>1e-7:continue
            count+=1
            point,normal,_,_=tree.ray_cast(Vector((x,y,top)),Vector((0,0,-1)),length)
            if point is None or normal.z<.25:missing.append([x,y])
        return {'covered':not missing,'missing':missing[:32],'samples':count,'spacing':spacing}
    finally:evaluated.to_mesh_clear()


def candidates(scene):
    result = []
    for obj in scene.objects:
        if obj.type != 'MESH' or obj.hide_render or any(obj.get(k) for k in
                ('bc_building_id', 'bc_city_placement_id', 'bc_city_preview', 'bc_water_surface')):
            continue
        # Terrain belonging to this document is selected through its ground ID.
        if obj.get('bc_environment_id'):
            continue
        points = [obj.matrix_world@Vector(v) for v in obj.bound_box]
        lo = [min(p[i] for p in points) for i in range(3)]
        hi = [max(p[i] for p in points) for i in range(3)]
        if max(hi[0]-lo[0], hi[1]-lo[1]) < 2 or hi[2]-lo[2] > max(hi[0]-lo[0], hi[1]-lo[1])*.4:
            continue
        normal_matrix = obj.matrix_world.to_3x3().inverted().transposed()
        area = sum(p.area for p in obj.data.polygons)
        upwards = sum(p.area for p in obj.data.polygons if (normal_matrix@p.normal).normalized().z > .45)
        if not area or upwards < area*.45:
            continue
        result.append({'object_id': obj.get('bc_ground_id') or str(obj.as_pointer()),
                       'bounds': [lo[0],lo[1],hi[0],hi[1]], 'label': obj.name, 'object': obj})
    return result


def decide(scene, footprint, selected=None):
    items = candidates(scene)
    explicit = (selected.get('bc_ground_id') or str(selected.as_pointer())) if selected else None
    decision = ground_choice(footprint, items, explicit)
    if decision['action']=='USE':
        sampled=coverage(scene,selected,footprint)
        decision['coverage']=sampled
        if not sampled['covered']:
            decision.update(action='OUTSIDE',reason='지정된 지면 내부에 빈 공간 또는 접지할 수 없는 면이 있습니다.')
    decision['labels'] = [g['label'] for g in items if g['object_id'] in decision['candidates']]
    return decision, items
