"""Optional live wind; base mesh, UVs and custom normals remain editable."""
from building_creator.blender.geometry_nodes.contracts import (
    GeometryNodesContract,SocketContract,ensure_group,ensure_modifier)

WIND=GeometryNodesContract('org.buildingcreator.foliage_wind','1.0.0',
    'org.buildingcreator.vegetation.reference','1.0.0',(
    SocketContract('geometry_in','Geometry','NodeSocketGeometry','REQUIRED'),
    SocketContract('amplitude','Sway (m)','NodeSocketFloat','OPTIONAL',0.),
    SocketContract('geometry_out','Geometry','NodeSocketGeometry','OUTPUT')))


def build(group,mapping):
    group['bc_node_inputs_contract']=1
    nodes,links=group.nodes,group.links
    inp=nodes.new('NodeGroupInput'); out=nodes.new('NodeGroupOutput')
    pos=nodes.new('GeometryNodeInputPosition'); xyz=nodes.new('ShaderNodeSeparateXYZ')
    links.new(pos.outputs['Position'],xyz.inputs[0])
    time=nodes.new('GeometryNodeInputSceneTime')
    phase=nodes.new('ShaderNodeMath'); phase.operation='ADD'
    links.new(xyz.outputs['Z'],phase.inputs[0]); links.new(time.outputs['Seconds'],phase.inputs[1])
    wave=nodes.new('ShaderNodeMath'); wave.operation='SINE'; links.new(phase.outputs[0],wave.inputs[0])
    weight=nodes.new('ShaderNodeMath'); weight.operation='MAXIMUM'
    offset=nodes.new('ShaderNodeMath'); offset.operation='SUBTRACT'
    links.new(xyz.outputs['Z'],offset.inputs[0]); offset.inputs[1].default_value=.4
    links.new(offset.outputs[0],weight.inputs[0]); weight.inputs[1].default_value=0
    atten=nodes.new('ShaderNodeMath'); atten.operation='MULTIPLY'
    links.new(weight.outputs[0],atten.inputs[0]); atten.inputs[1].default_value=.25
    sway=nodes.new('ShaderNodeMath'); sway.operation='MULTIPLY'
    links.new(wave.outputs[0],sway.inputs[0]); links.new(atten.outputs[0],sway.inputs[1])
    amount=nodes.new('ShaderNodeMath'); amount.operation='MULTIPLY'
    links.new(sway.outputs[0],amount.inputs[0]); links.new(inp.outputs[mapping['amplitude']],amount.inputs[1])
    vector=nodes.new('ShaderNodeCombineXYZ'); links.new(amount.outputs[0],vector.inputs['X'])
    setpos=nodes.new('GeometryNodeSetPosition')
    links.new(inp.outputs[mapping['geometry_in']],setpos.inputs['Geometry'])
    links.new(vector.outputs[0],setpos.inputs['Offset'])
    links.new(setpos.outputs['Geometry'],out.inputs[mapping['geometry_out']])
    for i,n in enumerate(nodes):
        n.location=((i%5)*200,-(i//5)*200)


def ensure_wind(obj,cid,amplitude):
    group=ensure_group(WIND,builder=build)
    group.name='BC Painterly Wind'
    modifier=ensure_modifier(obj,cid+':wind',contract=WIND,group=group,values={'amplitude':amplitude})
    modifier.name='BC Wind · live / 바람'
