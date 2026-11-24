"""A single captured-frame compositor preview in an isolated Blender process."""
from pathlib import Path
import json
import os
import struct
import subprocess
import tempfile
import bpy
from building_creator.application.services.compositor_files import receipt
from building_creator.blender.compositor_export import Export, _jobs

_BOOKKEEPING_ID_KEYS = (
    'bc_compositor_native_refs_v1',
    'bc_compositor_native_paths_v1',
    'bc_compositor_vfx_source',
    'bc_compositor_tail_sources',
    'bc_compositor_prepared_source',
    'bc_compositor_output_scene',
    'bc_compositor_source_scene',
    'bc_compositor_series_images',
    'bc_prepared_output_defaults',
)
_REMOVE_NODE_TYPES = (
    'CompositorNodeOutputFile',
    'CompositorNodeViewer',
    'CompositorNodeSplitViewer',
)
_SEQUENCE_HOLDER_KEYS = (
    'bc_compositor_series_guide_image',
    'bc_compositor_series_asset_frame',
)


def _remove_preview_copies(copies):
    pending = list(copies)
    while pending:
        removed = [tree for tree in pending if not tree.users]
        if not removed:
            break
        for tree in removed:
            bpy.data.node_groups.remove(tree)
        pending = [tree for tree in pending if tree not in removed]


def _clone_preview_tree(root):
    """Clone a compositor tree without BC ID-pointer bookkeeping or unused live nodes."""
    memo = {}
    copies = []
    stack = set()

    def clone(tree):
        pointer = tree.as_pointer()
        if pointer in memo:
            return memo[pointer]
        if pointer in stack:
            raise ValueError('순환 합성 그룹은 미리보기 사본으로 복제할 수 없습니다.')
        stack.add(pointer)
        copy = tree.copy()
        copy.use_fake_user = False
        memo[pointer] = copy
        copies.append(copy)
        for key in _BOOKKEEPING_ID_KEYS:
            if key in copy:
                del copy[key]
        for node in list(copy.nodes):
            linked_out = any(s.is_linked for s in node.outputs)
            if node.bl_idname in _REMOVE_NODE_TYPES:
                copy.nodes.remove(node)
                continue
            if node.type == 'R_LAYERS' and not linked_out:
                copy.nodes.remove(node)
                continue
            if not linked_out and any(key in node for key in _SEQUENCE_HOLDER_KEYS):
                copy.nodes.remove(node)
                continue
        for node in copy.nodes:
            nested = getattr(node, 'node_tree', None)
            if nested is not None and getattr(nested, 'bl_idname', None) == 'CompositorNodeTree':
                node.node_tree = clone(nested)
        stack.remove(pointer)
        return copy

    try:
        return clone(root), copies
    except BaseException:
        _remove_preview_copies(copies)
        raise


class ScaledPreview(Export):
    def __init__(self,scene,scale):
        from building_creator.blender import compositor_runtime as flow,compositor_output
        from building_creator.blender.adapters.scene_look import load_look
        from building_creator.core.compositor_sequence import is_sequence,frame_config
        if _jobs or any(c['refs'] is None for c in flow._captures.values()):raise ValueError('기존 합성 캡처·출력을 먼저 마무리하세요.')
        flow.verify_render(scene)
        draft=flow._drafts.get(scene.as_pointer())
        doc=draft['doc'] if draft else load_look(scene)
        config=doc.data['compositing']
        if is_sequence(config):config=frame_config(config,config['sequence']['start'])
        result=compositor_output.target(scene)
        tree=result.compositing_node_group
        if tree is None or not .125<=scale<=1.:raise ValueError('합성 입력과 미리보기 해상도를 확인하세요.')
        self.scene=scene;self.raw=scene.get('bc_scene_look_document')
        self.tree=tree;self.target=result;self.scale=scale
        self.output_state=compositor_output.state(result)
        size=config['inputs']['FULL']['size']
        self.size=[max(4,round(d*scale)) for d in size]
        if any(d<4 for d in size):raise ValueError('미리보기 장면의 최소 크기는 가로·세로 4픽셀입니다.')
        self.root=Path(tempfile.mkdtemp(prefix='bc-compositor-preview-'))
        self.files={};self.publication=None;self.done=False;self.process=None;self.log=None
        try:
            path=self.root/'frame.blend'
            preview_root,copies=_clone_preview_tree(tree)
            try:
                preview_name=preview_root.name
                bpy.data.libraries.write(str(path),{preview_root},path_remap='ABSOLUTE',fake_user=False,compress=True)
            finally:
                _remove_preview_copies(copies)
            self.files[path]=receipt(path)
            job=dict(tree=preview_name,source=self.files[path],source_size=size,size=self.size,scale=scale,
                     frame=result.frame_current,subframe=result.frame_subframe,engine=result.render.engine,
                     colors=compositor_output.color_settings(result),pixel_aspect=[result.render.pixel_aspect_x,result.render.pixel_aspect_y])
            manifest=self.root/'job.json';manifest.write_text(json.dumps(job,ensure_ascii=False),encoding='utf8')
            self.files[manifest]=receipt(manifest)
            env=dict(os.environ)
            for name in ('TEMP','TMP','TMPDIR','BLENDER_USER_CONFIG','BLENDER_USER_DATAFILES','BLENDER_USER_SCRIPTS','BLENDER_USER_EXTENSIONS'):
                directory=self.root/name;directory.mkdir();env[name]=str(directory)
            self.log=(self.root/'worker.log').open('xb')
            cmd=[bpy.app.binary_path,'-b','--factory-startup','--disable-autoexec','--python-exit-code','1',
                 '--python',str(Path(__file__).with_name('compositor_preview_worker.py')),'--',str(manifest),self.files[manifest]['sha256']]
            self.process=subprocess.Popen(cmd,env=env,stdout=self.log,stderr=subprocess.STDOUT,
                                          creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            _jobs[scene.as_pointer()]=self
        except BaseException:self.cancel();raise

    def result(self):
        from building_creator.blender import compositor_runtime as flow,compositor_output
        if self.poll() is None:raise ValueError('합성 미리보기 처리 중입니다.')
        if self.log and not self.log.closed:self.log.close()
        if self.process.returncode:raise ValueError('합성 미리보기 실패 · '+str(self.root/'worker.log'))
        flow.verify_render(self.scene)
        if (self.scene.get('bc_scene_look_document')!=self.raw or compositor_output.target(self.scene)!=self.target
                or self.target.compositing_node_group!=self.tree or compositor_output.state(self.target)!=self.output_state):
            raise ValueError('작업 중 원본 합성이 변경됐습니다. 미리보기를 다시 만드세요.')
        record=json.loads((self.root/'result.json').read_bytes())
        path=self.root/'preview.png'
        if record['size']!=self.size or receipt(path)!=record['receipt']:raise ValueError('미리보기 출력 크기·내용이 달라졌습니다.')
        with path.open('rb') as stream:header=stream.read(26)
        if header[:8]!=b'\x89PNG\r\n\x1a\n' or list(struct.unpack('>II',header[16:24]))!=self.size or header[24:26]!=bytes((16,6)):
            raise ValueError('실제 미리보기 PNG16 RGBA 검증 실패')
        self.done=True;_jobs.pop(self.scene.as_pointer(),None)
        return str(path)
