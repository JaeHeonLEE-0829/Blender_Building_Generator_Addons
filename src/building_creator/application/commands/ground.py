"""Explicit ground proposals. No surface is inferred, deformed or silently moved."""
from copy import deepcopy
import json
from building_creator.core.environment import APPLICATION_VERSION, GROUND_VERSION, EnvironmentDocument, bounds_of, latest_version
from building_creator.core.values import new_id,digest
from building_creator.application.commands.village import upgrade,validate_placement,CATEGORIES

PORTABLE_LINK_SOURCE='org.buildingcreator.portable_link_source'


def copy_link_for_village_export(environment,vid,gid,mesh,material_refs,resources,*,source_parts=None):
    """Build a detached transport document; the original linked surface stays authoritative."""
    from building_creator.core.ground_surface import validate_mesh
    from building_creator.application.commands.ground_resources import KEY,validate,VERSION,ANCHORED_VERSION
    from building_creator.core.environment import GROUND_RESOURCE_VERSION
    if environment.read_only:raise ValueError('읽기 전용 환경의 지면을 변환하지 않습니다.')
    d=environment.to_dict();village=d['villages'].get(vid);ground=d['grounds'].get(gid)
    if not village or not ground or ground.get('owner_id')!=vid or ground.get('kind')!='LINK':raise ValueError('선택 마을의 연결 지면을 명시적으로 지정하세요: '+str(gid))
    if any(ground.get(k) for k in ('locked','detached','user_modified')):raise ValueError('잠금·분리·직접 수정된 연결 지면은 복사하지 않습니다: '+gid)
    if PORTABLE_LINK_SOURCE in ground.get('extensions',{}):raise ValueError('기존 미지 지면 복사 기록을 덮어쓰지 않습니다: '+gid)
    validate_mesh(mesh);validate(resources,material_refs);resources=deepcopy(resources)
    if resources['version']==VERSION:
        from building_creator.core.ground_surface import deformed_mesh
        from building_creator.core.road_connections import project as project_connections
        from building_creator.core.road_junctions import project as project_junctions
        projected=dict(d,roads=project_connections(d));projected_roads=project_junctions(projected)
        sites=[deepcopy(s) for s in d['sites'].values() if s['ground_id']==gid]
        roads=[deepcopy(r) for r in projected_roads.values() if r['ground_id']==gid]
        strokes=[deepcopy(s) for s in d['strokes'] if s['ground_id']==gid]
        baseline={'version':'1.0.0','sites':sites,'roads':roads,'strokes':strokes,'vegetation':deepcopy(d['vegetation'].get(gid,{}).get('frozen_points',{}))}
        if deformed_mesh({'mesh':mesh},sites,roads,strokes)['vertices']!=mesh['vertices']:
            resources.update(version=ANCHORED_VERSION,deformation_anchor=baseline)
            validate(resources,material_refs)
    target_id=ground['target_ground_id'];target=d['grounds'][target_id];application=deepcopy(target.get('applications',{}).get(gid))
    if bool(ground.get('application_target'))!=(application is not None):raise ValueError('적용 지형의 연결 기록이 일치하지 않습니다: '+gid)
    archive={k:deepcopy(ground[k]) for k in ('target_ground_id','target_object_id','surface_evidence','application_target') if k in ground}
    original=deepcopy(ground)
    if application is not None:
        archive['application']=application;del target['applications'][gid]
        if not target['applications']:target.pop('applications')
    for key in archive:
        if key!='application':ground.pop(key,None)
    ground.update(kind='MESH',mesh=deepcopy(mesh),mesh_hash=digest(mesh),bounds=list(bounds_of(mesh['vertices'])),material_refs=list(material_refs))
    ground.setdefault('extensions',{})[KEY]=deepcopy(resources);ground['extensions'][PORTABLE_LINK_SOURCE]={'version':'1.0.0','alias_before_copy':original,**archive}
    if source_parts is not None:ground['extensions'][PORTABLE_LINK_SOURCE]['source_parts']=deepcopy(source_parts)
    if gid in d['vegetation']:
        from building_creator.core.vegetation import KEY as EDIT_KEY,VERSION as EDIT_VERSION,MESH_VERSION,FAMILY_VERSION,DENSE_VERSION
        settings=d['vegetation'][gid]
        if 'frozen_points' not in settings:raise ValueError('연결 지면의 실제 식생 점이 없습니다. 자동 재배치하지 않습니다: '+gid)
        edit=settings.setdefault('extensions',{}).setdefault(EDIT_KEY,{'version':MESH_VERSION,'entities':{},'removed':{},'exclusion_discs':[],'strokes':[]})
        if edit.get('version')==EDIT_VERSION:edit['version']=MESH_VERSION
        if edit.get('version') not in (MESH_VERSION,FAMILY_VERSION,DENSE_VERSION):raise ValueError('지원하지 않는 식생 기록을 자동 변환하지 않습니다: '+gid)
    village['ground_mode']='SELF';d['version']=latest_version(d['version'],GROUND_RESOURCE_VERSION)
    return EnvironmentDocument(d)


