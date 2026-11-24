"""Copy-on-write compositor resources behind the existing SceneLook adapter.

Original trees, links, sockets and World data are never edited. Captured inputs
replace only the explicitly captured Render Layers outputs in a copied tail;
all other user processing is retained. Unmapped or foreign-scene sources block.
"""
import hashlib,json
from pathlib import Path
import bpy

from building_creator.core.values import digest,canonical_json,stable_id
from building_creator.blender.observation import node_signature,semantic_values,curve_mapping_facts
from building_creator.blender.resource_ownership import created
from building_creator.blender.adapters.restoration import scene_property
from building_creator.blender import compositor_inputs,compositor_graph
from building_creator.blender.compositor_tail import stored_references,references,node_at
from building_creator.blender import compositor_output

KEYS=('bc_compositor_original_set','bc_compositor_original','bc_compositor_original_flags','bc_compositor_vfx_collection','bc_compositor_source_set','bc_compositor_result_scene')
REFERENCES='bc_compositor_native_refs_v1'
REFERENCE_PATHS='bc_compositor_native_paths_v1'


def _native_references(tree):
    """Native bindings of the realized copy; never identify an ID by its name."""
    result={};seen=set()
    def properties(value,path):
        if isinstance(value,bpy.types.ID):result[path]=value;return
        if hasattr(value,'to_dict'):value=value.to_dict()
        if hasattr(value,'to_list'):value=value.to_list()
        if isinstance(value,dict):
            for key,child in value.items():properties(child,path+'/'+json.dumps(key))
        elif isinstance(value,(list,tuple)):
            for index,child in enumerate(value):properties(child,path+'/'+str(index))
    def visit(t,path):
        if t.as_pointer() in seen:return
        seen.add(t.as_pointer())
        properties({k:v for k,v in t.items() if k not in (REFERENCES,REFERENCE_PATHS)},path+'/properties')
        for index,item in enumerate(t.interface.items_tree):
            v=getattr(item,'default_value',None)
            if isinstance(v,bpy.types.ID):result[path+'/interface/'+str(index)]=v
        for index,node in enumerate(t.nodes):
            current=path+'/node/'+str(index);properties(dict(node.items()),current+'/properties')
            for rna in node.bl_rna.properties:
                if rna.identifier in ('rna_type','id_data') or rna.type!='POINTER':continue
                v=getattr(node,rna.identifier,None)
                if isinstance(v,bpy.types.ID):result[current+'/rna/'+rna.identifier]=v
            for side in ('inputs','outputs'):
                for number,socket in enumerate(getattr(node,side)):
                    v=getattr(socket,'default_value',None)
                    if isinstance(v,bpy.types.ID):result[current+'/'+side+'/'+str(number)]=v
            image=getattr(node,'image',None)
            if image:properties(dict(image.items()),current+'/image-properties')
            if getattr(node,'node_tree',None):visit(node.node_tree,current+'/group')
        from building_creator.blender.compositor_provider import profile_references
        for path,group in profile_references(t):visit(group,path+'/group')
    visit(tree,'root');return result


def interface_facts(tree,resolver):
    items=list(tree.interface.items_tree);indices={item.as_pointer():index for index,item in enumerate(items)};result=[]
    for item in items:
        default=getattr(item,'default_value',None)
        parent=item.parent;parent_ref=None
        if parent:
            if parent.as_pointer() in indices:parent_ref=indices[parent.as_pointer()]
            elif parent.item_type=='PANEL' and parent.parent is None and parent.id_data==tree:
                # Blender5.2 gives top-level sockets a real implicit root
                # panel which is deliberately absent from items_tree.
                parent_ref=['ROOT',parent.name,semantic_values(parent)]
            else:raise ValueError('합성 소켓의 실제 상위 패널 연결을 보존할 수 없습니다: '+tree.name_full)
        result.append([item.item_type,getattr(item,'identifier',None),item.name,semantic_values(item),
                       parent_ref,
                       resolver(default) if isinstance(default,bpy.types.ID) else None])
    return result


def _bind_native_references(tree,owner):
    if REFERENCES in tree or REFERENCE_PATHS in tree:raise ValueError('사용자 합성 데이터와 새 관리 참조 키가 겹칩니다. 원본을 보존합니다.')
    current=_native_references(tree);paths={stable_id('cref',owner,path):path for path in sorted(current)}
    tree[REFERENCES]={key:current[path] for key,path in paths.items()};tree[REFERENCE_PATHS]=canonical_json(paths)


