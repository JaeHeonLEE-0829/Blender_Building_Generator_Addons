"""Explicit, read-only snapshot of a linked ground for a portable village."""
from copy import deepcopy
from array import array
from collections import Counter
import json
from building_creator.core.frames import point
from building_creator.core.values import stable_id

_OBJECT_MANAGED={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_ground_copy','bc_ground_resources_version'}
_MESH_MANAGED={'bc_environment_owned','bc_mesh_layers_contract','bc_corner_normals_contract'}


def combine_meshes(parts):
    """Concatenate complete disconnected tiles without welding or filling layers."""
    if not parts:raise ValueError('복사할 지면 메시가 없습니다.')
    first=parts[0][0];keys={'vertices','edges','faces','triangles','face_materials','smooth_faces','uv_maps','attributes','uv_active','uv_render'}
    has_normals='corner_normals' in first
    if has_normals:keys.add('corner_normals')
    if any(set(mesh)!=keys for mesh,_,_ in parts):raise ValueError('지면 타일의 사용자 법선 또는 메시 필드 구성이 달라 자동으로 채우지 않습니다.')
    schema=lambda m:{a['name']:(a['type'],a['domain'],a['field']) for a in m['attributes']}
    if any(set(m['uv_maps'])!=set(first['uv_maps']) or m['uv_active']!=first['uv_active'] or m['uv_render']!=first['uv_render'] or schema(m)!=schema(first) for m,_,_ in parts):raise ValueError('지면 타일의 UV·사용자 속성 구성이 서로 달라 자동으로 채우지 않습니다.')
    result={'vertices':[],'edges':[],'faces':[],'triangles':[],'face_materials':[],'smooth_faces':[],
            'uv_maps':{name:[] for name in first['uv_maps']},'attributes':[{**{k:deepcopy(v) for k,v in a.items() if k!='values'},'values':[]} for a in first['attributes']],
            'uv_active':first['uv_active'],'uv_render':first['uv_render']}
    if has_normals:result['corner_normals']=[]
    by_name={a['name']:a for a in result['attributes']};provenance=[]
    for mesh,slots,component in parts:
        offset=len(result['vertices']);face_offset=len(result['faces']);slot_offset=sum(len(p[1]) for p in parts[:len(provenance)])
        result['vertices'].extend(deepcopy(mesh['vertices']))
        for name in ('edges','faces','triangles'):result[name].extend([[offset+i for i in row] for row in mesh[name]])
        result['face_materials'].extend(slot_offset+i for i in mesh['face_materials']);result['smooth_faces'].extend(mesh['smooth_faces'])
        for name,values in mesh['uv_maps'].items():result['uv_maps'][name].extend(deepcopy(values))
        if has_normals:result['corner_normals'].extend(deepcopy(mesh['corner_normals']))
        for attr in mesh['attributes']:by_name[attr['name']]['values'].extend(deepcopy(attr['values']))
        provenance.append({'component_id':component,'vertex_offset':offset,'vertex_count':len(mesh['vertices']),'face_offset':face_offset,'face_count':len(mesh['faces']),'material_offset':slot_offset,'material_count':len(slots)})
    return result,provenance


def capture(scene,environment,vid):
    from building_creator.blender.ground_sources import target_objects,mesh_snapshot,source_evidence,validate_links
    from building_creator.blender.adapters.environment import load_environment_plan
    from building_creator.blender.material_resources import capture as capture_material
    from building_creator.application.commands.ground_resources import make
    from building_creator.application.commands.ground import copy_link_for_village_export
    from building_creator.generators.environment import EnvironmentGenerator
    links=[(gid,g) for gid,g in environment.data['grounds'].items() if g.get('owner_id')==vid and g.get('kind')=='LINK']
    if len(links)!=1:raise ValueError('한 개의 연결 지면을 가진 마을을 명시적으로 선택하세요. 여러 지면은 원본 .blend를 유지합니다.')
    gid,ground=links[0];target=ground['target_ground_id'];validate_links(scene,environment)
    objects=target_objects(scene,environment,target)
    objects=sorted(objects,key=lambda o:o.get('bc_environment_component',''))
    component_ids=[o.get('bc_environment_component') for o in objects]
    if len(objects)>1 and (None in component_ids or len(set(component_ids))!=len(objects)):raise ValueError('지면 타일의 안정적 구성품 ID가 누락·중복됐습니다: '+target)
    def supported():
        for obj in objects:
            if obj.parent or obj.constraints or obj.modifiers or obj.animation_data or obj.data.animation_data or obj.data.shape_keys:raise ValueError('연결 지면의 부모·제약·수정자·애니메이션은 독립 복사 전에 명시적으로 처리하세요: '+target)
            if obj.hide_render or obj.hide_viewport or obj.hide_get():raise ValueError('숨긴 지면 타일의 표시 상태를 추측해 복사하지 않습니다: '+target)
            unknown=set(obj.keys())-_OBJECT_MANAGED;unknown_mesh=set(obj.data.keys())-_MESH_MANAGED
            if unknown or unknown_mesh:raise ValueError('지면 사용자 속성을 조용히 생략하지 않습니다: '+target+' / '+', '.join(sorted(unknown|unknown_mesh)))
    supported();signatures=[source_evidence(scene,obj,include_resources=True) for obj in objects]
    frame=environment.data['frames'][ground['frame_id']]
    # Blender stores mesh positions as float32. Reject a transform that cannot
    # reproduce the captured world vertices, rather than silently moving them.
    from mathutils import Matrix,Vector
    transform=Matrix.Translation(frame['origin']) @ Matrix.Rotation(frame['yaw'],4,'Z')
    identities={};refs=[];records={};parts=[]
    for obj in objects:
        mesh,materials=mesh_snapshot(scene,obj,include_layers=True);world=deepcopy(mesh['vertices']);mesh['vertices']=[point(frame,p,inverse=True) for p in world]
        if any(tuple(transform @ Vector(array('f',local)))!=tuple(original) for local,original in zip(mesh['vertices'],world)):raise ValueError('마을 좌표계에서 연결 지면 정점을 정확히 복원할 수 없습니다: '+gid)
        if 'corner_normals' in mesh:
            inverse_rotation=transform.to_3x3().transposed()
            mesh['corner_normals']=[[list((inverse_rotation @ Vector(n)).normalized()) for n in face] for face in mesh['corner_normals']]
        slots=[]
        for material in materials:
            if material is None:slots.append('');continue
            identity=(material.as_pointer(),material.session_uid)
            if identity not in identities:
                ref=stable_id('groundmat','village-linked-snapshot',vid,gid,len(identities));identities[identity]=ref;records[ref]=capture_material(material,explicit=True)
            slots.append(identities[identity])
        if not slots:slots=['']
        if any(i>=len(slots) for i in mesh['face_materials']):raise ValueError('지면 타일의 재질 슬롯 참조가 유효하지 않습니다: '+target)
        refs.extend(slots);parts.append((mesh,slots,obj.get('bc_environment_component')))
    if len(parts)==1:
        mesh=parts[0][0];provenance=None
        if not materials:refs=[]
    else:mesh,provenance=combine_meshes(parts)
    resources=make(refs,records);copied=copy_link_for_village_export(environment,vid,gid,mesh,refs,resources,source_parts=provenance)
    plan=EnvironmentGenerator().generate(copied)
    realized=next((e.payload['geometry'] for e in plan.components if e.geometry_value('ground_id')==gid),None)
    if realized is None or realized['vertices']!=mesh['vertices'] or realized['faces']!=mesh['faces']:
        raise ValueError('대지·도로 처리로 복사 지면의 실제 형상이 바뀝니다. 원본을 유지합니다: '+gid)
    def scatter_values(value):
        result=Counter()
        for entry in value.components:
            if not entry.component['semantic'].startswith('scatter:'+gid+':'):continue
            for kind,rows in entry.geometry_value('groups').items():
                for row in rows:result[json.dumps([kind,row],ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)]+=1
        return result
    actual_plan=load_environment_plan(scene)
    if actual_plan is None or scatter_values(actual_plan)!=scatter_values(plan):raise ValueError('연결 지면의 식생 위치·변형·ID가 복사 결과와 다릅니다. 자동 이동하거나 생략하지 않습니다: '+gid)
    def check():
        supported()
        current=sorted(target_objects(scene,environment,target),key=lambda o:o.get('bc_environment_component',''))
        if current!=objects or [source_evidence(scene,obj,include_resources=True) for obj in objects]!=signatures:raise ValueError('연결 지면 원본이 저장 준비 중 변경됐습니다: '+target)
    check();return copied,check