def conform_sites(environment,city,gid):
    """Explicit terrain4 opt-in. No read migration or new placement authority."""
    from building_creator.core.environment import PROTECTED_SURFACE_VERSION
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 환경·도시 문서가 필요합니다.')
    d=environment.data;ground=d['grounds'].get(gid)
    if not ground or ground['kind']!='TERRAIN':raise ValueError('환경 소유의 생성 지형을 명시적으로 선택하세요. 외부·복사·연결 지면은 변경하지 않습니다.')
    if not d.get('frames'):raise ValueError('기존 환경을 먼저 명시적으로 마을로 묶으세요. 좌표계를 자동 전환하지 않습니다.')
    if ground.get('surface_version',1)==4:raise ValueError('이미 보호 경계가 반영된 지형입니다: '+gid)
    if ground.get('applications') or any(g.get('target_ground_id')==gid for g in d['grounds'].values()):raise ValueError('적용·연결 마을이 참조하는 지형은 공동 전환을 지원하지 않습니다. 기존 적용/연결을 보존합니다: '+gid)
    sites={k:s for k,s in d['sites'].items() if s['ground_id']==gid}
    if not sites:raise ValueError('전환할 보호 대지가 없습니다: '+gid)
    regions={k:r for k,r in d['regions'].items() if r['ground_id']==gid}
    owner=d.get('villages',{}).get(ground['owner_id'],{})
    for key,value in [(gid,ground),(ground['owner_id'],owner),*sites.items(),*regions.items()]:
        if any(value.get(k) for k in ('locked','detached','user_modified','manual')):raise ValueError('잠금·분리·직접 수정된 전환 대상입니다: '+key)
    desired=environment.edited(lambda value:(value.update(version=latest_version(value['version'],PROTECTED_SURFACE_VERSION)),value['grounds'][gid].update(surface_version=4)))
    report={'ground_id':gid,'site_ids':sorted(sites),'region_ids':sorted(regions),'owner_id':ground['owner_id'],
        'before_surface':ground.get('surface_version',1),'after_surface':4,'reasons':[]}
    return {'environment':desired,'city':city,'report':report,'blocked':False}


def upgrade_ground(environment,city):
    env,city=upgrade(environment,city)
    version=latest_version(env.data['version'],GROUND_VERSION)
    if version!=env.data['version']:
        env=env.edited(lambda d:d.update(version=version))
    return env,city


