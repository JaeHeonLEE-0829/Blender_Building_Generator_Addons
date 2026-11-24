"""Actual surface reads and atomic fence realization; no parallel authority."""
from building_creator.blender.road_runtime import raw,observed
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.core.frames import point
from building_creator.core.fences import layout,access,sample_points
from building_creator.core.parcels import root
from building_creator.core.values import digest

FIELDS=('fence_parcel_id','fence_action','fence_edge','fence_scope','fence_kit','fence_material','fence_height','fence_inset','fence_mode','fence_omitted','fence_gate','fence_gate_width','fence_gate_position','fence_site_id','fence_opened','fence_shared','fence_seam_joint','fence_shared_id','fence_shared_parcel_id','fence_shared_edge','fence_shared_inset','fence_shared_confirm_ids','fence_asset_panel_id','fence_asset_history_id','fence_archive_path','fence_archive_asset_id','fence_archive_other','fence_archive_source_part','fence_retired_id')
def inputs(scene):return tuple(getattr(scene.bc_environment,k) for k in (*FIELDS,'fence_seam_asset_pair','fence_joint_style'))

def inspect_panel_candidate(scene):
    """Observe a specified panel and registered source without changing either."""
    from building_creator.blender.adapters.assets import registry,source_snapshots
    from building_creator.assets import AssetRegistry
    from building_creator.application.commands.village_assets import record
    from building_creator.application.commands.fence_asset_candidates import piece
    env=load_environment(scene);s=scene.bc_environment
    if env is None:raise ValueError('기존 환경을 먼저 선택하세요.')
    fence=env.data.get('fences',{}).get(s.fence_shared_id) if s.fence_shared else next((f for f in env.data.get('fences',{}).values() if f.get('parcel_id')==s.fence_parcel_id and not f.get('shared')),None)
    if not fence:raise ValueError('기존 필지와 담장을 먼저 명시적으로 선택하세요.')
    parts=layout(env.data,fence);part=next((p for p in parts if p['part_id']==s.fence_asset_panel_id and p['role'] in ('PANEL','POST','END','CORNER','SWING','SLIDE')),None)
    if not part:raise ValueError('검사할 기존 담장 패널을 명시적으로 선택하세요.')
    if part['role']=='CORNER':
        from building_creator.core.fence_assets import corner_context
        part={**part,'corner_context':corner_context(part,parts)}
    choice=scene.bc_settings.asset_choice
    if not isinstance(choice,str) or '@' not in choice:raise ValueError('등록된 사용자 에셋을 명시적으로 선택하세요.')
    aid,version=choice.rsplit('@',1);source=registry().get(aid,version);document=source.to_dict()
    geometry=document.get('extensions',{}).get('org.buildingcreator.geometry')
    if geometry is None:
        selected=AssetRegistry();selected.register(source,owner='explicit-fence-inspection')
        geometry=source_snapshots(selected).get((aid,version))
    if not isinstance(geometry,dict) or 'error' in geometry:raise ValueError('선택한 에셋의 실제 원본을 읽을 수 없습니다: '+choice)
    return {'fence_id':fence['fence_id'],'part_id':part['part_id'],'choice':choice,
            'document':scene.get('bc_environment_document'),'result':piece(record(source,geometry),part)}


def inspect_corner_requirements(scene):
    """Project both actual neighbor connections without selecting an Asset."""
    from building_creator.core.fence_assets import corner_context
    env=load_environment(scene);s=scene.bc_environment
    if env is None:raise ValueError('기존 환경이 없습니다.')
    fence=env.data.get('fences',{}).get(s.fence_shared_id) if s.fence_shared else next((f for f in env.data.get('fences',{}).values() if f.get('parcel_id')==s.fence_parcel_id and not f.get('shared')),None)
    if not fence:raise ValueError('기존 담장을 명시적으로 선택하세요.')
    parts=layout(env.data,fence);part=next((p for p in parts if p['part_id']==s.fence_asset_panel_id and p['role']=='CORNER'),None)
    if not part:raise ValueError('실제 코너 부품을 명시적으로 선택하세요: '+s.fence_asset_panel_id)
    context=corner_context(part,parts)
    return {'fence_id':fence['fence_id'],'part_id':part['part_id'],'document':scene.get('bc_environment_document'),
            'incoming_position':context['incoming_position'],'incoming_direction':context['incoming_direction'],
            'outgoing_position':[part['length'],0,0],'outgoing_direction':[1,0,0]}

