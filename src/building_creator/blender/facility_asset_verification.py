"""Reconcile a realized copied facility body with its authoritative plan."""
from array import array
from building_creator.application.commands.village_assets import material_pool
from building_creator.blender.material_resources import capture


def verify(obj,geometry,record):
    mesh=obj.data;refs=geometry.get('material_resources',{});roles=geometry.get('materials',[])
    pool=material_pool([record])
    if len(mesh.materials)!=len(roles) or set(refs)!=set(roles):raise ValueError('복사 시설의 재질 슬롯이 계획과 다릅니다.')
    for role,material in zip(roles,mesh.materials):
        if material is None or capture(material)!=pool[refs[role]]:raise ValueError('복사 시설의 실제 재질·이미지가 계획과 다릅니다: '+role)
    def exact(actual,expected):return array('f',actual).tobytes()==array('f',expected).tobytes()
    def flat(faces):return [x for face in faces for value in face for x in value]
    maps=geometry.get('uv_maps',{})
    for name,faces in maps.items():
        uv=mesh.uv_layers.get(name)
        if uv is None or not exact([v for item in uv.data for v in item.uv],flat(faces)):raise ValueError('복사 시설의 실제 UV가 계획과 다릅니다: '+name)
    if 'corner_uvs' in geometry:
        uv=mesh.uv_layers.get('BC Foliage')
        if uv is None or not exact([v for item in uv.data for v in item.uv],flat(geometry['corner_uvs'])):raise ValueError('복사 시설의 면 코너 UV가 계획과 다릅니다.')
    for field in ('uv_active','uv_render'):
        if field in geometry:
            actual=mesh.uv_layers.active.name if field=='uv_active' and mesh.uv_layers.active else next((u.name for u in mesh.uv_layers if u.active_render),None) if field=='uv_render' else None
            if actual!=geometry[field]:raise ValueError('복사 시설의 활성 UV 선택이 계획과 다릅니다: '+field)
    for saved in geometry.get('attributes',[]):
        attr=mesh.attributes.get(saved['name'])
        if attr is None or attr.data_type!=saved['type'] or attr.domain!=saved['domain']:raise ValueError('복사 시설의 사용자 속성이 누락됐습니다: '+saved['name'])
        values=[getattr(v,saved['field']) for v in attr.data]
        expected=saved['values']
        if saved['domain']=='EDGE':
            by_edge={tuple(sorted(e.vertices)):i for i,e in enumerate(mesh.edges)};ordered=[None]*len(values)
            for edge,item in zip(geometry['edges'],expected):ordered[by_edge[tuple(sorted(edge))]]=item
            expected=ordered
        def scalars(items):return [x for item in items for x in (item if hasattr(item,'__iter__') else [item])]
        a,b=scalars(values),scalars(expected)
        same=(a==b if saved['type'] in ('INT','INT8','BOOLEAN') else exact(a,b))
        if not same:raise ValueError('복사 시설의 실제 사용자 속성이 계획과 다릅니다: '+saved['name'])
    if 'corner_normals' in geometry:
        if not mesh.has_custom_normals:raise ValueError('복사 시설의 사용자 법선이 누락됐습니다.')
        for actual,expected in zip(mesh.corner_normals,[n for face in geometry['corner_normals'] for n in face]):
            # Blender stores split normals in its own quantized representation.
            # Zero denotes the existing auto-normal convention.
            if any(expected) and sum(a*b for a,b in zip(actual.vector,expected))<.99999:raise ValueError('복사 시설의 사용자 법선이 계획과 다릅니다.')