def copy_surface(environment,city,mesh,material_refs,source_label='',*,resources=None):
    from building_creator.core.ground_surface import validate_mesh
    validate_mesh(mesh)
    env,city=upgrade_ground(environment,city);gid=new_id('gnd')
    if resources is not None:
        from building_creator.application.commands.ground_resources import validate
        from building_creator.core.environment import GROUND_RESOURCE_VERSION
        validate(resources,material_refs)
        env=env.edited(lambda d:d.update(version=latest_version(d['version'],GROUND_RESOURCE_VERSION)))
    fid=next((f for f,v in env.data['frames'].items() if v['owner_id']==env.building_id and v['origin']==[0,0,0] and v['yaw']==0),None)
    def change(d):
        nonlocal fid
        if fid is None:
            fid=new_id('frame');d['frames'][fid]={'origin':[0,0,0],'yaw':0,'owner_id':env.building_id}
        d['grounds'][gid]={'kind':'MESH','origin':[0,0,0],'bounds':list(bounds_of(mesh['vertices'])),
            'mesh':deepcopy(mesh),'mesh_hash':digest(mesh),'material_refs':list(material_refs),'source_label':source_label,
            'owner_id':env.building_id,'frame_id':fid,'locked':False,'extensions':{}}
        if resources is not None:
            from building_creator.application.commands.ground_resources import KEY
            d['grounds'][gid]['extensions'][KEY]=deepcopy(resources)
    return env.edited(change),city,gid


def link_village(environment,city,vid,target_gid,evidence):
    """Keep local sites/layout/IDs; replace only the village's physical ground."""
    env,city=upgrade_ground(environment,city)
    if any(a.get('owner_id')==vid for g in env.data['grounds'].values() for a in g.get('applications',{}).values()):raise ValueError('적용된 지형의 대상 참조는 조용히 변경하지 않습니다. 이전 적용을 Undo로 되돌리세요.')
    if vid not in env.data['villages']:raise ValueError('연결할 마을을 명시적으로 선택하세요.')
    if target_gid not in env.data['grounds']:raise ValueError('지정한 지면 참조가 없습니다.')
    target=env.data['grounds'][target_gid]
    if target['kind']=='LINK' or target.get('owner_id')==vid:raise ValueError('자체 지면 또는 순환 지면에는 연결할 수 없습니다.')
    if env.data['villages'][vid].get('locked'):raise ValueError('잠긴 마을입니다.')
    owned=[gid for gid,g in env.data['grounds'].items() if g.get('owner_id')==vid]
    if not owned:raise ValueError('연결할 마을 지면이 없습니다.')
    for category in CATEGORIES:
        if any(v.get('owner_id')==vid and (v.get('locked') or v.get('detached')) for v in env.data[category].values()):
            raise ValueError('보호된 마을 항목을 먼저 보존하거나 명시적으로 해제하세요.')
    if any(p.get('owner_id')==vid and (p.get('locked') or p.get('detached')) for p in city.data['placements'].values()):raise ValueError('보호된 건물 배치입니다.')
    def change(d):
        for gid in owned:
            old=d['grounds'][gid]
            template=deepcopy(old.get('template',old));template.pop('template',None)
            d['grounds'][gid]={**deepcopy(old),'kind':'LINK','target_ground_id':target_gid,
                'target_object_id':target.get('object_id'),'surface_evidence':evidence,'template':template}
        d['villages'][vid]['ground_mode']='LINK'
    desired=env.edited(change)
    from building_creator.core.ground_surface import refresh_links
    desired=refresh_links(desired);validate_placement(desired)
    return desired,city


def _same_record_values(left,right):
    """Compare archived dictionary values as a multiset, preserving typed data."""
    def ordered(values):return sorted(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False) for v in values)
    return ordered(left)==ordered(right)


