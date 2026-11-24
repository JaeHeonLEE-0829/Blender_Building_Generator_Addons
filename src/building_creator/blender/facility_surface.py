"""Observe the explicit sidewalk or the existing ground beside its bound road."""
from building_creator.core.frames import point
from building_creator.core.values import digest


def surface(scene,document,plan,binding,*,planned=False,accepted=None):
    from building_creator.core.facility_surface import resolve
    from building_creator.blender.ground_sources import value_surface
    from building_creator.blender.adapters.environment import facts
    resolve(document.data,binding)
    rid=binding['road_id'];entries=[e for e in plan.components if e.component['semantic']=='road:'+rid]
    if len(entries)!=1:raise ValueError('명시한 보도 도로 계획이 누락·중복됐습니다: '+rid)
    if binding['mode']=='ROADSIDE':
        if not planned:
            from building_creator.blender.road_crossing_runtime import verified_mesh
            verified_mesh(scene,document,entries[0],accepted,subject='명시한 도로변 연결 도로')
        from building_creator.core.parcels import root
        from building_creator.blender.ground_sources import surface as ground_surface
        from building_creator.blender.road_runtime import planned_surface
        gid=root(document.data,document.data['roads'][rid]['ground_id'])
        return planned_surface(scene,document,plan,gid) if planned else ground_surface(scene,document,gid,plan=plan,accepted=accepted)[0]
    e=entries[0];g=e.payload['geometry'];roles=g['materials'];indices=g['face_materials']
    if planned:
        vertices=[point(g.get('frame',{'origin':[0,0,0],'yaw':0}),p) for p in g['vertices']];faces=g['faces']
    else:
        from building_creator.blender.road_crossing_runtime import verified_mesh
        obj=verified_mesh(scene,document,e,accepted,subject='명시한 보도 도로')
        vertices=[list(obj.matrix_world@v.co) for v in obj.data.vertices];faces=[list(p.vertices) for p in obj.data.polygons]
        if len(faces)!=len(g['faces']) or [p.material_index for p in obj.data.polygons]!=indices:raise ValueError('실제 보도 도로의 면·재질 참조가 다릅니다: '+rid)
    triangles=[]
    for f,index in zip(faces,indices):
        if roles[index]!='sidewalk':continue
        for j in range(1,len(f)-1):
            tri=[f[0],f[j],f[j+1]];a,b,c=[vertices[k] for k in tri]
            if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-10:triangles.append(tri)
    if not triangles:raise ValueError('명시한 도로에 실제 위쪽 보도 상면이 없습니다: '+rid)
    return value_surface(vertices,triangles)