def archive_sources(scene):
    import bpy,hashlib,json
    from pathlib import Path
    from building_creator.application.commands.fence_asset_export import validate
    s=scene.bc_environment
    if not s.fence_archive_path:raise ValueError('담장 보관 파일을 명시적으로 선택하세요.')
    path=Path(bpy.path.abspath(s.fence_archive_path)).resolve(strict=True)
    if not path.is_file() or path.stat().st_size>512*1024**2:raise ValueError('보관 파일 크기 또는 형식이 잘못됐습니다.')
    data=path.read_bytes();payload=validate(json.loads(data.decode('utf8')))['payload'];binding=payload['binding']
    return {'path':s.fence_archive_path,'file_sha256':hashlib.sha256(data).hexdigest(),
            'source':{k:payload[k] for k in ('environment_id','fence_id','parcel_id','owner_id','frame_id','ground_id')},
            'parts':sorted(set(binding['panels'])|set(binding.get('history',{})))}

def inspect_archive(scene):
    """Read and validate one explicit file without changing scene or source."""
    import bpy,hashlib,json
    from pathlib import Path
    from building_creator.application.commands.fence_asset_export import candidates
    env=load_environment(scene);s=scene.bc_environment
    if env is None or not s.fence_archive_path:raise ValueError('기존 환경과 보관 파일을 명시적으로 선택하세요.')
    fence=env.data.get('fences',{}).get(s.fence_shared_id) if s.fence_shared else next((f for f in env.data.get('fences',{}).values() if f.get('parcel_id')==s.fence_parcel_id and not f.get('shared')),None)
    if not fence:raise ValueError('복원할 기존 담장을 명시적으로 선택하세요.')
    info=archive_sources(scene);path=Path(bpy.path.abspath(s.fence_archive_path));data=path.read_bytes();bundle=json.loads(data.decode('utf8'))
    if hashlib.sha256(data).hexdigest()!=info['file_sha256']:raise ValueError('보관 파일이 검사 중 변경됐습니다.')
    records=candidates(env,fence['fence_id'],s.fence_asset_panel_id,bundle,allow_other=s.fence_archive_other,source_part_id=s.fence_archive_source_part)
    return {'fence_id':fence['fence_id'],'part_id':s.fence_asset_panel_id,'path':s.fence_archive_path,
            'file_sha256':hashlib.sha256(data).hexdigest(),'document':scene.get('bc_environment_document'),'records':records,
            'source':info['source'],'source_part_id':s.fence_archive_source_part if s.fence_archive_other else s.fence_asset_panel_id,'allow_other':s.fence_archive_other,
            'target':{'environment_id':env.building_id,**{k:fence[k] for k in ('fence_id','parcel_id','owner_id','frame_id','ground_id')}}}


def archive_proposal(scene,inspected):
    import json
    from building_creator.application.commands.fence_asset_replace import propose
    env=load_environment(scene);city=load_city(scene);s=scene.bc_environment
    fresh=inspect_archive(scene)
    if not inspected or fresh!=inspected:raise ValueError('보관 파일이나 선택 대상이 바뀌었습니다. 다시 검사하세요.')
    matches=[v for v in fresh['records'] if v['asset']['asset_id']+'@'+v['asset']['version']==s.fence_archive_asset_id]
    if len(matches)!=1:raise ValueError('복원할 보관 자산을 명시적으로 선택하세요.')
    confirmed=json.loads(s.fence_shared_confirm_ids) if s.fence_shared else ()
    p=propose(env,city,fresh['fence_id'],fresh['part_id'],matches[0],confirmed_parcels=confirmed)
    p=prepare(scene,p,raw(scene),inputs(scene))
    if not p['blocked']:
        base=p['validate']
        def validate():
            if inspect_archive(scene)!=fresh:raise ValueError('보관 파일이 미리보기 이후 변경됐습니다. 다시 검사하세요.')
            base()
        validate.after_apply=base.after_apply;p['validate']=validate
    return p

