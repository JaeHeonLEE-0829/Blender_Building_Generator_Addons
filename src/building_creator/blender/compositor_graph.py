"""Realize/verify a pure compositor graph without touching a user's graph.

The returned group is an unpublished transaction resource. Scene installation,
source-image binding and restoration belong to the SceneLook adapter.
"""
import struct
import bpy

from building_creator.core.values import digest
from building_creator.blender.adapters.execution import main_thread
from building_creator.blender.observation import node_signature
from building_creator.blender.resource_ownership import created


def _socket(node,port,output=False):
    sockets=node.outputs if output else node.inputs
    matches=[s for s in sockets if s.identifier==port and not s.is_unavailable]
    if not matches and node.bl_idname in ('NodeGroupInput','NodeGroupOutput'):
        matches=[s for s in sockets if s.name==port and not s.is_unavailable]
    if len(matches)!=1:raise ValueError('합성의 실제 소켓을 명시적으로 대응할 수 없습니다: '+node.get('bc_compositor_node_role',node.bl_idname)+' / '+port)
    return matches[0]


def _native(value):
    if isinstance(value,(str,bool)) or value is None:return value
    if isinstance(value,(int,float)):return struct.unpack('f',struct.pack('f',value))[0]
    return [_native(v) for v in value]


def verify_structure(group,graph):
    actual={}
    for n in group.nodes:
        key=n.get('bc_compositor_node_id')
        if key is None or key in actual:raise ValueError('합성 노드 ID가 누락·중복됐습니다.')
        actual[key]=n
    if set(actual)!={n['node_id'] for n in graph['nodes']}:raise ValueError('합성 계획의 노드가 실제로 모두 실현되지 않았습니다.')
    for spec in graph['nodes']:
        n=actual[spec['node_id']]
        if n.bl_idname!=spec['type'] or n.mute:raise ValueError('합성 노드 종류·우회 상태가 변경됐습니다: '+spec['role'])
        if any(_native(getattr(n,k))!=_native(v) for k,v in spec['properties'].items()):raise ValueError('합성 노드 속성이 계획과 다릅니다: '+spec['role'])
        for port,v in spec['inputs'].items():
            if _native(_socket(n,port).default_value)!=_native(v):raise ValueError('합성 입력 값이 계획과 다릅니다: '+spec['role']+' / '+port)
    expected={(a,_socket(actual[a],out,True).identifier,b,_socket(actual[b],inp).identifier) for a,out,b,inp in graph['links']}
    links={(l.from_node['bc_compositor_node_id'],l.from_socket.identifier,l.to_node['bc_compositor_node_id'],l.to_socket.identifier) for l in group.links}
    if expected!=links or len(group.links)!=len(expected):raise ValueError('합성 노드의 실제 연결이 계획과 다릅니다.')
    sockets=[(v.name,v.in_out,v.socket_type) for v in group.interface.items_tree if v.item_type=='SOCKET']
    expected=[(v['name'],'INPUT',v['type']) for v in graph['interface']]+[('Image','OUTPUT','NodeSocketColor')]
    # Blender's interface stores outputs before inputs regardless of insertion
    # order. Preserve exact type/count/order within each socket direction.
    for direction in ('INPUT','OUTPUT'):
        if [s for s in sockets if s[1]==direction]!=[s for s in expected if s[1]==direction]:raise ValueError('합성 입출력 인터페이스가 변경됐습니다.')


def build(graph):
    main_thread();group=created('node_groups',bpy.data.node_groups.new('BC background and VFX pipeline','CompositorNodeTree'))
    try:
        group['bc_contract_id']='buildingcreator.compositor.graph.v1';group['bc_scene_look_id']=graph['owner_id']
        for port in graph['interface']:group.interface.new_socket(name=port['name'],in_out='INPUT',socket_type=port['type'])
        group.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');nodes={}
        for index,spec in enumerate(graph['nodes']):
            n=group.nodes.new(spec['type']);n['bc_compositor_node_id']=spec['node_id'];n['bc_compositor_node_role']=spec['role'];n.label=spec['role'];n.location=(index%6*240,-index//6*180)
            for key,v in spec['properties'].items():setattr(n,key,v)
            for port,v in sorted(spec['inputs'].items(),key=lambda item:(item[0]!='Type',item[0])):_socket(n,port).default_value=v
            nodes[spec['node_id']]=n
        for a,out,b,inp in graph['links']:group.links.new(_socket(nodes[a],out,True),_socket(nodes[b],inp))
        verify_structure(group,graph);group['bc_compositor_graph_hash']=digest(graph);group['bc_compositor_realized']=node_signature(group,{})
        return group
    except BaseException:
        if group.users==0:bpy.data.node_groups.remove(group)
        raise


def verified(group,graph):
    main_thread()
    if group.get('bc_scene_look_id')!=graph['owner_id'] or group.get('bc_locked') or group.get('bc_detached') or group.get('bc_compositor_graph_hash')!=digest(graph):raise ValueError('합성의 소유권·잠금·분리·계획 참조가 변경됐습니다.')
    verify_structure(group,graph)
    if group.get('bc_compositor_realized')!=node_signature(group,{}):raise ValueError('합성 노드·연결·소켓의 실제 사용자 편집을 먼저 보존하세요.')
