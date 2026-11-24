"""Read-only portable-save guard for implicit native vegetation resources.

Compare fresh authored prototypes, never a restamped baseline of the edited ID.
Until explicit prototype Asset copies are transported, unsupported native edits
must remain in their original scene and block a lossy village export.
"""
import json
import bpy
from mathutils import Matrix
from building_creator.core.vegetation_catalog import entries,instance_index,resource_key
from building_creator.blender.resource_ownership import ResourceOwner,scope,created
from building_creator.blender.observation import mesh_signature,buffer_hash,material_signature,semantic_values,node_signature
from building_creator.blender.adapters.restoration import value


def verify(scene,plan,environment=None,covered_group_keys=()):
    from building_creator.blender.adapters.environment import EnvironmentAdapter,make_mesh,make_scatter_group
    from building_creator.assets.vegetation_catalog import resolve
    from building_creator.generators.vegetation.environment_pack import geometry as legacy
    from building_creator.generators.vegetation.painterly import geometry as oldest
    from building_creator.generators.vegetation.family_pack import geometry as family5
    from building_creator.generators.vegetation.family_pack_dense import geometry as family6
    requests={}
    for entry in plan.components:
        if entry.geometry_value('kind')!='ENV_SCATTER':continue
        g=entry.payload['geometry'];version=g.get('resource_version',1);base=g.get('resource_base',4);expression=g['expression'];key=resource_key(expression,version,base)
        if g.get('vegetation_resources'):
            from building_creator.application.commands.vegetation_resources import scoped_key
            key=scoped_key(expression,version,base,g['vegetation_resources'])
        if key in covered_group_keys:continue
        if g.get('vegetation_resources'):
            from building_creator.blender.vegetation_resources import verify as verify_copies
            if environment is None:
                from building_creator.blender.adapters.environment import load_environment
                environment=load_environment(scene)
            verify_copies(environment,g['vegetation_resources'],expression,version,base);continue
        request=requests.setdefault(key,{'version':version,'base':base,'expression':expression,'used':set(),'components':set()});request['components'].add(entry.component_id)
        from building_creator.core.values import seed_for
        for kind,points in g['groups'].items():
            for p in points:
                variant=p[5] if len(p)>5 else seed_for(42,p[0],p[1])%3
                request['used'].add(instance_index(kind,variant if version>=2 else 0,version))
    owner=ResourceOwner();references=EnvironmentAdapter(scene)
    try:
        with scope(owner):
            for key,q in requests.items():
                if not q['used']:continue
                groups=[g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==key]
                if len(groups)!=1:raise ValueError('식생 저장 자원 누락·중복: '+key)
                collections=[n.inputs['Collection'].default_value for n in groups[0].nodes if n.bl_idname=='GeometryNodeCollectionInfo']
                sequence=list(entries()) if q['version'] in (5,6) else [(k,0,v) for k in (('GRASS','ROCK','SHRUB','TREE') if q['version']>=2 else ('GRASS','SHRUB','TREE')) for v in range(3 if q['version']>=2 else 1)]
                if len(collections)!=1 or collections[0] is None or collections[0].children or len(collections[0].objects)!=len(sequence):raise ValueError('식생 저장 자원의 구성 변경: '+key)
                reference_group=make_scatter_group(key,collections[0])
                interface=lambda g:[(x.item_type,getattr(x,'in_out',None),getattr(x,'socket_type',None),semantic_values(x)) for x in g.interface.items_tree]
                if dict(groups[0].items())!=dict(reference_group.items()) or groups[0].animation_data or node_signature(groups[0],{})!=node_signature(reference_group,{}) or interface(groups[0])!=interface(reference_group) or any(dict(n.items()) for n in groups[0].nodes):raise ValueError('식생 저장 자원의 노드·연결 직접 수정을 보존하세요: '+key)
                if dict(collections[0].items())!={'bc_environment_resource':key} or any(collections[0].instance_offset) or collections[0].hide_render or collections[0].hide_viewport:raise ValueError('식생 저장 자원 컬렉션의 직접 수정을 보존하세요: '+key)
                actual=sorted(collections[0].objects,key=lambda o:o.name)
                for index in sorted(q['used']):
                    kind,family,variant=sequence[index];obj=actual[index];label=key+' / '+kind+' / '+str(family)+':'+str(variant)+' / '+', '.join(sorted(q['components']))
                    def block(reason):raise ValueError('식생 원본 직접 수정을 마을 저장에서 생략하지 않습니다: '+label+' · '+reason+' · 저장 창에서 식생 원본 메시·재질의 독립 정적 복사 포함을 명시적으로 선택하세요. 지원하지 않는 편집은 원본을 유지하고 차단합니다.')
                    if obj.type!='MESH':block('메시가 아닌 원본')
                    props={'bc_environment_resource':key}
                    if q['version'] in (5,6):props.update(bc_vegetation_asset=json.dumps(resolve(kind,q['expression'],family,variant,q['version'])[1],sort_keys=True),bc_vegetation_family=family,bc_vegetation_variant=variant)
                    if value(dict(obj.items()))!=props:block('자산 참조·사용자 속성·잠금 변경')
                    ref=created('objects',bpy.data.objects.new('BC vegetation save reference',obj.data))
                    if obj.parent or obj.constraints or obj.modifiers or obj.animation_data or obj.vertex_groups or obj.matrix_world!=Matrix.Identity(4) or semantic_values(obj)!=semantic_values(ref):block('변환·제약·수정자·표시·사용자 설정 변경')
                    version=q['version'];expression=q['expression'];slot=family*3+variant
                    geometry=(family5 if version==5 else family6)(kind,expression,slot) if version in (5,6) else legacy(kind,expression,variant) if version>=2 else oldest(kind,quality='LOW',planters=False)
                    mesh=make_mesh('BC vegetation save mesh reference',geometry,lambda role:references.material(role,expression,version=q['base'] if version in (5,6) and family==0 else version,reuse=False))
                    if obj.data.animation_data or value(dict(obj.data.items()))!=value(dict(mesh.items())) or mesh_signature(obj.data)!=mesh_signature(mesh) or buffer_hash(obj.data.corner_normals,'vector',3)!=buffer_hash(mesh.corner_normals,'vector',3):block('형상·UV·법선·속성 변경')
                    if len(obj.material_slots)!=len(mesh.materials):block('재질 슬롯 변경')
                    for slot,material in zip(obj.material_slots,mesh.materials):
                        actual_material=slot.material
                        if slot.link!='DATA' or actual_material is None or value(dict(actual_material.items()))!=value(dict(material.items())) or actual_material.animation_data or material_signature(actual_material,{},canonical_paths=True)!=material_signature(material,{},canonical_paths=True):block('재질·노드·이미지·사용자 재질 속성 변경')
                        if actual_material.node_tree and (dict(actual_material.node_tree.items()) or any(dict(n.items()) for n in actual_material.node_tree.nodes)):block('노드의 미지 사용자 속성')
    finally:
        # Only exact allocations in this synchronous read-only scope are removed.
        # Existing unused IDs and concurrently created resources are never swept.
        for kind in ('objects','meshes','materials','node_groups','images'):
            for obj in list(getattr(bpy.data,kind)):
                if owner.owns(kind,obj):getattr(bpy.data,kind).remove(obj)