def asset_proposal(scene,inspected,*,reset=False,history=False):
    import json
    from building_creator.application.commands.fence_asset_replace import propose
    env=load_environment(scene);city=load_city(scene);s=scene.bc_environment
    if reset or history:
        fence=env.data.get('fences',{}).get(s.fence_shared_id) if s.fence_shared else next((f for f in env.data.get('fences',{}).values() if f.get('parcel_id')==s.fence_parcel_id and not f.get('shared')),None)
        if not fence:raise ValueError('기존 담장을 명시적으로 선택하세요.')
        selected=None
        if history:
            from building_creator.core.fence_assets import KEY,known
            value=fence.get('extensions',{}).get(KEY)
            if not known(value):raise ValueError('지원하는 담장 자산 이력이 없습니다.')
            matches=[v for v in value.get('history',{}).get(s.fence_asset_panel_id,[]) if v.get('asset',{}).get('asset_id','')+'@'+v.get('asset',{}).get('version','')==s.fence_asset_history_id]
            if len(matches)!=1:raise ValueError('복구할 이전 자산을 명시적으로 선택하세요: '+s.fence_asset_panel_id)
            selected=matches[0]
        fresh={'fence_id':fence['fence_id'],'part_id':s.fence_asset_panel_id,'result':{'record':selected}}
    else:
        fresh=inspect_panel_candidate(scene)
        if not inspected or inspected!=fresh:raise ValueError('선택한 패널과 자산을 다시 검사하세요. 문서 또는 원본이 변경됐습니다.')
    confirmed=json.loads(s.fence_shared_confirm_ids) if s.fence_shared or s.fence_seam_asset_pair else ()
    if s.fence_seam_asset_pair:
        if s.fence_shared or reset or history:raise ValueError('접합 양쪽 적용은 명시적으로 검사한 신규 자산에 사용하세요.')
        from building_creator.application.commands.fence_asset_replace import propose_pair
        p=propose_pair(env,city,fresh['fence_id'],fresh['part_id'],fresh['result']['record'],confirmed_parcels=confirmed)
    else:p=propose(env,city,fresh['fence_id'],fresh['part_id'],fresh['result']['record'],confirmed_parcels=confirmed)
    p=prepare(scene,p,raw(scene),inputs(scene))
    if not p['blocked']:
        base=p['validate']
        def validate():
            if not reset and not history and inspect_panel_candidate(scene)!=fresh:raise ValueError('패널 자산 원본이 미리보기 이후 변경됐습니다. 다시 검사하세요.')
            base()
        validate.after_apply=base.after_apply;p['validate']=validate
    return p

def contacts(scene,env,plan,f,*,accepted=None,planned=False):
    from building_creator.blender.ground_sources import surface
    if planned:
        from building_creator.blender.road_runtime import planned_surface
        sample=planned_surface(scene,env,plan,root(env.data,f['ground_id']))
    else:sample=surface(scene,env,root(env.data,f['ground_id']),plan=plan,accepted=accepted)[0]
    frame=env.data['frames'][f['frame_id']]
    parts=layout(env.data,f);access(env.data,f,parts)
    for part in parts:
        poly=[point(frame,q) for q in part['footprint']];sample.covered(poly)
        values=[sample(*point(frame,q)[:2])-frame['origin'][2] for q in sample_points(part)]
        stored=f['samples'][part['part_id']]
        if len(values)!=len(stored) or any(abs(a-b)>.001 for a,b in zip(values,stored)):raise ValueError('실제 담장 접지면이 미리보기 이후 변경됐습니다: '+part['part_id'])
        if part['role'] in ('SWING','SLIDE'):
            sample.covered([point(frame,q) for q in part['clearance_polygon']])
            if max(values)>f['gate']['level']+.05 or f['gate']['level']-min(values)>.6:raise ValueError('대문과 진입로의 접지·통과 높이 여유를 보존할 수 없습니다.')
    # Legacy scatter may not have frozen_points in authority. Inspect the
    # realized plan as well; reconciliation has already verified its real RNA.
    from building_creator.core.environment import polygon_distance,SpatialIndex,bounds_of
    from building_creator.core.vegetation import plant_radius
    index=SpatialIndex();polys={}
    for part in parts:
        poly=part.get('clearance_polygon',part['footprint']);polys[part['part_id']]=poly;index.insert(part['part_id'],bounds_of(poly))
    for entry in plan.components:
        if entry.geometry_value('kind')!='ENV_SCATTER':continue
        g=entry.payload['geometry'];other=g.get('frame',{'origin':[0,0,0],'yaw':0})
        for kind,rows in g['groups'].items():
            for row in rows:
                q=point(frame,point(other,row[:3]),inverse=True);radius=plant_radius(kind,row[3])
                if any(polygon_distance(*q[:2],polys[key])<radius-1e-6 for key in index.query(bounds_of([q],radius))):raise ValueError('담장·대문 여유가 실제 기존 식생과 충돌합니다: '+str(row[6] if len(row)>6 else digest([kind,row])))

