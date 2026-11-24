"""Read-only preflight of changed, static plant instances against real wires.

The normal post-flush evaluation remains authoritative.  This preflight only
accepts the existing simple scatter graph and static prototypes; an unfamiliar
graph is explicitly blocked rather than represented by a guessed silhouette.
"""
import bpy
from contextlib import contextmanager
from mathutils import Matrix
from building_creator.application.commands.vegetation_resources import scoped_key
from building_creator.core.vegetation_catalog import instance_index
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.blender.utility_contacts import contacts


class PreviewUnavailable(ValueError):
    """The committed evaluated-geometry guard is still mandatory."""


def _prototypes(geometry,scene,document,owner):
    version=geometry.get('resource_version',1)
    key=scoped_key(geometry['expression'],version,geometry.get('resource_base',4),geometry.get('vegetation_resources'))
    groups=[g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==key]
    if len(groups)>1:raise PreviewUnavailable('전선 미리보기에 필요한 실제 식생 자원이 중복됩니다: '+key)
    if groups:group=groups[0]
    else:
        # Use the same native builder as final realization. Its owned IDs are
        # removed after the isolated depsgraph evaluation; existing resources
        # are reused without transferring ownership or editing them.
        from building_creator.blender.adapters.environment import EnvironmentAdapter
        from building_creator.blender.resource_ownership import scope
        adapter=EnvironmentAdapter(scene);adapter.ground_document=document
        with scope(owner):group=adapter.scatter_group(geometry['expression'],version,geometry.get('resource_base',4),geometry.get('vegetation_resources'))
    types=[n.bl_idname for n in group.nodes]
    wanted=['NodeGroupInput','NodeGroupOutput','GeometryNodeCollectionInfo','GeometryNodeInstanceOnPoints']+['GeometryNodeInputNamedAttribute']*3
    if sorted(types)!=sorted(wanted):raise PreviewUnavailable('변경된 식생 노드의 전선 통과 여유는 추측하지 않습니다: '+key)
    one=lambda kind:next(n for n in group.nodes if n.bl_idname==kind)
    inp,out,info,instance=(one(k) for k in wanted[:4])
    attributes={n.inputs['Name'].default_value:n for n in group.nodes if n.bl_idname=='GeometryNodeInputNamedAttribute'}
    if set(attributes)!={'bc_kind','bc_scale','bc_rotation'} or any(attributes[k].data_type!=v for k,v in (('bc_kind','INT'),('bc_scale','FLOAT_VECTOR'),('bc_rotation','FLOAT_VECTOR'))):raise PreviewUnavailable('식생 속성 연결이 변경됐습니다: '+key)
    links={(l.from_node.as_pointer(),l.from_socket.name,l.to_node.as_pointer(),l.to_socket.name) for l in group.links}
    expected={(inp.as_pointer(),'Geometry',instance.as_pointer(),'Points'),(info.as_pointer(),'Instances',instance.as_pointer(),'Instance'),(instance.as_pointer(),'Instances',out.as_pointer(),'Geometry')}
    expected.update((attributes[k].as_pointer(),'Attribute',instance.as_pointer(),socket) for k,socket in (('bc_kind','Instance Index'),('bc_scale','Scale'),('bc_rotation','Rotation')))
    if links!=expected or not info.inputs['Separate Children'].default_value or info.inputs['Reset Children'].default_value or info.transform_space!='ORIGINAL' or not instance.inputs['Pick Instance'].default_value or not instance.inputs['Selection'].default_value:raise PreviewUnavailable('변경된 식생 노드 연결을 안전하게 예측할 수 없습니다: '+key)
    collection=info.inputs['Collection'].default_value
    if collection is None or collection.children or any(collection.instance_offset):raise PreviewUnavailable('식생 자원 컬렉션의 구성·원점을 먼저 확인하세요: '+key)
    objects=sorted(collection.objects,key=lambda o:o.name)
    result=[]
    for obj in objects:
        if obj.type!='MESH' or obj.parent or obj.constraints or obj.modifiers or obj.animation_data or obj.data.animation_data or obj.data.shape_keys or obj.matrix_basis!=Matrix.Identity(4):
            raise PreviewUnavailable('식생 원형의 변형·모디파이어는 전선 미리보기에서 추측하지 않습니다: '+obj.name)
        mesh=obj.data;mesh.calc_loop_triangles()
        result.append(([list(v.co) for v in mesh.vertices],[list(t.vertices) for t in mesh.loop_triangles]))
    return group,objects,result


