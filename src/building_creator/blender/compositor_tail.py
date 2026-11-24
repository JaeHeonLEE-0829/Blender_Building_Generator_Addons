"""Explicit Render Layers dependency bindings for a frozen compositor tail.

Paths select nodes only inside the checksum-bound/copy-on-write graph. Native
Scene ID references remain the live authority; names are transport labels only.
"""
import bpy


def require_static_writer(scene):
    """Reject the reproduced live-writer conflict before the first mutation.

    The actual provider's render/depsgraph callbacks rewire its live Scene.
    A frozen image tail is not a negotiation API. An isolated output adapter
    is required before supporting that live-provider path; never suppress its
    callbacks or pretend that a thumbnail/capture flag is scene ownership.
    """
    import sys
    provider=sys.modules.get('bl_ext.user_default.my_anime_vfx')
    from building_creator.blender.compositor_provider import assigned
    settings=assigned(scene,'anime_vfx_settings')
    if provider is not None and settings is not None and settings.get('use_glare_compositor',False):
        raise ValueError('기존 VFX가 렌더 중 이 장면의 합성을 다시 연결합니다. 원본은 유지했습니다. VFX 발광을 보존하는 별도 합성 결과 장면 경로가 먼저 필요합니다.')


def original(scene):
    """The preserved native source, including when a frozen result is active."""
    import json
    if scene.get('bc_compositor_original_set') and not scene.get('bc_compositor_result_scene'):
        return scene.get('bc_compositor_original'),json.loads(scene['bc_compositor_original_flags'])
    return scene.compositing_node_group,{'use_nodes':scene.use_nodes,'use_compositing':scene.render.use_compositing,'precision':scene.render.compositor_precision}


def node_at(tree,path):
    if not isinstance(path,list) or not path or any(type(i) is not int or i<0 for i in path):raise ValueError('합성 보조 입력의 명시적 노드 경로가 필요합니다.')
    for depth,index in enumerate(path):
        if tree is None or index>=len(tree.nodes):raise ValueError('합성 보조 입력의 노드 경로가 끊어졌습니다.')
        node=tree.nodes[index]
        if depth<len(path)-1:tree=getattr(node,'node_tree',None)
    return tree,node


def sources(scene,*,tree=None,enabled=None,pending_provider=False):
    if tree is None:
        tree,flags=original(scene)
        if enabled is None:enabled=flags['use_compositing']
    if enabled is None:enabled=scene.render.use_compositing
    result=[];seen=set()
    def visit(group,path):
        if group is None or group.as_pointer() in seen:return
        seen.add(group.as_pointer())
        for index,node in enumerate(group.nodes):
            current=path+[index]
            if node.bl_idname=='CompositorNodeRLayers' and node.scene not in (None,scene):
                channels=[s.identifier for s in node.outputs if s.is_linked]
                if channels:
                    layer=node.scene.view_layers.get(node.layer)
                    if layer is None or not layer.use and not pending_provider:raise ValueError('보조 장면의 실제 렌더 레이어가 끊어졌습니다: '+node.name+' / '+node.layer)
                    # Observation retains this exact native node/Scene/layer
                    # and mute state. The explicit private provider phase must
                    # produce a strictly validated final graph before capture.
                    if node.mute and not pending_provider:raise ValueError('음소거된 보조 Render Layers의 우회 의미는 명시적 제공자 검증이 필요합니다: '+node.name)
                    result.append({'node_path':current,'scene':node.scene,'layer':layer,'channels':channels})
            visit(getattr(node,'node_tree',None),current)
    if enabled:visit(tree,[])
    return result


def references(config):
    from building_creator.core.compositor_sequence import is_sequence,frame_config,frame_numbers
    if is_sequence(config):
        sequence=config['sequence']
        for frame in frame_numbers(sequence['start'],sequence['end'],sequence['step']):yield from references(frame_config(config,frame))
        return
    yield from config.get('inputs',{}).values()
    for item in config.get('tail_inputs',[]):yield from item['inputs'].values()
    yield from config.get('prepared_tail',{}).get('inputs',{}).values()


def stored_references(tree):
    import json
    graph=json.loads(tree.get('bc_compositor_inner_graph','{}'))
    if graph.get('frames'):return references(json.loads(tree['bc_compositor_series_config']))
    return references({'inputs':json.loads(tree['bc_compositor_inputs']),'tail_inputs':json.loads(tree.get('bc_compositor_tail_inputs','[]')),'prepared_tail':json.loads(tree.get('bc_compositor_prepared_reference','{}'))})
