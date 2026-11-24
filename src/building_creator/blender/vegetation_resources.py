"""Explicit read-only static Asset copies of native scatter prototypes."""
from copy import deepcopy
import json
import hashlib
import sys
from array import array
import bpy
from mathutils import Matrix,Vector,Quaternion,Euler
from building_creator.application.commands import vegetation_resources as data,village_assets
from building_creator.application.commands.material_resources import geometry_resources,ASSET_KEY,required_capabilities
from building_creator.core.values import digest,stable_id,Transform,canonical_json
from building_creator.core.vegetation_catalog import entries,resource_key
from building_creator.blender.resource_ownership import ResourceOwner,scope,created
from building_creator.blender.observation import mesh_signature,buffer_hash,material_signature,node_signature,semantic_values
from building_creator.blender.adapters.restoration import value

_OBJECT_DERIVED={'bc_environment_resource','bc_vegetation_asset','bc_vegetation_family','bc_vegetation_variant','bc_vegetation_copy_binding'}
_MESH_DERIVED={'bc_environment_owned','bc_mesh_layers_contract','bc_corner_normals_contract'}
_INTERNAL_ATTRIBUTES={'.edge_verts','.corner_vert','.corner_edge','.select_vert','.select_edge','.select_poly'}


def _plain(item):
    if isinstance(item,dict):return {k:_plain(v) for k,v in item.items()}
    if isinstance(item,(list,tuple,Matrix,Vector,Quaternion,Euler)):return [_plain(v) for v in item]
    return item


def _custom(obj,excluded=()):
    result={k:value(v) for k,v in obj.items() if k not in excluded};canonical_json(result);return result