def _evaluated_instances(candidates):
    """Evaluate the real scatter graph without linking anything to user scenes.

    The parent pointer and native instance point index identify each point;
    the selected prototype and complete set of indices are checked as well.
    Scratch IDs are explicitly owned and destroyed on every exit. Never cache
    a native matrix or reuse Blender observations across a modal yield.
    """
    scratch=None;objects=[];meshes=[];owners={};result=[];seen=set();batches={}
    try:
        scratch=bpy.data.scenes.new('BC isolated vegetation preview')
        for item in candidates:
            if item['group'] is None:raise PreviewUnavailable('식생 원형의 실제 평가 그래프가 없습니다: '+item['id'])
            frame=item['geometry'].get('frame',{'origin':[0,0,0],'yaw':0})
            key=(item['group'].as_pointer(),tuple(frame['origin']),frame['yaw'])
            batches.setdefault(key,[]).append(item)
        for items in batches.values():
            item=items[0]
            mesh=bpy.data.meshes.new('BC isolated vegetation point');meshes.append(mesh)
            mesh.from_pydata([v['row'][:3] for v in items],[],[])
            kind=mesh.attributes.new('bc_kind','INT','POINT');kind.data.foreach_set('value',[v['index'] for v in items])
            scale=mesh.attributes.new('bc_scale','FLOAT_VECTOR','POINT');scale.data.foreach_set('vector',[x for v in items for x in [v['row'][3]]*3])
            rotation=mesh.attributes.new('bc_rotation','FLOAT_VECTOR','POINT');rotation.data.foreach_set('vector',[x for v in items for x in [0,0,v['row'][4]]])
            obj=bpy.data.objects.new('BC isolated vegetation point',mesh);objects.append(obj);scratch.collection.objects.link(obj)
            frame=item['geometry'].get('frame',{'origin':[0,0,0],'yaw':0})
            obj.location=frame['origin'];obj.rotation_mode='XYZ';obj.rotation_euler=(0,0,frame['yaw']);obj.scale=(1,1,1)
            modifier=obj.modifiers.new('BC isolated scatter','NODES');modifier.node_group=item['group']
            owners[obj.as_pointer()]=items
        scratch.view_layers[0].update();graph=scratch.view_layers[0].depsgraph
        for instance in graph.object_instances:
            if not instance.is_instance or not instance.parent:continue
            items=owners.get(instance.parent.original.as_pointer())
            if items is None:continue
            index=instance.persistent_id[0]
            if not 0<=index<len(items):raise PreviewUnavailable('식생의 실제 평가 점 순서를 식별할 수 없습니다.')
            item=items[index]
            if item['id'] in seen or instance.object.original!=item['prototype']:raise PreviewUnavailable('식생 원형의 실제 평가 결과를 유일하게 식별할 수 없습니다: '+item['id'])
            seen.add(item['id']);vertices,faces=item['mesh']
            result.append({'id':item['id'],'matrix':instance.matrix_world.copy(),'vertices':vertices,'faces':faces})
        if seen!={v['id'] for v in candidates}:raise PreviewUnavailable('식생 원형의 실제 평가 결과가 누락됐습니다.')
        return result
    finally:
        if scratch is not None:bpy.data.scenes.remove(scratch)
        for obj in objects:bpy.data.objects.remove(obj,do_unlink=True)
        for mesh in meshes:bpy.data.meshes.remove(mesh)