def proposal(scene):
    if scene.bc_environment.fence_shared:
        from building_creator.blender.shared_fence_runtime import proposal as shared_proposal
        return shared_proposal(scene)
    from building_creator.application.commands.fences import propose
    from building_creator.blender.ground_sources import surface
    env=load_environment(scene);city=load_city(scene);s=scene.bc_environment
    if env is None or env.read_only or city is None:raise ValueError('편집 가능한 기존 환경·도시가 필요합니다.')
    p=env.data.get('parcels',{}).get(s.fence_parcel_id)
    if p is None:raise ValueError('기존 필지를 명시적으로 선택하세요.')
    signature=raw(scene);settings=inputs(scene);old_plan=load_environment_plan(scene)
    sampler=surface(scene,env,root(env.data,p['ground_id']),plan=old_plan)[0];frame=env.data['frames'][p['frame_id']]
    def sample(q):
        world=point(frame,q);return sampler(*world[:2])-frame['origin'][2]
    if s.fence_seam_joint:
        import json
        from building_creator.application.commands.fence_seam_edit import propose as seam_propose
        if s.fence_action!='EDIT' or s.fence_omitted or s.fence_gate!='KEEP':raise ValueError('절단 접합은 기존 구간 편집과 기존 대문 유지로 선택하세요.')
        result=seam_propose(env,city,s.fence_parcel_id,s.fence_edge,json.loads(s.fence_shared_confirm_ids),kit=s.fence_kit,material=s.fence_material,height=s.fence_height,inset=s.fence_inset,mode=s.fence_mode,sample=sample)
        return prepare(scene,result,signature,settings)
    if s.fence_action=='RESTORE':
        from building_creator.application.commands.fences import restore
        return prepare(scene,restore(env,city,s.fence_parcel_id,s.fence_retired_id),signature,settings)
    result=propose(env,city,s.fence_parcel_id,s.fence_action,edge=s.fence_edge,scope=s.fence_scope,kit=s.fence_kit,material=s.fence_material,height=s.fence_height,inset=s.fence_inset,mode=s.fence_mode,omitted=s.fence_omitted,gate_kind=s.fence_gate,gate_width=s.fence_gate_width,gate_position=s.fence_gate_position,site_id=s.fence_site_id,opened=s.fence_opened,sample=sample,joint_style=s.fence_joint_style)
    return prepare(scene,result,signature,settings)