def unapply_to_link(environment,city,vid):
    """Explicitly remove this village's terrain layer, retaining its ground link.

    Native surface/protected-height checks are required before publication. This
    command does not infer a replacement ground or move the village.
    """
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 환경·도시 문서가 필요합니다.')
    d=environment.to_dict();village=d['villages'].get(vid)
    if not village or village.get('ground_mode')!='APPLY_TERRAIN':raise ValueError('지형 적용을 해제할 마을을 명시적으로 선택하세요: '+str(vid))
    if village.get('locked') or village.get('detached'):raise ValueError('잠금·분리된 마을은 변경하지 않습니다: '+vid)
    selected=[]
    for target_id,target in d['grounds'].items():
        for source_id,app in target.get('applications',{}).items():
            if app.get('owner_id')==vid:selected.append((target_id,source_id,app))
    if not selected:raise ValueError('마을 지형 적용 기록이 없습니다: '+vid)
    allowed={'owner_id','source_ground_id','source','source_frame','target_frame','blend','bounds','extensions'}
    for target_id,source_id,app in selected:
        target=d['grounds'][target_id];source=d['grounds'].get(source_id)
        if any(target.get(k) for k in ('locked','detached','user_modified')) or not source or any(source.get(k) for k in ('locked','detached','user_modified')):raise ValueError('잠금·분리·직접 수정된 지면을 유지합니다: '+target_id+' / '+source_id)
        if source.get('owner_id')!=vid or source.get('kind')!='LINK' or source.get('target_ground_id')!=target_id or source.get('application_target')!=target_id or app.get('source_ground_id')!=source_id:raise ValueError('지형 적용·지면 연결 참조가 일치하지 않습니다: '+target_id+' / '+source_id)
        if set(app)-allowed or app.get('extensions') or set(app.get('source',{}))!={'ground','sites','roads','strokes'}:raise ValueError('적용 기록의 알 수 없는 데이터가 있어 조용히 제거하지 않습니다: '+target_id+' / '+source_id)
        archived=app['source'];current={'ground':source.get('template'),'sites':[s for s in d['sites'].values() if s['ground_id']==source_id],'roads':[r for r in d['roads'].values() if r['ground_id']==source_id],'strokes':source.get('source_strokes',[])}
        if (archived['ground']!=current['ground'] or archived['strokes']!=current['strokes'] or
            any(not _same_record_values(archived[k],current[k]) for k in ('sites','roads'))):raise ValueError('적용 기록과 현재 지형·대지·도로·높이 획이 달라 기록을 제거하지 않습니다: '+target_id+' / '+source_id)
        others=[k for k,g in d['grounds'].items() if g.get('kind')=='LINK' and g.get('target_ground_id')==target_id and g.get('owner_id')!=vid]
        if others:raise ValueError('다른 소유자의 지면 연결을 공동 변경하지 않습니다: '+target_id+' / '+', '.join(sorted(others)))
    for target_id,source_id,_ in selected:
        target=d['grounds'][target_id];del target['applications'][source_id]
        if not target['applications']:target.pop('applications')
        d['grounds'][source_id].pop('application_target')
    village['ground_mode']='LINK';d['revision']+=1
    from building_creator.core.ground_surface import refresh_links
    desired=refresh_links(EnvironmentDocument(d));validate_placement(desired)
    return desired,city,{'village_id':vid,'ground_pairs':[(a,b) for a,b,_ in selected]}


def move_applied_village(environment,city,vid,origin,yaw):
    """Move local village data and its application layer without guessing support."""
    records=[(gid,sid,app['blend']) for gid,g in environment.data['grounds'].items() for sid,app in g.get('applications',{}).items() if app.get('owner_id')==vid]
    if not records:raise ValueError('이동할 적용 지형 기록이 없습니다: '+str(vid))
    targets={gid for gid,_,_ in records};blends={blend for _,_,blend in records}
    if len(targets)!=1 or len(blends)!=1:raise ValueError('서로 다른 대상 지형·연결 폭의 공동 이동은 명시적으로 다시 구성해야 합니다: '+', '.join(sorted(targets)))
    unlayered,city,report=unapply_to_link(environment,city,vid)
    from building_creator.application.commands.village import _transform
    moved=_transform(unlayered,vid,origin,yaw,{sid for _,sid,_ in records})
    desired,city=apply_village(moved,city,vid,next(iter(targets)),next(iter(blends)))
    report.update(transition='MOVE',position=list(origin),yaw=yaw,new_ground_id=next(iter(targets)))
    return desired,city,report


