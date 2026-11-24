"""Derived per-frame pipelines owned by the one SceneLook sequence manifest."""
import json
import bpy
from building_creator.core.values import canonical_json,digest
from building_creator.core.compositor_sequence import frame_config,frame_numbers
from building_creator.blender import compositor_inputs,compositor_graph,compositor_output,compositor_prepared

FRAME='bc_compositor_series_frame'
ASSET='bc_compositor_series_asset_frame'
CONFIG='bc_compositor_series_config'
IMAGES='bc_compositor_series_images'
GUIDE='bc_compositor_series_guide_image'
GUIDES_VERSION='bc_compositor_series_guides_version'


def nodes(root):return [n for n in root.nodes if FRAME in n]


def frame_sources(root):
    return {n[ASSET]:n.node_tree for n in root.nodes if ASSET in n}


def verify_frame(root,graph,settings,owner):
    from building_creator.blender.compositor_resource import tree_facts
    if root.get('bc_scene_look_id')!=owner or root.get('bc_locked') or root.get('bc_detached') or root.get('bc_look_realized')!=digest(tree_facts(root)):
        raise ValueError('시퀀스 프레임 노드의 소유권·잠금·분리·직접 수정을 먼저 보존하세요.')
    if json.loads(root['bc_compositor_inner_graph'])!=graph or json.loads(root['bc_compositor_inputs'])!=settings['inputs'] or json.loads(root['bc_compositor_capture'])!=settings['capture']:
        raise ValueError('프레임의 실제 계획·입력·시간 참조가 다릅니다.')
    reference=settings['prepared_tail']
    if json.loads(root['bc_compositor_prepared_reference'])!=reference:raise ValueError('프레임 준비 입력 참조가 바뀌었습니다.')
    compositor_prepared.verify(root.get('bc_compositor_prepared_source'),reference)
    inners=[n for n in root.nodes if n.get('bc_compositor_effect')]
    if len(inners)!=2 or {n.get('bc_compositor_stage') for n in inners}!={'PRE','POST'}:raise ValueError('시퀀스 프레임의 앞/뒤 효과가 누락·중복됐습니다.')
    for node in inners:compositor_graph.verified(node.node_tree,graph['stages'][node['bc_compositor_stage']])


def verify(root,graph,owner):
    from building_creator.core.compositing import validate
    from building_creator.generators.compositing import compile_graph
    config=json.loads(root[CONFIG]);validate(config)
    if graph!=compile_graph(owner,config):raise ValueError('시퀀스의 전체 프레임 계획이 다릅니다.')
    from building_creator.blender.compositor_tail import references
    expected_images={ref['image_id']:compositor_inputs.resolve(ref) for ref in references(config)}
    if dict(root.get(IMAGES,{}))!=expected_images:raise ValueError('시퀀스의 전체 프레임·보조 입력 보유 참조가 다릅니다.')
    if GUIDES_VERSION in root:
        holders=[node for node in root.nodes if GUIDE in node]
        if root[GUIDES_VERSION]!=1 or len(holders)!=len(expected_images) or {node[GUIDE] for node in holders}!=set(expected_images) or any(node.bl_idname!='CompositorNodeImage' or node.mute or node.image!=expected_images[node[GUIDE]] for node in holders):raise ValueError('시퀀스 입력의 실제 저장 가능한 Image 노드 보유가 누락·중복·변경됐습니다.')
    members=nodes(root);assets=[n for n in root.nodes if ASSET in n];expected=[row['frame'] for row in graph['frames']]
    if len(assets)!=len(expected) or sorted(n[ASSET] for n in assets)!=expected or any(n.bl_idname!='CompositorNodeGroup' or n.mute for n in assets):raise ValueError('시퀀스의 실제 프레임 입력이 누락·중복·우회됐습니다.')
    for row in graph['frames']:
        node=next(n for n in assets if n[ASSET]==row['frame'])
        compositor_prepared.verify(node.node_tree,frame_config(config,row['frame'])['prepared_tail'])
    if len(members)!=1 or members[0].bl_idname!='CompositorNodeGroup' or members[0].mute or members[0][FRAME]!=expected[0]:raise ValueError('시퀀스의 명시적 기본 프레임 파이프라인이 다릅니다.')
    verify_frame(members[0].node_tree,graph['frames'][0]['graph'],frame_config(config,expected[0]),owner)
    outputs=[n for n in root.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output]
    if len(outputs)!=1 or len(outputs[0].inputs['Image'].links)!=1 or outputs[0].inputs['Image'].links[0].from_node!=next(n for n in members if n[FRAME]==expected[0]):raise ValueError('기본 결과를 다른 프레임으로 조용히 연결하지 않습니다.')
    return config


