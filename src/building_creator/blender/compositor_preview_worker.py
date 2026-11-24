"""Read only the snapshotted graph and evaluate captured pixels at preview resolution."""
from pathlib import Path
import json
import sys
import time
import bpy


def resized_graph(root,source_size,size):
    """Only call on disposable worker-owned trees, never on a user's active tree."""
    todo=[root];seen=set();scaled=0;paint=[]
    while todo:
        tree=todo.pop()
        if tree in seen:continue
        seen.add(tree)
        for node in list(tree.nodes):
            if getattr(node,'node_tree',None):
                todo.append(node.node_tree)
            elif node.bl_idname=='NodeUndefined' or (node.type=='GROUP' and any(s.is_linked for s in node.outputs)):
                raise ValueError('미리보기의 합성 제공자/그룹 연결이 없습니다: '+node.name)
            elif node.bl_idname in ('CompositorNodeOutputFile','CompositorNodeViewer','CompositorNodeSplitViewer'):
                tree.nodes.remove(node)
            elif node.type=='R_LAYERS':
                if any(s.is_linked for s in node.outputs):raise ValueError('미리보기에는 캡처로 고정된 렌더 입력이 필요합니다.')
                tree.nodes.remove(node)
            elif node.type=='IMAGE' and size!=source_size:
                for socket in node.outputs:
                    targets=[link.to_socket for link in socket.links if link.is_valid and not link.is_muted]
                    if not targets:continue
                    if socket.type not in ('RGBA','VALUE','VECTOR'):raise ValueError('지원하지 않는 합성 이미지 채널: '+socket.identifier)
                    scale=tree.nodes.new('CompositorNodeScale')
                    scale.inputs['Type'].default_value='Relative'
                    scale.inputs['X'].default_value=size[0]/source_size[0]
                    scale.inputs['Y'].default_value=size[1]/source_size[1]
                    tree.links.new(socket,scale.inputs['Image'])
                    for target in targets:tree.links.new(scale.outputs['Image'],target)
                    scaled+=1
            elif node.bl_idname=='CompositorNodeKuwahara' and node.get('bc_compositor_node_role') in ('background/kuwahara','global/kuwahara'):
                radius=node.inputs['Size']
                if radius.is_linked:raise ValueError('직접 연결된 회화 반경을 자동 변경하지 않습니다.')
                radius.default_value=max(1.,radius.default_value*min(size[0]/source_size[0],size[1]/source_size[1]))
                paint.append(radius.default_value)
    return scaled,paint


def main():
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from building_creator.application.services.compositor_files import receipt
    from building_creator.blender.compositor_output import write_colors
    index=sys.argv.index('--')
    path=Path(sys.argv[index+1]).resolve(strict=True);root=path.parent
    if receipt(path)['sha256']!=sys.argv[index+2]:raise ValueError('미리보기 요청이 변경됐습니다.')
    job=json.loads(path.read_bytes());snapshot=root/'frame.blend'
    if snapshot.is_symlink() or receipt(snapshot)!=job['source']:raise ValueError('캡처 그래프 사본이 변경됐습니다.')
    with bpy.data.libraries.load(str(snapshot),link=False) as (source,target):
        if job['tree'] not in source.node_groups:raise ValueError('캡처한 합성 그래프가 없습니다.')
        target.node_groups=[job['tree']]
    tree=target.node_groups[0]
    scaled,paint=resized_graph(tree,job['source_size'],job['size'])
    scene=bpy.data.scenes.new('BC compositing preview');bpy.context.window.scene=scene
    scene.render.engine=job['engine'];scene.render.use_sequencer=False;scene.render.use_compositing=True
    scene.render.compositor_precision='FULL';scene.use_nodes=True;scene.compositing_node_group=tree
    scene.render.resolution_x,scene.render.resolution_y=job['size'];scene.render.resolution_percentage=100
    scene.render.pixel_aspect_x,scene.render.pixel_aspect_y=job['pixel_aspect']
    scene.frame_set(job['frame'],subframe=job['subframe']);write_colors(scene,job['colors'])
    fmt=scene.render.image_settings;fmt.media_type='IMAGE';fmt.file_format='PNG';fmt.color_mode='RGBA';fmt.color_depth='16'
    dest=root/'preview.png'
    if dest.exists():raise FileExistsError(dest)
    scene.render.filepath=str(dest);start=time.perf_counter()
    if bpy.ops.render.render(scene=scene.name,write_still=True)!={'FINISHED'}:raise ValueError('합성 미리보기 렌더가 완료되지 않았습니다.')
    result=dict(size=job['size'],source_size=job['source_size'],scaled_inputs=scaled,kuwahara_radii=paint,
                seconds=time.perf_counter()-start,receipt=receipt(dest))
    with (root/'result.json').open('x',encoding='utf8') as stream:json.dump(result,stream)


if __name__=='__main__':
    main()