def prepare(scene,p,signature,settings):
    from building_creator.blender.environment_runtime import prepare_environment
    env=load_environment(scene);city=load_city(scene);old_plan=load_environment_plan(scene);r=p['report']
    from building_creator.core.fence_topology import identities
    allowed=set()
    old_fences=r.get('before_fences',[r.get('before')]);new_fences=r.get('after_fences',[r.get('after')])
    for data,values in ((env.data,old_fences),(p['environment'].data,new_fences)):
        for f in values:
            if f:allowed.update(identities(f,layout(data,f)))
    parcel=env.data['parcels'][r['parcel_id']];observe_report={'road_id':'','road_ids':[],'after':parcel,'references':r['references']}
    p['before']=signature
    try:
        protected={e.component_id for e in old_plan.components if (r.get('shared') or r.get('before_fences')) and e.component['semantic'] in allowed}
        observed(scene,env,city,observe_report,protected)
        if p['blocked']:return p
        plan,_=prepare_environment(p['environment'],env,old_plan)
        changed={e.component_id for e in plan.components if e.component_id not in old_plan.component_index or e.hash!=old_plan.component_index[e.component_id].hash}
        removed=set(old_plan.component_index)-set(plan.component_index)
        for cid in changed|removed:
            entry=plan.component_index.get(cid) or old_plan.component_index[cid]
            if entry.component['semantic'] not in allowed:raise ValueError('담장 범위 밖의 기존 환경 형상이 달라집니다: '+entry.component['semantic'])
        observed(scene,env,city,observe_report,changed|removed|protected)
        for obj in EnvironmentAdapter(scene).objects(env.building_id):
            if obj.get('bc_environment_component') not in changed|removed|protected:continue
            allowed={'bc_environment_id','bc_environment_component','bc_environment_plan_hash','bc_environment_realized','bc_environment_owned','bc_locked','bc_detached','bc_boundary_asset_copy'}
            extras=set(obj.keys())-allowed
            if extras:raise ValueError('실제 담장의 사용자 속성·부착물을 먼저 보존하세요: '+obj.name+' · '+', '.join(extras))
        for f in new_fences:
            if f:contacts(scene,p['environment'],plan,f)
    except (ValueError,KeyError) as exc:r['reasons'].append(str(exc));p['blocked']=True;return p
    native={o.as_pointer():facts(o) for o in EnvironmentAdapter(scene).objects(env.building_id)}
    def guards():
        from building_creator.blender.adapters.restoration import value
        return {o.as_pointer():(tuple(v for row in o.matrix_world for v in row),value(dict(o.items()))) for o in EnvironmentAdapter(scene).objects(env.building_id) if o.get('bc_environment_component') in changed|removed|protected}
    initial_guards=guards()
    r['changed_components']=sorted(changed);r['removed_components']=sorted(removed)
    def validate():
        if raw(scene)!=signature or inputs(scene)!=settings:raise ValueError('담장 미리보기 이후 문서·입력이 변경됐습니다. 다시 미리보기하세요.')
        observed(scene,env,city,observe_report,changed|removed|protected)
        if guards()!=initial_guards:raise ValueError('담장 미리보기 이후 실제 변환·사용자 속성·부착물이 변경됐습니다.')
        for f in new_fences:
            if f:contacts(scene,p['environment'],plan,f)
    def after_apply(adapter):
        from array import array
        from mathutils import Matrix,Euler,Vector
        if raw(scene)!=signature:raise ValueError('담장 적용 중 문서가 변경됐습니다.')
        for e in adapter.ground_plan.components:
            if e.geometry_value('kind') in ('ENV_GROUND_LINK','ENV_EXTERNAL'):continue
            objects=[o for o in adapter.objects(env.building_id) if o.get('bc_environment_component')==e.component_id and o not in adapter.pending_delete]
            if len(objects)!=1:raise ValueError('담장 적용 결과가 누락·중복됐습니다: '+e.component_id)
            obj=objects[0]
            if e.component_id not in changed:
                if obj.as_pointer() in native and facts(obj)!=native[obj.as_pointer()]:raise ValueError('기존 환경이 변경됐습니다: '+e.component_id)
                continue
            g=e.payload['geometry'];values=array('f',[0])*len(obj.data.vertices)*3;obj.data.vertices.foreach_get('co',values)
            expected=array('f',[v for row in g['vertices'] for v in row]);frame=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(frame['origin']))@Euler((0,0,frame['yaw']),'XYZ').to_matrix().to_4x4()
            if values.tobytes()!=expected.tobytes() or [list(v.vertices) for v in obj.data.polygons]!=g['faces'] or [v.material_index for v in obj.data.polygons]!=g.get('face_materials',[0]*len(g['faces'])) or tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)) or obj.get('bc_environment_plan_hash')!=e.hash:raise ValueError('실제 담장·대문 형상이 계획과 다릅니다: '+e.component_id)
            if 'boundary_asset_binding' in g:
                from building_creator.core.fence_assets import KEY as FENCE_ASSETS
                from building_creator.blender.facility_asset_verification import verify
                copied=p['environment'].data['fences'][g['fence_id']]['extensions'][FENCE_ASSETS]['panels'][g['fence_part']]
                verify(obj,g,copied)
            else:
                materials=[adapter.materials.get((role,g['expression'],g.get('blockout',False),g.get('material_version',1),True)) for role in g['materials']]
                if any(m is None for m in materials) or list(obj.data.materials)!=materials or [slot.material for slot in obj.material_slots]!=materials:raise ValueError('실제 담장·대문 재질 바인딩이 계획과 다릅니다: '+e.component_id)
        for f in new_fences:
            if f:contacts(scene,p['environment'],adapter.ground_plan,f)
    validate.after_apply=after_apply;p.update(validate=validate,plan=plan)
    return p
