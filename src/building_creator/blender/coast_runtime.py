"""Native coast mesh, UV and motion postconditions through existing adapter."""
from array import array


def verify_mesh(scene,document,entry,accepted=None,*,ctx=None):
    from building_creator.blender.road_crossing_runtime import verified_mesh
    from building_creator.blender.observation import node_signature
    from building_creator.blender.coast_materials import motion_key
    g=entry.payload['geometry'];cid=g['coast_identity']
    obj=verified_mesh(scene,document,entry,accepted,subject='해안',
                      objects_by_cid=ctx.objects_by_cid if ctx else None,
                      verified_cids=ctx.verified_cids if ctx else None)
    if obj.get('bc_coast_surface')!=cid:raise ValueError('실제 해안의 소유 참조가 다릅니다: '+cid)
    if {uv.name for uv in obj.data.uv_layers}!=set(g['uv_maps']):raise ValueError('해안의 실제 UV 구성이 다릅니다: '+cid)
    for name,values in g['uv_maps'].items():
        uv=obj.data.uv_layers[name];buffer=array('f',[0])*len(uv.data)*2;uv.data.foreach_get('uv',buffer)
        if buffer.tobytes()!=array('f',[v for face in values for p in face for v in p]).tobytes():raise ValueError('실제 해안 좌표 UV가 계획과 다릅니다: '+cid)
    if len(obj.modifiers)!=1 or obj.modifiers[0].type!='NODES':raise ValueError('실제 해안 파도 수정자가 다릅니다: '+cid)
    group=obj.modifiers[0].node_group
    node_cache=ctx.node_cache if ctx is not None else {}
    if not group or group.get('bc_coast_motion')!=motion_key(g['coast_profile'],g['expression']) or group.get('bc_coast_motion_fingerprint')!=node_signature(group,node_cache):raise ValueError('해안의 실제 파도 노드·연결·입력이 다릅니다: '+cid)
    extras=[a.name for a in obj.data.attributes if a.name not in {'position','material_index','sharp_face','sharp_edge',*g['uv_maps']} and not a.name.startswith('.')]
    extras.extend(k for k in obj.data.keys() if k not in ('bc_environment_owned','bc_mesh_layers_contract'))
    if extras or obj.data.shape_keys or obj.data.animation_data:raise ValueError('해안 메시의 사용자 속성·애니메이션을 먼저 보존하세요: '+cid)
    return obj


def contacts(scene,document,plan,*,accepted=None,ctx=None):
    coasts=document.data.get('coasts',{})
    if not coasts:return
    entries=[e for e in plan.components if '"coast_identity":' in e.canonical_payload and e.geometry_value('coast_identity')]
    if len(entries)!=len(coasts) or {e.geometry_value('coast_identity') for e in entries}!=set(coasts):raise ValueError('실제 해안의 계획 ID가 누락·중복됐습니다.')
    for entry in entries:verify_mesh(scene,document,entry,accepted,ctx=ctx)