def apply_village(environment,city,vid,target_gid,blend=4.):
    """Explicit editable surface layer. Keep target identity/base data and town IDs."""
    import math
    from building_creator.core.frames import point
    from building_creator.core.environment import intersects
    env,city=upgrade_ground(environment,city)
    if not math.isfinite(blend) or not .5<=blend<=100:raise ValueError('경계 연결 폭은 0.5–100m입니다.')
    target=env.data['grounds'].get(target_gid)
    if not target or target['kind'] not in ('MESH','TERRAIN'):raise ValueError('환경 소유의 편집 가능한 지면을 지정하세요. 외부 지면은 먼저 편집용 복사본을 가져오세요.')
    if target.get('locked') or target.get('detached'):raise ValueError('잠금·분리된 대상 지면은 적용할 수 없습니다.')
    owned={k:g for k,g in env.data['grounds'].items() if g.get('owner_id')==vid}
    if not owned:raise ValueError('적용할 마을이 없습니다.')
    if any(g.get('applications') for g in owned.values()) or any(a.get('owner_id')==vid for g in env.data['grounds'].values() for a in g.get('applications',{}).values()):
        raise ValueError('이미 지형에 적용된 마을입니다. Undo로 이전 적용을 되돌린 후 다시 적용하세요.')
    original_strokes=deepcopy(env.data['strokes'])
    if any(s['ground_id'] in owned and (s.get('locked') or s.get('detached')) for s in original_strokes):raise ValueError('잠금·분리된 원본 높이 획을 먼저 보존하거나 명시적으로 해제하세요.')
    # A linked alias has no editable top-level strokes. Archive source strokes,
    # including their IDs/unknown data, in the explicit application record.
    bridge=env.edited(lambda d:d.update(strokes=[s for s in d['strokes'] if s['ground_id'] not in owned]))
    linked,city=link_village(bridge,city,vid,target_gid,'pending-terrain-application')
    d=linked.to_dict()
    d['version']=latest_version(d['version'],APPLICATION_VERSION)
    target=d['grounds'][target_gid]
    target_frame=d['frames'][target['frame_id']];applications=target.setdefault('applications',{})
    for gid,old in owned.items():
        template=deepcopy(old.get('template',old))
        if template['kind']!='TERRAIN':raise ValueError('이 적용 단계는 저장된 생성 지형 마을을 지원합니다. 메시 마을 자원 묶음은 후속 범위입니다.')
        source={'ground':template,'sites':[deepcopy(s) for s in d['sites'].values() if s['ground_id']==gid],
                'roads':[deepcopy(r) for r in d['roads'].values() if r['ground_id']==gid],
                'strokes':[deepcopy(s) for s in original_strokes if s['ground_id']==gid] or deepcopy(old.get('source_strokes',[]))}
        frame=d['frames'][old['frame_id']];a,b,c,e=old['bounds']
        corners=[point(target_frame,point(frame,[x,y,0]),inverse=True) for x,y in ((a,b),(c,b),(c,e),(a,e))]
        influence=list(bounds_of(corners,blend))
        if any(intersects(influence,a['bounds']) for a in applications.values()):raise ValueError('기존 마을 지형 적용·경계 영역과 겹칩니다. 기존 보호 대상을 유지합니다.')
        applications[gid]={'owner_id':vid,'source_ground_id':gid,'source':source,'source_frame':deepcopy(frame),
            'target_frame':deepcopy(target_frame),'blend':blend,'bounds':influence,'extensions':{}}
        d['grounds'][gid]['application_target']=target_gid
        d['grounds'][gid]['source_strokes']=deepcopy(source['strokes'])
    d['villages'][vid]['ground_mode']='APPLY_TERRAIN'
    from building_creator.core.ground_surface import refresh_links
    desired=refresh_links(EnvironmentDocument(d));validate_placement(desired)
    return desired,city