def _typed_custom_state(group,collection):
    values={'group':_custom(group,{'bc_copied_resource_fingerprint'}),'collection':_custom(collection),
            'nodes':[_custom(n) for n in group.nodes],
            'objects':[[_custom(o),_custom(o.data)] for o in sorted(collection.objects,key=lambda o:o.name)]}
    raw=json.dumps(values,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
    return hashlib.sha256(raw).hexdigest()


def _normal_encoding(mesh):
    if not mesh.has_custom_normals:return None
    attribute=mesh.attributes.get('custom_normal')
    if tuple(bpy.app.version[:2])!=(5,2) or attribute is None or attribute.data_type!='INT16_2D' or attribute.domain!='CORNER':raise ValueError('정확한 정적 식생 법선 복사는 Blender5.2의 명시적 저장 형식이 필요합니다.')
    values=array('i',[0])*len(attribute.data)*2;attribute.data.foreach_get('value',values);shorts=array('h',values)
    if sys.byteorder!='little':shorts.byteswap()
    return data.normal_encoding(shorts.tobytes(),len(attribute.data))


def restore_normals(mesh,encoding,expected):
    if tuple(bpy.app.version[:2])!=(5,2):raise ValueError('정확한 식생 법선 복사는 Blender5.2가 필요합니다.')
    raw=data.normal_bytes(encoding,len(mesh.loops));shorts=array('h');shorts.frombytes(raw)
    if sys.byteorder!='little':shorts.byteswap()
    attribute=mesh.attributes.get('custom_normal') or mesh.attributes.new('custom_normal','INT16_2D','CORNER')
    if attribute.data_type!='INT16_2D' or attribute.domain!='CORNER':raise ValueError('식생 법선 저장 속성이 충돌합니다.')
    attribute.data.foreach_set('value',array('i',shorts));mesh.update();actual=array('f',[0])*len(mesh.corner_normals)*3;mesh.corner_normals.foreach_get('vector',actual)
    wanted=array('f',[v for face in expected for normal in face for v in normal])
    if actual.tobytes()!=wanted.tobytes():raise ValueError('식생 법선의 실제 저장 복원이 원본과 다릅니다.')


def _state(group,collection,material_copies=None):
    observations={}
    for obj in collection.objects:
        unknown=[a.name for a in obj.data.attributes if a.name.startswith('.') and a.name not in _INTERNAL_ATTRIBUTES]
        if unknown:raise ValueError('복사할 수 없는 숨김 식생 속성을 생략하지 않습니다: '+obj.name+' / '+', '.join(unknown))
    from building_creator.blender.material_resources import capture as capture_material
    def material_state(material):
        if material is None:return None
        key=(material.as_pointer(),material.session_uid)
        if key not in observations:
            record=capture_material(material,explicit=True)
            observations[key]=[record['format'],record['version'],record['sha256']]
            if material_copies is not None and key not in material_copies:material_copies[key]=(material,record)
        return observations[key]
    return digest({'graph':node_signature(group,{}),'graph_custom':_custom(group,{'bc_copied_resource_fingerprint'}),'node_custom':[_custom(n) for n in group.nodes],
        'collection':[_custom(collection),list(collection.instance_offset),collection.hide_viewport,collection.hide_render],
        'objects':[{'type':o.type,'matrix':list(map(list,o.matrix_world)),'properties':_plain(semantic_values(o)),'custom':_custom(o),'mesh_custom':_custom(o.data),'mesh':mesh_signature(o.data),'normals':buffer_hash(o.data.corner_normals,'vector',3),'normal_storage':_normal_encoding(o.data),'materials':[(s.link,material_state(s.material),_custom(s.material) if s.material else None) for s in o.material_slots]} for o in sorted(collection.objects,key=lambda o:o.name)]})


def _authored(kind,index,version,expression):
    if version==1:
        from building_creator.generators.vegetation.painterly import geometry
        return geometry(kind,quality='LOW',planters=False)
    if version<5:
        from building_creator.generators.vegetation.environment_pack import geometry
        return geometry(kind,expression,index)
    if version==5:from building_creator.generators.vegetation.family_pack import geometry
    else:from building_creator.generators.vegetation.family_pack_dense import geometry
    return geometry(kind,expression,index)


def _mesh_input(obj,material_copies,material_roles):
    """Supported unmodified-transform meshes need no evaluated auxiliary scene.

    Keep actual slot indices and local material alias identity. Equal shaders
    from distinct original Material IDs must not silently become one material.
    """
    from building_creator.blender.mesh_layers import snapshot
    from building_creator.blender.material_resources import capture as capture_material
    mesh=obj.data;geometry={'kind':'MESH','vertices':[list(v.co) for v in mesh.vertices],'faces':[list(p.vertices) for p in mesh.polygons],
        'face_materials':[p.material_index for p in mesh.polygons],'smooth_faces':[p.use_smooth for p in mesh.polygons],'materials':[],'material_resources':{}}
    geometry.update(snapshot(mesh))
    if mesh.has_custom_normals:geometry['corner_normals']=[[list(mesh.corner_normals[i].vector) for i in p.loop_indices] for p in mesh.polygons]
    for slot in obj.material_slots:
        material=slot.material
        if material is None:raise ValueError('빈 식생 재질 슬롯은 기본 재질로 추측하지 않습니다: '+obj.name)
        identity=(material.as_pointer(),material.session_uid)
        if identity not in material_copies:material_copies[identity]=(material,capture_material(material,explicit=True))
        role=material_roles.setdefault(identity,stable_id('vegmat','static-vegetation-material-v1',len(material_roles)))
        geometry['materials'].append(role);geometry['material_resources'][role]=deepcopy(material_copies[identity][1])
    return geometry


def _assemble(environment,snapshots):
    """Pure detached inputs only; safe to finish after a UI cancellation."""
    from building_creator.assets import Asset
    from building_creator.assets.spatial import bounds
    packages={}
    for gid,version,base,expression,previous,metadata,items in snapshots:
        records=[];bindings={}
        for kind,index,source,geometry,native in items:
            geometry,pool,_=geometry_resources({},geometry)
            actual_lo,actual_hi=bounds(geometry['vertices'])
            document=deepcopy(source);document.pop('content_hash',None)
            # Hash the complete resulting document, including opaque Asset
            # metadata, with only self-referential identity fields replaced.
            # An unchanged explicit re-copy retains exactly the same identity.
            document.update(asset_id='SELF',version='1.0.0',type='STATIC_ASSET',source={**deepcopy(source.get('source',{})),'kind':'DECLARATIVE','locator':'asset://SELF'},adapter_transform={**deepcopy(source.get('adapter_transform',{})),**Transform(space='ASSET').to_dict()})
            document['extensions']={**deepcopy(source.get('extensions',{})),data.PROTOTYPE:native,'org.buildingcreator.geometry':geometry,ASSET_KEY:pool}
            document['compatibility']['required_capabilities']=sorted({data.CAPABILITY,*required_capabilities(pool.values())})
            document['compatibility']['size_range']={**document['compatibility'].get('size_range',{}),'min':[actual_hi[i]-actual_lo[i] for i in range(3)],'max':[actual_hi[i]-actual_lo[i] for i in range(3)]}
            aid=stable_id('ast','vegetation-static-copy-v1',kind,index,digest(document));document['asset_id']=aid;document['source']['locator']='asset://'+aid
            document['content_hash']=digest({k:v for k,v in document.items() if k!='content_hash'})
            records.append(village_assets.record(Asset.from_dict(document),geometry));bindings[data.token(kind,index)]={'asset_id':aid,'asset_version':'1.0.0','content_hash':document['content_hash'],'binding_mode':'EXACT'}
        packages[gid]=data.make(version,base,expression,bindings,records,previous,metadata=metadata,compact=True)
    return data.attach(environment,packages)


def capture(scene,environment,vid):
    steps=capture_steps(scene,environment,vid)
    while True:
        try:next(steps)
        except StopIteration as done:return done.value


def capture_steps(scene,environment,vid,*,submit=None,cancelled=lambda:False,progress=None):
    """Return a transport-only Environment copy and a fresh source validator.

    Static meshes within their authored clearance envelope are supported first.
    Transformed/modified/animated sources and enlarged/ungrounded shapes block;
    neither their original state nor their protections are silently normalized.
    """
    from building_creator.blender.adapters.environment import load_environment_plan,make_scatter_group
    from building_creator.assets.vegetation_catalog import resolve
    from building_creator.assets.spatial import bounds
    from building_creator.blender.village_runtime import inventory
    selected={gid:s for gid,s in environment.data['vegetation'].items() if s.get('owner_id')==vid}
    if not selected:raise ValueError('정적 식생 원본을 복사할 마을과 지면을 명시적으로 선택하세요.')
    raw={k:scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')};before=inventory();states=[];snapshots=[];owner=ResourceOwner();material_copies={};material_roles={}
    try:
        for gid,settings in selected.items():
            if cancelled():raise ValueError('식생 원본 복사 취소')
            version=settings.get('resource_version',1);base=settings.get('resource_base',4);expression=environment.data['villages'][vid].get('expression',environment.data['expression']);reference=data.reference(settings,gid,expression).get('vegetation_resources');key=data.scoped_key(expression,version,base,reference)
            groups=[g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==key]
            if len(groups)!=1:raise ValueError('복사할 식생 자원 연결이 누락·중복됐습니다: '+gid+' / '+key)
            group=groups[0];collections=[n.inputs['Collection'].default_value for n in group.nodes if n.bl_idname=='GeometryNodeCollectionInfo'];layout=data.slots(version)
            if len(collections)!=1 or collections[0] is None or collections[0].children or len(collections[0].objects)!=len(layout):raise ValueError('복사할 식생 원본 구성·변형 순서를 확인하세요: '+gid)
            collection=collections[0]
            if any(o.type!='MESH' for o in collection.objects):raise ValueError('식생 원본은 정적 메시 구성이어야 합니다: '+gid)
            if any(collection.instance_offset) or collection.hide_viewport or collection.hide_render or group.animation_data:raise ValueError('이동·숨김·애니메이션이 있는 식생 자원 컬렉션은 정적 복사로 추측하지 않습니다: '+gid)
            with scope(owner):ref_group=make_scatter_group(key,collection)
            if node_signature(group,{})!=node_signature(ref_group,{}):raise ValueError('식생 분포 노드의 직접 연결 편집은 원본 자산 복사로 대체하지 않습니다: '+gid)
            states.append((group,collection,_state(group,collection,material_copies),_typed_custom_state(group,collection)));items=[];previous=data.inputs(settings['extensions'][data.KEY]) if reference else {}
            for obj,(kind,index) in zip(sorted(collection.objects,key=lambda o:o.name),layout):
                if cancelled():raise ValueError('식생 원본 복사 취소')
                label=gid+' / '+kind+':'+str(index)
                if obj.type!='MESH' or obj.parent or obj.constraints or obj.modifiers or obj.animation_data or obj.data.animation_data or obj.data.shape_keys or obj.matrix_world!=Matrix.Identity(4):raise ValueError('정적 식생 복사는 변환·부모·제약·수정자·애니메이션 없는 원본 메시를 사용하세요. 원본은 유지합니다: '+label)
                if any(slot.link!='DATA' for slot in obj.material_slots):raise ValueError('오브젝트 전용 식생 재질 연결은 정적 데이터 재질로 추측하지 않습니다: '+label)
                if version in (5,6):
                    family,variant=divmod(index,3);source,binding=resolve(kind,expression,family,variant,version)
                    if obj.get('bc_vegetation_asset')!=json.dumps(binding,sort_keys=True) and reference is None:raise ValueError('식생 원본 Asset의 명시적 변형 순서가 다릅니다: '+label)
                else:source,_=resolve(kind,expression,0,index if version>=2 else 0,6)
                if data.token(kind,index) in previous:source=previous[data.token(kind,index)]['asset']
                source_geometry=_authored(kind,index,version,expression);canonical=[list(array('f',p)) for p in source_geometry['vertices']];lo,hi=bounds(canonical);actual_lo,actual_hi=bounds([list(v.co) for v in obj.data.vertices])
                if any(actual_lo[i]<lo[i] or actual_hi[i]>hi[i] for i in range(3)) or actual_lo[2]!=lo[2]:raise ValueError('원래 통과·접지 여유 밖의 식생 형상은 복사로 승인하지 않습니다. 보호 검증이 필요한 원본을 유지하세요: '+label)
                custom=_custom(obj,_OBJECT_DERIVED);mesh_custom=_custom(obj.data,_MESH_DERIVED);properties=_plain(semantic_values(obj));properties.pop('dimensions',None)
                geometry=_mesh_input(obj,material_copies,material_roles)
                previous_native=source.get('extensions',{}).get(data.PROTOTYPE,{})
                if previous_native.get('version')!=data.COMPACT_VERSION and 'custom_typed_json' in previous_native:raise ValueError('식생 원본의 미지 사용자 속성 전송 필드를 덮어쓰지 않습니다: '+label)
                native={**deepcopy(previous_native),'version':data.COMPACT_VERSION,'matrix':list(map(list,obj.matrix_world)),'object_custom':custom,'mesh_custom':mesh_custom,'object_properties':properties,'custom_typed_json':json.dumps({'object_custom':custom,'mesh_custom':mesh_custom},ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)}
                if obj.data.has_custom_normals:native['normal_encoding']=_normal_encoding(obj.data)
                else:native.pop('normal_encoding',None)
                items.append((kind,index,source,geometry,native))
            snapshots.append((gid,version,base,expression,settings.get('extensions',{}).get(data.KEY),{'collection_custom':_custom(collection,{'bc_environment_resource'}),'graph_custom':_custom(group,{'bc_environment_scatter','bc_copied_resource_fingerprint'}),'node_custom':[_custom(n) for n in group.nodes]},items))
    finally:
        for kind in ('objects','meshes','materials','node_groups','images'):
            for obj in list(getattr(bpy.data,kind)):
                if owner.owns(kind,obj):getattr(bpy.data,kind).remove(obj)
    def check():
        if raw!={k:scene.get(k) for k in raw} or any(_state(g,c)!=token or _typed_custom_state(g,c)!=typed for g,c,token,typed in states):raise ValueError('식생 원본 복사 중 문서·실제 형상·재질이 변경됐습니다. 다시 명시적으로 선택하세요.')
    check.covered_group_keys=frozenset(g['bc_environment_scatter'] for g,_,_,_ in states)
    if cancelled():raise ValueError('식생 원본 복사 취소')
    if submit:
        if progress:progress('SAVE.VEGETATION',label='식생 원본 정적 자원 검증 · Esc로 취소')
        future=submit(_assemble,environment,snapshots)
        while not future.done():
            if cancelled():raise ValueError('식생 원본 복사 취소')
            yield 'WAIT'
        copied=future.result()
    else:copied=_assemble(environment,snapshots)
    if cancelled():raise ValueError('식생 원본 복사 취소')
    check()
    if before!=inventory():raise ValueError('식생 원본 복사 임시 자원이 남았습니다. 저장을 중단합니다.')
    return copied,check


def realize(scene,settings,gid,expression,reference):
    """New mutable native IDs for this ground, using the existing Asset inputs."""
    from building_creator.blender.adapters.environment import make_mesh,make_scatter_group
    from building_creator.blender.material_resources import realize as material
    package=settings.get('extensions',{}).get(data.KEY);expected=data.reference(settings,gid,expression).get('vegetation_resources')
    if expected!=reference:raise ValueError('식생 계획의 정적 자산 참조가 문서와 다릅니다: '+gid)
    key=data.scoped_key(expression,settings.get('resource_version',1),settings.get('resource_base',4),reference);copies=data.inputs(package);collection=created('collections',bpy.data.collections.new('BC copied vegetation resources'));collection['bc_environment_resource']=key
    metadata=data.native_metadata(package)
    for k,v in metadata.get('collection_custom',{}).items():collection[k]=deepcopy(v)
    local_materials={}
    for ordinal,(kind,index) in enumerate(data.slots(settings.get('resource_version',1))):
        copied=copies.get(data.token(kind,index))
        if copied is None:raise ValueError('명시적으로 복사한 식생 자원의 새 변형은 원본 재선택 후 사용하세요: '+gid+' / '+data.token(kind,index))
        geometry=copied['geometry']
        for role,ref in geometry['material_resources'].items():
            if role in local_materials:
                if local_materials[role][0]!=ref:raise ValueError('식생 로컬 재질 참조가 충돌합니다: '+role)
            else:local_materials[role]=(ref,material(copied['materials'][ref],name='BC independent vegetation material'))
        native=copied['asset']['extensions'][data.PROTOTYPE];custom=data.native_custom(native);encoding=native.get('normal_encoding');mesh=make_mesh('BC copied vegetation',{k:v for k,v in geometry.items() if k!='corner_normals'} if encoding else geometry,lambda role:local_materials[role][1])
        if encoding:restore_normals(mesh,encoding,geometry['corner_normals'])
        for k,v in custom['mesh_custom'].items():mesh[k]=deepcopy(v)
        obj=created('objects',bpy.data.objects.new('BCVC_'+str(ordinal).zfill(2)+'_'+kind,mesh));collection.objects.link(obj)
        for k,v in native['object_properties'].items():
            if k not in ('location','rotation_euler','rotation_quaternion','rotation_axis_angle','scale','matrix_world','matrix_local','matrix_basis','matrix_parent_inverse'):
                if k not in semantic_values(obj) or k=='dimensions':raise ValueError('지원하지 않는 정적 식생 원본 속성입니다: '+k)
                setattr(obj,k,v)
        obj.matrix_world=Matrix(native['matrix'])
        for k,v in custom['object_custom'].items():obj[k]=deepcopy(v)
        obj['bc_environment_resource']=key;obj['bc_vegetation_copy_binding']=json.dumps(copied['binding'],sort_keys=True)
        if settings.get('resource_version') in (5,6):obj['bc_vegetation_family'],obj['bc_vegetation_variant']=divmod(index,3)
    group=make_scatter_group(key,collection)
    for k,v in metadata.get('graph_custom',{}).items():group[k]=deepcopy(v)
    for node,custom in zip(group.nodes,metadata.get('node_custom',[])):
        for k,v in custom.items():node[k]=deepcopy(v)
    fingerprint=_state(group,collection)
    if package.get('version')==data.TYPED_VERSION:fingerprint='typed-v1:'+fingerprint+':'+_typed_custom_state(group,collection)
    group['bc_copied_resource_fingerprint']=fingerprint
    return group


def verify(environment,reference,expression,version,base):
    gid=reference['ground_id'];settings=environment.data['vegetation'].get(gid)
    if settings is None or data.reference(settings,gid,expression).get('vegetation_resources')!=reference:raise ValueError('복사한 식생 지면·Asset 참조가 문서와 다릅니다: '+gid)
    key=data.scoped_key(expression,version,base,reference);groups=[g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==key]
    if len(groups)!=1:raise ValueError('복사한 식생 자원 누락·중복: '+gid)
    group=groups[0];collections=[n.inputs['Collection'].default_value for n in group.nodes if n.bl_idname=='GeometryNodeCollectionInfo']
    if len(collections)!=1 or collections[0] is None or collections[0].children or len(collections[0].objects)!=len(data.slots(version)):raise ValueError('복사한 식생 자원 연결·구성이 다릅니다: '+gid)
    package=settings['extensions'][data.KEY]
    fingerprint=_state(group,collections[0])
    if package.get('version')==data.TYPED_VERSION:fingerprint='typed-v1:'+fingerprint+':'+_typed_custom_state(group,collections[0])
    if fingerprint!=group.get('bc_copied_resource_fingerprint'):raise ValueError('복사한 식생 원본의 실제 직접 수정을 먼저 명시적으로 다시 복사하세요: '+gid+' / '+key)
    for obj,(kind,index) in zip(sorted(collections[0].objects,key=lambda o:o.name),data.slots(version)):
        binding=package['bindings'].get(data.token(kind,index))
        if binding is None or obj.get('bc_vegetation_copy_binding')!=json.dumps(binding,sort_keys=True):raise ValueError('복사한 식생 변형·Asset ID 순서가 다릅니다: '+gid+' / '+data.token(kind,index))