@contextmanager
def recovered_instances(scene, document, entries):
    """Evaluate new recovery scatter through the same native graph as commit."""
    from building_creator.blender.resource_ownership import ResourceOwner
    owner=ResourceOwner();pending=[];resources={};seen=set()
    try:
        for entry in entries:
            g=entry.payload['geometry']
            if g.get('kind')!='ENV_SCATTER':raise PreviewUnavailable('복구 식생의 계획 형상을 확인할 수 없습니다: '+entry.component_id)
            for kind,values in g['groups'].items():
                for row in values:
                    if len(row)<7 or not row[6]:raise PreviewUnavailable('복구 식생의 안정적 점 ID가 없습니다: '+entry.component_id)
                    if row[6] in seen:raise PreviewUnavailable('복구 식생의 점 ID가 중복됩니다: '+row[6])
                    seen.add(row[6]);version=g.get('resource_version',1)
                    key=scoped_key(g['expression'],version,g.get('resource_base',4),g.get('vegetation_resources'))
                    if key not in resources:resources[key]=_prototypes(g,scene,document,owner)
                    index=instance_index(kind,row[5] if version>=2 else 0,version)
                    group,prototypes,meshes=resources[key]
                    if index>=len(prototypes):raise PreviewUnavailable('복구 식생 원형 인덱스가 범위 밖입니다: '+row[6])
                    pending.append({'id':row[6],'geometry':g,'row':row,'index':index,'group':group,'prototype':prototypes[index],'mesh':meshes[index]})
        yield _evaluated_instances(pending)
    finally:
        owned=[v for kind in owner.ids for v in getattr(bpy.data,kind) if owner.owns(kind,v)]
        if owned:bpy.data.batch_remove(owned)


def _check(scene, old_environment, proposal, gid, owner):
    if not old_environment.data.get('utility_spans'):return
    report=proposal['report']
    ids=set(report['added'])
    if report['action'] in ('REPLACE','EDIT'):ids.update(report['replaced'])
    ids.update(report.get('realization_upgrade',{}).get('point_ids',()))
    if not ids:return
    plan=EnvironmentGenerator().generate(proposal['environment'])
    pending=[];seen=set();resources={}
    for entry in plan.components:
        g=entry.payload['geometry']
        if g.get('kind')!='ENV_SCATTER' or not entry.component['semantic'].startswith('scatter:'+gid+':'):continue
        for kind,values in g['groups'].items():
            for row in values:
                if len(row)<7 or row[6] not in ids:continue
                if row[6] in seen:raise ValueError('식생 미리보기 ID가 계획에서 중복됩니다: '+row[6])
                seen.add(row[6]);version=g.get('resource_version',1)
                key=scoped_key(g['expression'],version,g.get('resource_base',4),g.get('vegetation_resources'))
                if key not in resources:resources[key]=_prototypes(g,scene,proposal['environment'],owner)
                index=instance_index(kind,row[5] if version>=2 else 0,version)
                group,prototypes,meshes=resources[key]
                if index>=len(prototypes):raise ValueError('식생 원형 인덱스가 범위 밖입니다: '+row[6])
                pending.append({'id':row[6],'geometry':g,'row':row,'index':index,'group':group,'prototype':prototypes[index],'mesh':meshes[index]})
    if ids!=seen:raise ValueError('식생 미리보기 점이 생성 계획에서 누락됐습니다: '+', '.join(sorted(ids-seen)))
    # Actual existing wire/pole and supporting ground are verified against the
    # current plan. Unchanged old plant instances are intentionally not tested
    # here: moving/removing an unsafe old point must remain possible.
    from building_creator.blender.adapters.environment import load_environment_plan
    contacts(scene,old_environment,load_environment_plan(scene),planned_instances=_evaluated_instances(pending),instances_only=True)


def check(scene, old_environment, proposal, gid):
    from building_creator.blender.resource_ownership import ResourceOwner
    owner=ResourceOwner()
    try:return _check(scene,old_environment,proposal,gid,owner)
    finally:
        # Only explicit allocation receipts are eligible, never a global
        # before/after difference or an object's display name. batch_remove
        # handles the references among these owned scratch resources together.
        owned=[v for kind in owner.ids for v in getattr(bpy.data,kind) if owner.owns(kind,v)]
        if owned:bpy.data.batch_remove(owned)