def build(resource,change,old):
    from building_creator.blender.compositor_resource import REFERENCES,REFERENCE_PATHS,_bind_native_references,tree_facts,flags,set_flags
    from building_creator.blender.adapters.restoration import scene_property,value
    from building_creator.blender.compositor_tail import references
    config=change.after.payload['geometry']['settings'];graph=change.after.payload['geometry']['graph'];capture=config['capture']
    wanted=frame_numbers(config['sequence']['start'],config['sequence']['end'],config['sequence']['step'])
    available=resource.selected_frames or (frame_sources(old) if old and CONFIG in old else {})
    if set(available)!=set(wanted):raise ValueError('완료된 시퀀스의 실제 준비 자원이 모두 필요합니다.')
    if resource.scene.get('bc_compositor_original_set') and resource.target()==resource.scene:raise ValueError('기존 장면 내 합성을 복원한 뒤 독립 시퀀스로 전환하세요.')
    vfx=resource.selected_source or resource.scene.get('bc_compositor_vfx_collection')
    if vfx is None or vfx not in resource.scene.collection.children_recursive:raise ValueError('실제 시퀀스 VFX 소속이 끊어졌습니다.')
    for frame in wanted:
        fixed=frame_config(config,frame);compositor_prepared.verify(available[frame],fixed['prepared_tail'])
        for ref in references(fixed):compositor_inputs.resolve(ref)
        if compositor_output.COLOR not in available[frame]:raise ValueError('시퀀스 프레임의 고정 출력 색 관리가 없습니다.')
        # Each verified prepared tail already owns its own evaluated output
        # colors. Only the first frame is the default realized pipeline;
        # selecting/exporting another frame uses that frame's exact tail.
    root=resource._allocate();root.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');output=root.nodes.new('NodeGroupOutput');first=None
    # Inactive neutral tails may only use FULL. Retain every captured guide by
    # its verified ID for later background/fog/normal edits, not Python lists.
    root[IMAGES]={ref['image_id']:compositor_inputs.resolve(ref) for ref in references(config)}
    # Native full-file saving can omit an Image whose only remaining user is
    # a custom ID-pointer group. Real Image nodes retain every guide through
    # rendering, Undo and .blend serialization; the manifest still owns IDs.
    root[GUIDES_VERSION]=1
    for index,(image_id,ref) in enumerate({ref['image_id']:ref for ref in references(config)}.items()):
        holder=compositor_inputs.socket(root,ref).node;holder[GUIDE]=image_id;holder.label='범위 입력 보유';holder.location=(-900,-index*80)
    for index,row in enumerate(graph['frames']):
        frame=row['frame'];fixed=frame_config(config,frame);source=available[frame]
        asset=root.nodes.new('CompositorNodeGroup');asset.node_tree=source;asset[ASSET]=frame;asset.label='고정 입력 '+str(frame);asset.location=(-500,-index*160)
    row=graph['frames'][0];frame=row['frame'];fixed=frame_config(config,frame);source=available[frame]
    child=resource._isolated_root(fixed,row['graph'],source)
    child['bc_compositor_observation_version']=3;child['bc_compositor_inner_graph']=canonical_json(row['graph']);child['bc_compositor_inputs']=canonical_json(fixed['inputs']);child['bc_compositor_capture']=canonical_json(fixed['capture'])
    child['bc_compositor_prepared_reference']=canonical_json(fixed['prepared_tail']);child['bc_compositor_prepared_source']=source
    _bind_native_references(child,resource.owner);child['bc_look_realized']=digest(tree_facts(child))
    node=root.nodes.new('CompositorNodeGroup');node.node_tree=child;node[FRAME]=frame;node.label='캡처 프레임 '+str(frame);node.location=(0,-len(nodes(root))*160)
    first=node;root.links.new(node.outputs['Image'],output.inputs['Image'])
    base=first.node_tree;source=available[first[FRAME]];fixed=frame_config(config,first[FRAME])
    from building_creator.blender.compositor_provider import PROFILE
    for key in (PROFILE,compositor_output.COLOR):
        if key in base:root[key]=value(base[key])
    result=resource.target()
    if result==resource.scene:
        result=compositor_output.create(resource.scene,resource.owner,fixed['capture'],defaults=root);resource.created_scenes.append(result)
        resource.scene['bc_compositor_original_set']=True;scene_property(resource.scene,'bc_compositor_original',resource.scene.compositing_node_group);resource.scene['bc_compositor_original_flags']=canonical_json(flags(resource.scene));resource.scene[compositor_output.KEY]=result
    else:
        result=compositor_output.writable_result(resource,result,root);compositor_output.configure(result,fixed['capture'],defaults=root)
    root[CONFIG]=canonical_json(config);root['bc_compositor_output_observation_version']=4 if root.get(compositor_output.COLOR,{}).get('version')==2 else 3;root['bc_compositor_observation_version']=3
    root['bc_look_component']=change.component_id;root['bc_look_plan_hash']=change.after.hash;root['bc_compositor_inner_graph']=canonical_json(graph);root['bc_compositor_capture']=canonical_json(capture)
    root['bc_compositor_inputs']='{}';root['bc_compositor_prepared_reference']=canonical_json(fixed['prepared_tail']);root['bc_compositor_prepared_source']=source
    root['bc_compositor_vfx_source']=vfx;root['bc_compositor_output_scene']=result;root['bc_compositor_source_scene']=resource.scene
    resource.scene['bc_compositor_vfx_collection']=vfx;resource.scene['bc_compositor_source_set']=capture['source_set_id'];result.compositing_node_group=root
    set_flags(result,{'use_nodes':True,'use_compositing':True,'precision':'FULL'});_bind_native_references(root,resource.owner);root['bc_look_realized']=resource.actual(root);resource.protect(root)