def _reference_resolver(tree):
    paths=json.loads(tree[REFERENCE_PATHS]);stored=tree[REFERENCES];current=_native_references(tree)
    if set(paths)!=set(stored) or set(paths.values())!=set(current):raise ValueError('합성의 실제 ID 연결 목록이 변경됐습니다.')
    tokens={}
    for key,path in sorted(paths.items()):
        target=stored[key]
        if not isinstance(target,bpy.types.ID) or target!=current[path]:raise ValueError('합성의 실제 ID가 교체·분리됐습니다: '+path)
        tokens.setdefault(target.as_pointer(),key)
    def resolve(target):
        key=tokens.get(target.as_pointer())
        if key is None:raise ValueError('대응하지 않은 합성 ID 참조입니다. 이름으로 추측하지 않습니다.')
        return [target.bl_rna.identifier,key]
    return resolve


def _has_curves(tree):
    seen=set()
    def visit(t):
        if t.as_pointer() in seen:return False
        seen.add(t.as_pointer())
        return any(curve_mapping_facts(n) is not None or getattr(n,'node_tree',None) and visit(n.node_tree) for n in t.nodes)
    return visit(tree)


def flags(scene):return {'use_nodes':scene.use_nodes,'use_compositing':scene.render.use_compositing,'precision':scene.render.compositor_precision}


def set_flags(scene,values):
    scene.use_nodes=values['use_nodes'];scene.render.use_compositing=values['use_compositing'];scene.render.compositor_precision=values['precision']


def prepare_save():
    """Anchor legacy packed labels only after exact committed-state validation.

    This is a save-time derived-resource migration, never a read/diagnostic
    repair. Raw SceneLook documents and packed bytes stay unchanged. A direct
    edit anywhere in a candidate blocks the migration before the first write.
    """
    from building_creator.blender.adapters.scene_look import load_look
    resources=[];images={}
    for scene in bpy.data.scenes:
        tree=compositor_output.target(scene).compositing_node_group
        if not scene.get('bc_compositor_original_set') or tree is None:continue
        doc=load_look(scene)
        if doc is None:raise ValueError('저장할 합성의 권위 문서가 없습니다: '+scene.name_full)
        resource=CompositorResource(scene);resource.owner=doc.building_id;resource.protect(tree)
        from building_creator.blender.adapters.restoration import value
        resources.append((resource,tree,tree['bc_look_realized'],{k:value(tree.get(k)) for k in ('bc_compositor_observation_version',REFERENCES,REFERENCE_PATHS)}))
        for ref in stored_references(tree):
            image=compositor_inputs.resolve(ref)
            if image.filepath.startswith('//'):
                images[image.as_pointer()]=(image,image.filepath,str(Path(bpy.path.abspath(image.filepath,library=image.library)).resolve()))
    if not images and all(meta['bc_compositor_observation_version']==3 for _,_,_,meta in resources):return
    try:
        for image,previous,absolute in images.values():image.filepath=absolute
        for resource,tree,previous,meta in resources:
            if meta['bc_compositor_observation_version']!=3:_bind_native_references(tree,resource.owner)
            tree['bc_compositor_observation_version']=3
            tree['bc_look_realized']=resource.actual(tree)
        for resource,tree,previous,meta in resources:resource.protect(tree)
    except BaseException:
        for image,previous,absolute in images.values():image.filepath=previous
        for resource,tree,previous,meta in resources:
            for key,v in meta.items():scene_property(tree,key,v)
            tree['bc_look_realized']=previous
        raise


