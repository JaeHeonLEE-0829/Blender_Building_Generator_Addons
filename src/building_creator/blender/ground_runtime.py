"""Ground proposals capture values on main thread; publication uses the transaction."""
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.values import digest,new_id
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,facts
from building_creator.blender.adapters.city import load_city


def conform_proposal(scene,obj):
    """Selected owned terrain only; all observation remains at this boundary."""
    from building_creator.application.commands.ground import conform_sites
    from building_creator.blender.road_runtime import observed,raw,planned_surface
    from building_creator.blender.environment_runtime import prepare_environment
    from building_creator.blender.ground_sources import surface
    from building_creator.core.frames import point
    from building_creator.core.environment import polygon_distance,bounds_of
    from building_creator.blender.adapters.environment import EnvironmentAdapter
    from building_creator.blender.adapters.restoration import value
    env,city=load_environment(scene),load_city(scene);old_plan=load_environment_plan(scene)
    if env is None or obj is None or obj.get('bc_environment_id')!=env.building_id:raise ValueError('이 환경의 생성 지형 타일을 명시적으로 지정하세요.')
    entry=old_plan.component_index.get(obj.get('bc_environment_component'));semantic=entry.component['semantic'] if entry else ''
    if not semantic.startswith('terrain:'):raise ValueError('생성 지형 타일을 지정하세요. 외부 원본·복사·연결 지면은 변경하지 않습니다.')
    gid=semantic.split(':')[1];p=conform_sites(env,city,gid);report=p['report'];signature=raw(scene)
    observe={'road_id':'','road_ids':[],'after':{'region_id':''},'region_ids':report['region_ids'],'references':[]}
    plan,_=prepare_environment(p['environment'],env,old_plan);changed=[]
    if set(plan.component_index)!=set(old_plan.component_index):raise ValueError('기존 구성품 ID를 보존할 수 없습니다. 전환을 차단합니다.')
    for e in plan.components:
        old=old_plan.component_index[e.component_id]
        if old.payload['geometry']==e.payload['geometry']:continue
        if not e.component['semantic'].startswith('terrain:'+gid+':'):raise ValueError('기존 대지·도로·담장·식생 형상이 달라집니다. 자동 변경하지 않습니다: '+e.component['semantic'])
        changed.append(e.component_id)
    observed(scene,env,city,observe,changed)
    native={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    def guards():return {o.as_pointer():(value(dict(o.items())),tuple(map(tuple,o.matrix_world))) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    initial=guards();old_surface=surface(scene,env,gid,plan=old_plan)[0]
    def support(document,current_plan,sample):
        for sid in report['site_ids']:
            site=document.data['sites'][sid];frame=document.data['frames'][site['frame_id']]
            poly=[point(frame,q) for q in site['polygon']];sample.covered(poly)
            for x,y in sample.contact_points(poly):
                if abs(sample(x,y)-site['height']-frame['origin'][2])>.001:raise ValueError('보호 대지의 실제 평면 접지를 보존할 수 없습니다: '+sid)
            for a,b in zip(site.get('access',[]),site.get('access',[])[1:]):
                line=[point(frame,q) for q in (a,b)];sample.covered(line)
                for x,y in {*old_surface.contact_points(line),*sample.contact_points(line)}:
                    # The selected pad is intentionally corrected, but an
                    # existing access outside it must retain its support.
                    local=point(frame,[x,y,0],inverse=True)
                    if polygon_distance(*local[:2],site['polygon'])>1e-8 and abs(sample(x,y)-old_surface(x,y))>.001:raise ValueError('기존 진입로의 보호 접지가 달라집니다: '+sid)
        from building_creator.core.parcels import root
        from building_creator.core.fences import layout,sample_points
        for fid,f in document.data.get('fences',{}).items():
            if root(document.data,f['ground_id'])!=gid:continue
            frame=document.data['frames'][f['frame_id']]
            for part in layout(document.data,f):
                queries=sample_points(part)
                for q,z in zip(queries,f['samples'][part['part_id']],strict=True):
                    world=point(frame,q)
                    if abs(sample(*world[:2])-frame['origin'][2]-z)>.001:raise ValueError('기존 담장·대문의 보호 접지가 달라집니다: '+fid+' / '+part['part_id'])
        from building_creator.application.services.road_proposal import protected_contacts
        # The selected sites are intentionally conformed to their unchanged
        # heights. All other road and explicitly locked parcel support remains.
        projected=env.to_dict();projected['sites']={}
        locked=[pid for pid,q in projected.get('parcels',{}).items() if q.get('locked') or q.get('detached')]
        from types import SimpleNamespace
        protected_contacts(SimpleNamespace(data=projected),document,{'road_id':'','road_ids':[],'after':{'ground_id':gid}},old_surface,sample,protected_parcels=locked)
        from building_creator.blender.yard_runtime import contacts as yards
        from building_creator.blender.facility_runtime import contacts as facilities
        yards(scene,document,current_plan,planned=True);facilities(scene,document,current_plan,planned=True)
    support(p['environment'],plan,planned_surface(scene,p['environment'],plan,gid))
    def validate():
        if raw(scene)!=signature or scene.bc_environment.ground!=obj:raise ValueError('미리보기 이후 문서·지정 지형이 달라졌습니다. 다시 미리보기하세요.')
        observed(scene,env,city,observe,changed)
        if initial!=guards() or native!={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}:raise ValueError('미리보기 이후 실제 환경·사용자 수정이 달라졌습니다.')
    def after_apply(adapter):
        if raw(scene)!=signature:raise ValueError('지형 적용 중 문서가 달라졌습니다.')
        from building_creator.blender.road_crossing_runtime import verified_mesh
        accepted={o['bc_environment_component']:digest(facts(o)) for o in adapter.touched if o.get('bc_environment_component') in changed}
        for cid in changed:verified_mesh(scene,p['environment'],plan.component_index[cid],accepted,subject='보호 경계 지형')
        for o in adapter.objects(env.building_id):
            cid=o.get('bc_environment_component')
            if cid not in changed and o.as_pointer() in native and facts(o)!=native[o.as_pointer()]:raise ValueError('범위 밖 환경이 달라졌습니다: '+cid)
            if o.as_pointer() in initial:
                managed={'bc_environment_plan_hash','bc_environment_realized'}
                if {k:v for k,v in initial[o.as_pointer()][0].items() if k not in managed}!={k:v for k,v in value(dict(o.items())).items() if k not in managed}:raise ValueError('기존 사용자 속성이 달라졌습니다: '+cid)
        support(p['environment'],adapter.ground_plan,surface(scene,p['environment'],gid,plan=adapter.ground_plan,accepted=accepted)[0])
    validate.after_apply=after_apply
    report['changed_components']=changed
    p.update(validate=validate,plan=plan,conform_ground_id=gid)
    p['affected_bounds']=[bounds_of([point(e.geometry_value('frame') or {'origin':[0,0,0],'yaw':0},v) for v in e.geometry_value('vertices')]) for e in plan.components if e.component_id in changed]
    return p


def copy_proposal(scene,obj,offset=(0,0,0),*,include_resources=False):
    from building_creator.blender.ground import candidates
    from building_creator.blender.ground_sources import mesh_snapshot,validate_materials,source_evidence
    from building_creator.application.commands.ground import copy_surface
    if obj is None or not any(v['object']==obj for v in candidates(scene)):
        raise ValueError('외부 지면을 명시적으로 지정하세요. 기존 환경 지면은 복사 원본으로 사용하지 않습니다.')
    mesh,materials=mesh_snapshot(scene,obj,offset,include_layers=include_resources);validate_materials(materials)
    identities={m.as_pointer():new_id('groundmat') for m in materials if m}
    keys=[identities[m.as_pointer()] if m else '' for m in materials];resources=None
    if include_resources:
        from building_creator.application.commands.ground_resources import make
        from building_creator.blender.material_resources import capture
        resources=make(keys,{key:capture(m,explicit=True) for key,m in zip(keys,materials) if key})
    env,city,gid=copy_surface(load_environment(scene) or EnvironmentDocument(),load_city(scene) or CityDocument(),mesh,keys,obj.name,resources=resources)
    evidence=source_evidence(scene,obj,include_resources=include_resources)
    def validate():
        if source_evidence(scene,obj,include_resources=include_resources)!=evidence:raise ValueError('원본 지면이 미리보기 후 변경되었습니다. 복사 미리보기를 다시 만드세요.')
    return {'environment':env,'city':city,'ground_id':gid,'material_sources':{k:m for k,m in zip(keys,materials) if k},'validate':validate}


def link_proposal(scene,env,city,vid,obj,bindings=None):
    from building_creator.blender.ground_sources import selected_target,surface,validate_links
    from building_creator.application.commands.ground import link_village
    target_env,_,gid,extra=selected_target(scene,env,obj,bindings,city=city)
    bound={**(bindings or {}),**extra}
    _,evidence=surface(scene,target_env,gid,bound)
    desired,city=link_village(target_env,city,vid,gid,evidence)
    validate_links(scene,desired,bound)
    return desired,city,bound


def accept_proposal(scene,obj,*,capture_resources=False):
    from copy import deepcopy
    from building_creator.blender.ground_sources import mesh_snapshot,material_evidence,validate_links
    from building_creator.core.frames import point
    from building_creator.core.ground_surface import refresh_links
    env=load_environment(scene);city=load_city(scene)
    if env is None or obj is None or not obj.get('bc_ground_copy') or obj.get('bc_environment_id')!=env.building_id:
        raise ValueError('이 환경이 소유한 편집용 복사 지면을 선택하세요.')
    entry=load_environment_plan(scene).by_id[obj['bc_environment_component']];gid=entry.geometry_value('ground_id');g=env.data['grounds'][gid]
    if g.get('applications'):raise ValueError('마을 적용 지면은 높이 브러시로 영향 영역 밖을 편집할 수 있습니다. 직접 메시 수정은 적용을 Undo로 되돌린 후 수락하세요.')
    if g.get('locked') or g.get('detached') or obj.get('bc_locked') or obj.get('bc_detached'):raise ValueError('보호된 복사 지면입니다.')
    if obj.modifiers:raise ValueError('복사본 수정 수락 전 모디파이어를 명시적으로 적용하세요.')
    from building_creator.application.commands import ground_resources
    portable=g.get('extensions',{}).get(ground_resources.KEY)
    capture_resources=capture_resources or portable is not None
    captured,materials=mesh_snapshot(scene,obj,include_layers=capture_resources);frame=env.data['frames'][g['frame_id']]
    mesh=deepcopy(g['mesh'])
    from building_creator.core.environment import EXACT_GROUND_NORMAL_VERSION,latest_version
    normal_key='org.buildingcreator.ground.normal_encoding'
    if normal_key in mesh and latest_version(env.data['version'],EXACT_GROUND_NORMAL_VERSION)!=env.data['version']:raise ValueError('기존 지면의 알 수 없는 법선 데이터를 덮어쓰지 않습니다: '+gid)
    if 'corner_normals' not in captured:
        mesh.pop('corner_normals',None);mesh.pop(normal_key,None)
    prior={a['name']:a for a in mesh.get('attributes',[])}
    captured['attributes']=[{**prior.get(a['name'],{}),**a} for a in captured['attributes']]
    mesh.update(captured)
    if frame['yaw'] or normal_key in g['mesh']:
        # A world -> local round trip through Blender's float32 matrix can
        # silently shift edited vertices. Reuse exact native local data only
        # when this object still carries precisely the owning rigid frame.
        from array import array
        f32=lambda values:tuple(array('f',values))
        rigid=(obj.parent is None and not obj.constraints and obj.data.shape_keys is None and
               obj.data.animation_data is None and obj.rotation_mode=='XYZ' and
               tuple(obj.location)==f32(frame['origin']) and
               tuple(obj.rotation_euler)==f32((0,0,frame['yaw'])) and
               tuple(obj.scale)==(1.,1.,1.) and tuple(obj.delta_location)==(0.,0.,0.) and
               tuple(obj.delta_rotation_euler)==(0.,0.,0.) and tuple(obj.delta_scale)==(1.,1.,1.))
        if not rigid:raise ValueError('회전된 복사 지면의 실제 변환이 소유 좌표계와 다릅니다. 직접 편집을 이동·반올림하지 않도록 변환을 먼저 명시적으로 처리하세요: '+gid)
        mesh['vertices']=[list(v.co) for v in obj.data.vertices]
        if 'corner_normals' in mesh:
            mesh['corner_normals']=[[list(obj.data.corner_normals[i].vector) for i in face.loop_indices] for face in obj.data.polygons]
            from building_creator.blender.vegetation_resources import _normal_encoding
            mesh[normal_key]=_normal_encoding(obj.data)
    else:
        mesh['vertices']=[point(frame,p,inverse=True) for p in mesh['vertices']]
    existing=dict(scene.get('bc_ground_materials',{}).items());reverse={m.as_pointer():key for key,m in existing.items() if m}
    if any(m and m.as_pointer() not in reverse for m in materials):raise ValueError('외부 재질을 직접 연결하지 마세요. 가져온 독립 재질을 편집하세요.')
    refs=[reverse[m.as_pointer()] if m else '' for m in materials]
    if capture_resources:
        from building_creator.blender.material_resources import capture
        portable=ground_resources.make(refs,{key:capture(m,explicit=True) for key,m in zip(refs,materials) if key},portable)
    from building_creator.core.environment import bounds_of
    def edit(d):
        if 'org.buildingcreator.ground.normal_encoding' in mesh:
            from building_creator.core.environment import EXACT_GROUND_NORMAL_VERSION,latest_version
            d['version']=latest_version(d['version'],EXACT_GROUND_NORMAL_VERSION)
        if capture_resources:
            from building_creator.core.environment import GROUND_RESOURCE_VERSION,latest_version
            d['version']=latest_version(d['version'],GROUND_RESOURCE_VERSION)
        d['grounds'][gid].update(mesh=mesh,mesh_hash=digest(mesh),bounds=list(bounds_of(mesh['vertices'])),
            material_refs=[reverse[m.as_pointer()] if m else '' for m in materials],material_evidence=[material_evidence(m) for m in materials])
        if portable is not None:d['grounds'][gid]['extensions'][ground_resources.KEY]=portable
        d['strokes']=[s for s in d['strokes'] if s['ground_id']!=gid]
    desired=refresh_links(env.edited(edit));accepted={obj['bc_environment_component']:digest(facts(obj))}
    validate_links(scene,desired,accepted=accepted)
    return {'environment':desired,'city':city,'accepted':accepted}