def tree_facts(tree,*,identity=False):
    if tree is None:return None
    from building_creator.blender.adapters.scene_look import source_animation_facts
    from building_creator.blender.compositor_capture import _custom,_pointer
    version=tree.get('bc_compositor_observation_version',1)
    if version not in (1,2,3):raise ValueError('새 합성 관찰 형식은 읽기 전용입니다.')
    resolver=_pointer if identity else _reference_resolver(tree) if version==3 else None
    seen=set();trees=[];images={}
    def visit(t):
        if t.as_pointer() in seen:return
        seen.add(t.as_pointer());links=[]
        for n in t.nodes:
            if getattr(n,'node_tree',None):visit(n.node_tree)
            if getattr(n,'scene',None):links.append([n.name,resolver(n.scene) if resolver else n.scene.name_full])
            im=getattr(n,'image',None)
            if im is not None and im.as_pointer() not in images:
                if im.source not in ('FILE','GENERATED'):raise ValueError('동적 이미지 입력의 합성 원복은 명시적 제공자 검증이 필요합니다: '+im.name)
                packed=bytes(im.packed_file.data) if im.packed_file else None
                external=None
                if im.source=='FILE' and not packed:
                    p=Path(bpy.path.abspath(im.filepath,library=im.library)).resolve()
                    if not p.is_file():raise ValueError('사용자 합성 입력 원본 파일이 끊어졌습니다: '+im.name)
                    external=hashlib.sha256(p.read_bytes()).hexdigest()
                images[im.as_pointer()]=[_pointer(im) if identity else im.get('bc_compositor_image_id'),hashlib.sha256(packed).hexdigest() if packed else external,im.alpha_mode,im.use_half_precision,im.is_dirty]
                if version==3 or identity:images[im.as_pointer()].append([resolver(im),_image_properties(im)])
        def portable(v):
            if isinstance(v,bpy.types.ID):
                if resolver:return resolver(v)
                raise ValueError('사용자 합성의 미지 ID 속성은 원본을 보존하고 명시적 대응부터 처리해야 합니다.')
            if hasattr(v,'to_dict'):return portable(v.to_dict())
            if hasattr(v,'to_list'):return portable(v.to_list())
            if isinstance(v,dict):return {k:portable(x) for k,x in v.items()}
            if isinstance(v,(list,tuple)):return [portable(x) for x in v]
            return v
        if not identity and t.animation_data:raise ValueError('애니메이션 합성 꼬리의 프레임별 캡처는 후속 구현입니다. 원본을 보존합니다.')
        opaque={k:('SAVED_NATIVE_VFX_REFERENCE' if not identity and k=='bc_compositor_vfx_source' else portable(v)) for k,v in t.items() if k not in ('bc_look_realized',)}
        node_custom=[{k:portable(v) for k,v in node.items()} for node in t.nodes]
        row=[_pointer(t) if identity else None,semantic_values(t),source_animation_facts(t),opaque,links,node_custom]
        if version==3 or identity:row.append([interface_facts(t,resolver),[[node.name,node.label] for node in t.nodes]])
        trees.append(row)
        from building_creator.blender.compositor_provider import profile_references
        for _,group in profile_references(t):visit(group)
    def _image_properties(image):
        # The same portable rules apply to user image extensions as node data.
        def convert(v):
            if isinstance(v,bpy.types.ID):return resolver(v)
            if hasattr(v,'to_dict'):v=v.to_dict()
            if hasattr(v,'to_list'):v=v.to_list()
            if isinstance(v,dict):return {k:convert(x) for k,x in v.items()}
            if isinstance(v,(tuple,list)):return [convert(x) for x in v]
            return v
        return convert(dict(image.items()))
    visit(tree);return {'nodes':node_signature(tree,{},canonical_paths=version>=2 and not identity,curve_mappings=version==3 or identity,id_resolver=resolver),'trees':trees,'images':list(images.values())}


class CompositorResource:
    def __init__(self,scene):self.scene=scene;self.groups=[];self.created_scenes=[];self.saved=None;self.previous_images=[];self.selected_source=None;self.selected_tail_sources={};self.selected_prepared=None;self.selected_frames={}

    def target(self):return compositor_output.target(self.scene)

    def tree(self):return self.target().compositing_node_group

    def signature(self):
        from building_creator.blender.compositor_capture import _pointer
        result=self.target()
        return {'tree':tree_facts(result.compositing_node_group,identity=True),'flags':flags(result),'source_flags':flags(self.scene),'output':compositor_output.facts(result,_pointer,version=4) if result!=self.scene else None,'binding':{k:_pointer(self.scene[k]) if isinstance(self.scene.get(k),bpy.types.ID) else self.scene.get(k) for k in KEYS}}

    def snapshot(self,owner):
        self.owner=owner;self.groups=[];self.created_scenes=[];self.previous_images=[];result=self.target();self.saved={'tree':result.compositing_node_group,'flags':flags(result),'target':result if result!=self.scene else None,'target_state':compositor_output.state(result) if result!=self.scene else None,'binding':{k:self.scene.get(k) for k in KEYS},'signature':self.signature()};return self.saved

    def protect(self,tree):
        if tree is None or tree.get('bc_scene_look_id')!=self.owner or tree.get('bc_locked') or tree.get('bc_detached') or tree.get('bc_look_realized')!=self.actual(tree):
            raise ValueError('합성 노드·연결·소켓·이미지의 직접 수정/잠금/분리를 먼저 보존하세요: '+self.owner)
        graph=json.loads(tree['bc_compositor_inner_graph']);inners=[n for n in tree.nodes if n.get('bc_compositor_effect')]
        if graph.get('frames'):
            from building_creator.blender.compositor_series import verify
            verify(tree,graph,self.owner)
        elif graph.get('stages'):
            if len(inners)!=2 or {n.get('bc_compositor_stage') for n in inners}!={'PRE','POST'}:raise ValueError('독립 합성의 앞/뒤 효과 그룹이 누락·중복됐습니다.')
            for node in inners:compositor_graph.verified(node.node_tree,graph['stages'][node['bc_compositor_stage']])
        else:
            if len(inners)!=1:raise ValueError('합성 효과 그룹이 누락·중복됐습니다.')
            compositor_graph.verified(inners[0].node_tree,graph)
        if flags(self.target())!={'use_nodes':True,'use_compositing':True,'precision':'FULL'}:raise ValueError('합성 이후 사용자가 변경한 렌더/정밀도 설정을 먼저 보존하세요.')

    def _allocate(self,source=None):
        tree=created('node_groups',source.copy() if source else bpy.data.node_groups.new('BC composed scene','CompositorNodeTree'));self.groups.append(tree)
        tree.use_fake_user=False;tree['bc_scene_look_id']=self.owner;return tree

    def _copy(self,source):
        memo={};stack=set()
        def copy(t):
            if t.as_pointer() in stack:raise ValueError('순환 사용자 합성 그룹을 자동 교체하지 않습니다.')
            if t.as_pointer() in memo:return memo[t.as_pointer()]
            stack.add(t.as_pointer());new=self._allocate(t);memo[t.as_pointer()]=new
            for n in new.nodes:
                if getattr(n,'node_tree',None) and n.node_tree.bl_idname=='CompositorNodeTree':n.node_tree=copy(n.node_tree)
            from building_creator.blender.compositor_provider import PROFILE
            def defaults(v):
                if isinstance(v,bpy.types.NodeTree):return copy(v)
                if hasattr(v,'to_dict'):v=v.to_dict()
                if hasattr(v,'to_list'):v=v.to_list()
                if isinstance(v,dict):return {k:defaults(x) for k,x in v.items()}
                if isinstance(v,(list,tuple)):return [defaults(x) for x in v]
                return v
            if PROFILE in new and new.get('bc_prepared_tail_id'):new[PROFILE]=defaults(new[PROFILE])
            stack.remove(t.as_pointer());return new
        return copy(source)

    def apply(self,change):
        old=self.tree()
        if self.scene.get('bc_compositor_original_set'):
            self.protect(old);self.previous_images=[(compositor_inputs.resolve(ref),ref) for ref in {r['image_id']:r for r in stored_references(old)}.values()]
        elif old and old.get('bc_scene_look_id'):raise ValueError('다른 합성 소유자의 그래프를 덮어쓰지 않습니다.')
        if change.kind=='DELETE':
            if not self.scene.get('bc_compositor_original_set'):raise ValueError('복원할 원본 합성 참조가 없습니다.')
            if self.target()==self.scene:
                self.scene.compositing_node_group=self.scene.get('bc_compositor_original');set_flags(self.scene,json.loads(self.scene['bc_compositor_original_flags']))
            elif any(w.scene==self.target() for w in bpy.context.window_manager.windows):raise ValueError('결과 장면을 표시 중인 창을 먼저 원본 장면으로 전환하세요.')
            for k in KEYS:scene_property(self.scene,k,None)
            return
        settings=change.after.payload['geometry']['settings']
        from building_creator.core.compositor_sequence import is_sequence
        if is_sequence(settings):
            from building_creator.blender.compositor_series import build
            build(self,change,old);return
        if settings.get('prepared_tail'):
            self.apply_isolated(change,old);return
        if self.target()!=self.scene:raise ValueError('독립 결과 장면을 먼저 복원한 뒤 출력 모드를 바꾸세요.')
        from building_creator.blender.compositor_tail import require_static_writer
        require_static_writer(self.scene)
        g=change.after.payload['geometry'];settings=g['settings'];graph=g['graph'];source=self.scene.get('bc_compositor_original') if self.scene.get('bc_compositor_original_set') else old
        source_flags=json.loads(self.scene['bc_compositor_original_flags']) if self.scene.get('bc_compositor_original_set') else flags(self.scene)
        # In Blender5.2 use_nodes is a legacy UI flag: an assigned tree still
        # renders when it is False. The native render.use_compositing gate is
        # authoritative. Retain an inactive tail without activating it.
        active_source=source if source_flags['use_compositing'] else None
        # Resolve ALL required inputs before allocating or changing a scene.
        for reference in references(settings):compositor_inputs.resolve(reference)
        if source is not None:tree_facts(source,identity=True)
        tails=settings.get('tail_inputs',[]);bindings={};tail_paths={tuple(item['node_path']):item for item in tails}
        for item in tails:
            _,node=node_at(active_source,item['node_path']);source_id=item['source_id'];target=self.selected_tail_sources.get(source_id)
            if target is None and old and old.get('bc_scene_look_id')==self.owner:target=old.get('bc_compositor_tail_sources',{}).get(source_id)
            if not isinstance(target,bpy.types.Scene) or node.bl_idname!='CompositorNodeRLayers' or node.scene!=target or target==self.scene or node.layer!=item['layer'] or set(item['inputs'])!={s.identifier for s in node.outputs if s.is_linked}:raise ValueError('보조 장면의 실제 ID·레이어·출력 참조가 변경됐습니다: '+source_id)
            bindings[source_id]=target
        capture=settings.get('capture');vfx_source=None
        if capture:
            vfx_source=self.selected_source
            if vfx_source is None and self.scene.get('bc_compositor_source_set')==capture['source_set_id']:vfx_source=self.scene.get('bc_compositor_vfx_collection')
            if vfx_source is None or vfx_source not in self.scene.collection.children_recursive:raise ValueError('명시적으로 선택한 실제 VFX 컬렉션 참조가 필요합니다.')
        root=self._copy(active_source) if active_source else self._allocate();inner=compositor_graph.build(graph);self.groups.append(inner)
        effect=root.nodes.new('CompositorNodeGroup');effect.node_tree=inner;effect['bc_compositor_effect']=True;effect.label='배경 → VFX 투과/발광 → 전체 보정'
        for role,ref in settings['inputs'].items():
            output=compositor_inputs.socket(root,ref);output.node['bc_compositor_capture_role']=role
            if role in effect.inputs:root.links.new(output,effect.inputs[role])
        full=settings['inputs']['FULL'];captured_layer=full.get('layer');replaced=0
        if active_source:
            for t in self.groups[:]:
                if t==inner:continue
                for n in list(t.nodes):
                    if n.bl_idname!='CompositorNodeRLayers':continue
                    used=[link for socket in n.outputs for link in socket.links]
                    if not used:continue
                    if n.scene not in (None,self.scene):continue # explicit, verified path binding below
                    if n.layer!=captured_layer:raise ValueError('선택하지 않은 장면/레이어의 입력을 추측으로 대체하지 않습니다: '+n.name+' / '+n.layer)
                    if t!=root:raise ValueError('중첩 Render Layers의 효과 삽입은 명시적 제공자 연결이 먼저 필요합니다: '+n.name)
                    for link in used:
                        port=link.from_socket.identifier
                        if port=='Image':output=effect.outputs['Image'];replaced+=1
                        else:output=compositor_inputs.socket(t,{**full,'channel':port})
                        t.links.new(output,link.to_socket)
            from building_creator.blender.compositor_tail import sources
            actual_sources=sources(self.scene,tree=active_source,enabled=True)
            if {tuple(s['node_path']) for s in actual_sources}!=set(tail_paths):raise ValueError('선택하지 않은 보조 장면 입력을 생략하지 않습니다. 다시 캡처하세요.')
            for item in tails:
                target,n=node_at(root,item['node_path'])
                for socket in n.outputs:
                    links=list(socket.links)
                    if not links:continue
                    output=compositor_inputs.socket(target,item['inputs'][socket.identifier]);output.node['bc_compositor_tail_source']=item['source_id']
                    for link in links:target.links.new(output,link.to_socket)
            if not replaced:raise ValueError('원본 합성의 명시적 Render Layers Image 연결이 없습니다. 원본 출력을 우회하지 않습니다.')
        else:
            root.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');output=root.nodes.new('NodeGroupOutput');root.links.new(effect.outputs['Image'],output.inputs['Image'])
        if not self.scene.get('bc_compositor_original_set'):
            self.scene['bc_compositor_original_set']=True;scene_property(self.scene,'bc_compositor_original',old);self.scene['bc_compositor_original_flags']=canonical_json(flags(self.scene))
        root['bc_compositor_observation_version']=3
        root['bc_look_component']=change.component_id;root['bc_look_plan_hash']=change.after.hash;root['bc_compositor_inner_graph']=canonical_json(graph);root['bc_compositor_inputs']=canonical_json(settings['inputs'])
        if tails:
            if 'bc_compositor_tail_sources' in root or 'bc_compositor_tail_inputs' in root:raise ValueError('사용자 합성의 보조 입력 키 충돌을 먼저 보존하세요.')
            root['bc_compositor_tail_inputs']=canonical_json(tails);root['bc_compositor_tail_sources']=bindings
        if capture:
            root['bc_compositor_capture']=canonical_json(capture);root['bc_compositor_vfx_source']=vfx_source;self.scene['bc_compositor_vfx_collection']=vfx_source;self.scene['bc_compositor_source_set']=capture['source_set_id']
        self.scene.compositing_node_group=root;set_flags(self.scene,{'use_nodes':True,'use_compositing':True,'precision':'FULL'});_bind_native_references(root,self.owner);root['bc_look_realized']=self.actual(root);self.protect(root)

    def actual(self,tree):
        if tree.get('bc_compositor_observation_version',1)<3 and _has_curves(tree):
            raise ValueError('이전 합성의 커브 관찰 기준이 없습니다. 현재 그래프를 보존한 뒤 명시적으로 복구하세요: '+tree.get('bc_scene_look_id','?'))
        graph=json.loads(tree.get('bc_compositor_inner_graph','{}'))
        if graph.get('frames'):
            from building_creator.blender.compositor_series import verify
            verify(tree,graph,tree['bc_scene_look_id'])
        for ref in {r['image_id']:r for r in stored_references(tree)}.values():compositor_inputs.resolve(ref)
        tails=json.loads(tree.get('bc_compositor_tail_inputs','[]'));bindings=tree.get('bc_compositor_tail_sources',{})
        if set(bindings)!={item['source_id'] for item in tails}:raise ValueError('보조 합성 입력의 실제 소유 참조가 누락·중복됐습니다.')
        for item in tails:
            _,node=node_at(tree,item['node_path']);target=bindings[item['source_id']]
            if not isinstance(target,bpy.types.Scene) or node.scene!=target or node.layer!=item['layer']:raise ValueError('보조 합성 입력의 실제 장면·레이어가 변경·분리됐습니다: '+item['source_id'])
        if tree.get('bc_compositor_capture'):
            c=json.loads(tree['bc_compositor_capture']);source=tree.get('bc_compositor_vfx_source')
            if source is None or source!=self.scene.get('bc_compositor_vfx_collection') or c['source_set_id']!=self.scene.get('bc_compositor_source_set') or source not in self.scene.collection.children_recursive:raise ValueError('캡처의 실제 VFX 소유 참조가 변경·분리됐습니다.')
        result=self.target()
        if tree.get('bc_compositor_prepared_reference'):
            from building_creator.blender import compositor_prepared
            reference=json.loads(tree['bc_compositor_prepared_reference']);compositor_prepared.verify(tree.get('bc_compositor_prepared_source'),reference)
            if reference['version']==3:compositor_output.verify_colors(result,tree['bc_compositor_prepared_source'][compositor_output.COLOR])
            c=json.loads(tree['bc_compositor_capture']);retained=[]
            if self.saved and self.saved['target']==result and self.saved['tree']!=tree:
                previous=self.saved['tree']
                if previous.get('bc_scene_look_id')!=self.owner or tree_facts(previous,identity=True)!=self.saved['signature']['tree']:raise ValueError('보존 중인 이전 합성 노드가 변경됐습니다.')
                retained.append(previous)
            compositor_output.protect(self.scene,result,tree,self.owner,c['output_scene_id'],retained_roots=retained)
            if tree.get('bc_compositor_output_scene')!=result or tree.get('bc_compositor_source_scene')!=self.scene:raise ValueError('독립 합성의 실제 출력/원본 장면 참조가 변경됐습니다.')
            return digest({'tree':tree_facts(tree),'flags':flags(result),'output':compositor_output.facts(result,_reference_resolver(tree),version=tree.get('bc_compositor_output_observation_version',1))})
        return digest({'tree':tree_facts(tree),'flags':flags(self.scene)})

    def bindings(self,owner):
        self.owner=owner
        tree=self.tree()
        if not tree or tree.get('bc_scene_look_id')!=owner:return []
        return [{'component_id':tree.get('bc_look_component'),'plan_hash':tree.get('bc_look_plan_hash'),'realized_hash':tree.get('bc_look_realized'),'actual_hash':self.actual(tree)}]

    def _remove(self,groups):
        pending=list(groups)
        while pending:
            removed=[]
            for tree in pending:
                if not tree.users and tree.get('bc_scene_look_id')==self.owner:bpy.data.node_groups.remove(tree);removed.append(tree)
            if not removed:break
            pending=[t for t in pending if t not in removed]
        return pending

    def restore(self,snapshot,*,preserve_edits=False):
        current_target=self.target()
        if preserve_edits:
            current=self.tree()
            if current is not None and current!=snapshot['tree']:
                index=1
                while 'bc_compositor_recovered_'+str(index) in self.scene:index+=1
                self.scene['bc_compositor_recovered_'+str(index)]=current
                if current_target!=self.scene:self.scene['bc_compositor_recovered_scene_'+str(index)]=current_target
        target=snapshot['target'] or self.scene
        # With a copied derived result, the retained Scene was never written.
        # Leave its tree/settings/curves intact, including subsequent user edits.
        retained_untouched=snapshot['target'] is not None and current_target!=target
        if not retained_untouched:
            target.compositing_node_group=snapshot['tree'];set_flags(target,snapshot['flags'])
            if snapshot['target_state']:compositor_output.restore_state(target,snapshot['target_state'])
        for k,value in snapshot['binding'].items():scene_property(self.scene,k,value)
        if not preserve_edits:
            for scene in self.created_scenes:scene.compositing_node_group=None
            pending=self._remove(self.groups)
            for scene in self.created_scenes:compositor_output.remove_unreferenced(scene)
            self._remove(pending)

    def commit(self):
        old=self.saved['tree']
        if old is None or old==self.tree() or old.get('bc_scene_look_id')!=self.owner:return
        current=self.tree()
        live_inputs={ref['image_id'] for ref in stored_references(current)} if current and current.get('bc_scene_look_id')==self.owner else set()
        previous_target=self.saved['target']
        if previous_target is not None and previous_target!=self.target():previous_target.compositing_node_group=None
        sources={};groups=[];seen=set()
        if json.loads(old.get('bc_compositor_inner_graph','{}')).get('frames'):
            from building_creator.blender.compositor_series import frame_sources,CONFIG
            from building_creator.core.compositor_sequence import frame_config
            config=json.loads(old[CONFIG])
            for frame,source in frame_sources(old).items():sources[source.as_pointer()]=(source,frame_config(config,frame)['prepared_tail'])
        def visit(t,frame=False):
            if t.as_pointer() in seen:return
            seen.add(t.as_pointer());groups.append(t)
            prepared=t.get('bc_compositor_prepared_source') if t==old or frame else None
            if prepared is not None:sources[prepared.as_pointer()]=(prepared,json.loads(t['bc_compositor_prepared_reference']))
            for n in t.nodes:
                if getattr(n,'node_tree',None) and n.node_tree.get('bc_scene_look_id')==self.owner:
                    is_frame=t==old and bool(json.loads(old.get('bc_compositor_inner_graph','{}')).get('frames')) and 'bc_compositor_series_frame' in n
                    visit(n.node_tree,is_frame)
            from building_creator.blender.compositor_provider import profile_references
            for _,g in profile_references(t):
                if g.get('bc_scene_look_id')==self.owner:visit(g)
        visit(old);pending=self._remove(groups)
        if previous_target is not None and previous_target!=self.target():compositor_output.remove_unreferenced(previous_target)
        self._remove(pending)
        for prepared,reference in sources.values():
            if not prepared.users and not bpy.data.user_map(subset={prepared}).get(prepared):
                from building_creator.blender import compositor_prepared
                compositor_prepared.verify(prepared,reference);source_groups=compositor_prepared.groups(prepared);source_images={n.image for t in source_groups for n in t.nodes if getattr(n,'image',None) and n.image.get(compositor_prepared.IMAGE_OWNER)==reference['tree_id']};compositor_prepared.release(source_groups)
                for image in source_images:
                    if image.get('bc_compositor_image_id') not in live_inputs and not image.users and not bpy.data.user_map(subset={image}).get(image):bpy.data.images.remove(image)
        # An inactive sequence guide is still owned by the current manifest.
        # Native rendering can leave its custom ID-pointer user count at zero;
        # that count is not permission to destroy an authoritative live input.
        for image,ref in self.previous_images:
            if ref['image_id'] not in live_inputs and not image.users and not bpy.data.user_map(subset={image}).get(image):
                compositor_inputs.verify(image,ref);bpy.data.images.remove(image)

    def apply_isolated(self,change,old):
        from building_creator.blender import compositor_prepared
        settings=change.after.payload['geometry']['settings'];capture=settings['capture'];reference=settings['prepared_tail'];graph=change.after.payload['geometry']['graph']
        if self.scene.get('bc_compositor_original_set') and self.target()==self.scene:raise ValueError('기존 장면 내 합성을 먼저 복원한 뒤 독립 결과로 전환하세요.')
        source=self.selected_prepared
        if source is None and old:source=old.get('bc_compositor_prepared_source')
        compositor_prepared.verify(source,reference)
        existing=self.target()
        if old is not None and existing!=self.scene and compositor_output.COLOR in source:
            # Earlier captures did not bind the sequencer color-space name.
            # A new capture may leave its exact current value alone, but must
            # not silently overwrite an unrecorded user override on migration.
            previous=old.get('bc_compositor_prepared_source')
            if previous is not None and compositor_output.COLOR not in previous and existing.sequencer_colorspace_settings.name!=source[compositor_output.COLOR]['sequencer']['name']:
                raise ValueError('이전 출력의 시퀀서 색공간 기준이 없어 덮어쓰지 않습니다. 기존 결과를 명시적으로 보존하세요: '+str(existing.get('bc_compositor_result_id','?')))
        for ref in references(settings):compositor_inputs.resolve(ref)
        vfx=self.selected_source or self.scene.get('bc_compositor_vfx_collection')
        if vfx is None or vfx not in self.scene.collection.children_recursive:raise ValueError('독립 합성의 실제 VFX 선택이 끊어졌습니다.')
        root=self._isolated_root(settings,graph,source)
        result=self.target()
        if result==self.scene:
            result=compositor_output.create(self.scene,self.owner,capture,defaults=root);self.created_scenes.append(result)
            self.scene['bc_compositor_original_set']=True;scene_property(self.scene,'bc_compositor_original',self.scene.compositing_node_group);self.scene['bc_compositor_original_flags']=canonical_json(flags(self.scene));self.scene[compositor_output.KEY]=result
        else:
            result=compositor_output.writable_result(self,result,root);compositor_output.configure(result,capture,defaults=root)
        root['bc_compositor_output_observation_version']=4 if root.get(compositor_output.COLOR,{}).get('version')==2 else 3
        root['bc_compositor_observation_version']=3;root['bc_look_component']=change.component_id;root['bc_look_plan_hash']=change.after.hash;root['bc_compositor_inner_graph']=canonical_json(graph);root['bc_compositor_inputs']=canonical_json(settings['inputs']);root['bc_compositor_capture']=canonical_json(capture);root['bc_compositor_vfx_source']=vfx
        root['bc_compositor_prepared_reference']=canonical_json(reference);root['bc_compositor_prepared_source']=source;root['bc_compositor_output_scene']=result;root['bc_compositor_source_scene']=self.scene
        self.scene['bc_compositor_vfx_collection']=vfx;self.scene['bc_compositor_source_set']=capture['source_set_id'];result.compositing_node_group=root;set_flags(result,{'use_nodes':True,'use_compositing':True,'precision':'FULL'});_bind_native_references(root,self.owner);root['bc_look_realized']=self.actual(root);self.protect(root)

    def _isolated_root(self,settings,graph,source):
        from building_creator.blender import compositor_prepared
        root=self._copy(source)
        # This table belongs to the verified derived input. Rebind copied
        # children; never strip a user's unknown/reference table in a live tail.
        for key in (REFERENCES,REFERENCE_PATHS):del root[key]
        effects={}
        for stage in ('PRE','POST'):
            inner=compositor_graph.build(graph['stages'][stage]);self.groups.append(inner);effect=root.nodes.new('CompositorNodeGroup');effect.node_tree=inner;effect['bc_compositor_effect']=True;effect['bc_compositor_stage']=stage;effects[stage]=effect
            for role,ref in settings['inputs'].items():
                if stage=='POST' and role=='FULL':continue
                if role in effect.inputs:root.links.new(compositor_inputs.socket(root,ref),effect.inputs[role])
        replaced=0
        for node in list(root.nodes):
            if not node.get(compositor_prepared.PORT):continue
            for link in [link for socket in node.outputs for link in socket.links]:root.links.new(effects['PRE'].outputs['Image'],link.to_socket);replaced+=1
        if not replaced:raise ValueError('준비된 꼬리의 실제 주 Image 연결이 없습니다.')
        outputs=[n for n in root.nodes if n.bl_idname=='NodeGroupOutput' and n.is_active_output]
        if len(outputs)!=1 or outputs[0].inputs.get('Image') is None or len(outputs[0].inputs['Image'].links)!=1:raise ValueError('준비 꼬리의 실제 최종 Image 출력이 필요합니다.')
        socket=outputs[0].inputs['Image'];previous=socket.links[0].from_socket;root.links.new(previous,effects['POST'].inputs['FULL']);root.links.new(effects['POST'].outputs['Image'],socket)
        return root
