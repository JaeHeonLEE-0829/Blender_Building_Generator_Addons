"""Explicit bridge proposals through the existing Environment/City pair."""
from copy import deepcopy
from building_creator.core.bridges import VERSION,KINDS,ENVIRONMENT_VERSION,FLAGS,FIELDS,shape,validate_record,road_bindings,deck_joints,deck_guests
from building_creator.core.environment import EnvironmentDocument,latest_version,bounds_of
from building_creator.core.values import new_id

PARAMETERS=('width','sidewalk','deck_thickness','deck_height','approach_length','pier_spacing','pier_size','rail_height','water_clearance','wave_allowance','channel_clearance','foundation_embed')
DEFAULTS=dict(width=2.,sidewalk=0.,deck_thickness=.4,deck_height=7.6,approach_length=8.,pier_spacing=6.,pier_size=.5,rail_height=1.1,water_clearance=.5,wave_allowance=.2,channel_clearance=1.,foundation_embed=.75)


def _editable(d,b,identity,*,own_lock=False):
    region=d.get('regions',{}).get(b.get('region_id'));ground=d['grounds'].get(b.get('ground_id'))
    if region is None or ground is None:raise ValueError('교량의 구역·지면을 명시하세요: '+identity)
    record={**b,'locked':False} if own_lock else b
    for value in (record,region,ground,d.get('villages',{}).get(b.get('owner_id'),{})):
        if any(value.get(k) for k in FLAGS) or value.get('attachments'):raise ValueError('잠금·분리·사용자 수정·부착물의 교량 대상을 보존합니다: '+identity)
    if ground.get('applications') or ground.get('application_target'):raise ValueError('적용 지형은 Undo 후 교량을 편집하세요. 기존0.8.11 제한을 유지합니다: '+identity)


def propose(environment,city,region_id,action,*,bridge_id='',kind=None,points=None,road_endpoints=None,water_ids=None,reset=False,coedit_roads=False,companions=None,**parameters):
    """`companions` re-lays bridges standing on this one's deck within the same change: {bridge_id: fields}."""
    if type(reset) is not bool or type(coedit_roads) is not bool:raise ValueError('기초 재설정·도로 공동 편집은 명시적인 참/거짓 선택이 필요합니다.')
    if environment.read_only or city is None or city.read_only or city.data['version']!='1.2.0' or not environment.data.get('frames'):raise ValueError('편집 가능한 기존 환경·도시·구역이 필요합니다.')
    d=environment.to_dict();before=d.get('bridges',{}).get(bridge_id);region=d['regions'].get(region_id)
    if region is None or action not in ('CREATE','EDIT','REMOVE','RESET_FOUNDATIONS','LOCK','UNLOCK') or action!='CREATE' and before is None:raise ValueError('기존 교량·구역과 명시적 작업을 선택하세요.')
    if action=='CREATE' and bridge_id:raise ValueError('새 교량이 기존 ID를 덮어쓰지 않습니다.')
    if set(parameters)-set(PARAMETERS):raise ValueError('알 수 없는 교량 매개변수를 기존 권위로 채택하지 않습니다.')
    bid=bridge_id or new_id('brdg');b=deepcopy(before) if before else {'bridge_version':VERSION,'bridge_id':bid,**{k:region[k] for k in ('ground_id','owner_id','frame_id')},'region_id':region_id,'kind':'PEDESTRIAN','points':[],'point_ids':[new_id('brpt'),new_id('brpt')],'road_endpoints':[],'road_binding':[],'water_ids':[],'extensions':{},**DEFAULTS}
    if b['region_id']!=region_id:raise ValueError('선택한 교량의 원래 구역을 유지하세요: '+bid)
    report={'action':action,'bridge_id':bid,'before':deepcopy(before),'after':None,'affected_bridge_ids':[bid],'affected_part_ids':[],'affected_road_ids':[],'water_ids':deepcopy(b['water_ids']),'reasons':[]}
    result={'blocked':True,'environment':environment,'city':city,'report':report}
    try:
        # Capture the requested geometry before protection/binding validation.
        # It is only a preview candidate; a blocked proposal keeps the source pair.
        if action not in ('LOCK','UNLOCK','REMOVE'):
            if kind is not None:b['kind']=kind;b['bridge_version']=KINDS.get(kind,b['bridge_version'])
            if points is not None:b['points']=deepcopy(points)
            if water_ids is not None:b['water_ids']=list(water_ids)
            if road_endpoints is not None:b['road_endpoints']=deepcopy(road_endpoints)
            b.update({k:v for k,v in parameters.items() if v is not None})
        _editable(d,b,bid,own_lock=action in ('LOCK','UNLOCK'))
        if action in ('LOCK','UNLOCK'):b['locked']=action=='LOCK'
        elif action=='REMOVE':
            from building_creator.application.commands.water_network import _unused
            if b.get('extensions') or set(b)-{'bridge_version','bridge_id',*FIELDS,'kind','points','point_ids','road_endpoints','road_binding','water_ids','foundations','extensions',*PARAMETERS,*FLAGS}:raise ValueError('삭제할 교량의 미지 데이터를 먼저 보존하세요: '+bid)
            guests=deck_guests(d,b)
            if guests:raise ValueError('이 다리 상판에 이어진 다른 다리가 있습니다. 이어진 다리를 먼저 삭제하세요: '+', '.join(g[-6:] for g in guests))
            for pid,foundation in b['foundations'].items():
                if any(foundation.get(k) for k in FLAGS) or set(foundation)-{'position','bottom'}:raise ValueError('삭제할 기초의 사용자 데이터·잠금을 먼저 보존하세요: '+pid)
            _unused(d,city,'bridges',bid,{bid,*b['point_ids'],*shape(b)['part_ids']})
        else:
            if b['kind']=='ROAD' and before and coedit_roads:
                for ref in b['road_endpoints']:
                    road=d['roads'].get(ref['road_id'])
                    if road is None:raise ValueError('공동 편집할 기존 도로 참조가 끊어졌습니다: '+ref['road_id'])
                    _editable(d,road,ref['road_id']);road.update(width=b['width'],sidewalk=b['sidewalk'])
            if b['kind']=='ROAD' and (action=='CREATE' or road_endpoints is not None):
                from building_creator.core.road_connections import endpoint
                if len(b['road_endpoints'])!=2:raise ValueError('도로교 양 끝의 기존 도로·끝점을 명시하세요.')
                b['points']=[endpoint(d,r.get('road_id'),r.get('point_id'))['position'] for r in b['road_endpoints']]
            validate_record(b,require_foundations=False);b['road_binding']=_capture_bindings(b['road_binding'],road_bindings(d,b))
            if action in ('CREATE','RESET_FOUNDATIONS') or reset:
                from building_creator.generators.bridges import reset_foundations
                b=reset_foundations(d,b)
        roads={r['road_id'] for value in (before or {},b) for r in value.get('road_endpoints',[])}
        if before and action not in ('LOCK','UNLOCK'):
            old_parts={p['part_id']:p for p in shape(before)['supports']};new_parts={} if action=='REMOVE' else {p['part_id']:p for p in shape(b)['supports']}
            for pid,f in before['foundations'].items():
                if old_parts.get(pid)!=new_parts.get(pid) and any(f.get(k) for k in FLAGS):raise ValueError('보호된 교각·교대의 실제 형상을 보존합니다: '+pid)
        for rid in roads:
            r=d['roads'].get(rid)
            if r is None:raise ValueError('유지할 교량의 기존 도로 참조가 끊어졌습니다: '+rid)
            _editable(d,r,rid)
            from building_creator.core.roads import KEY
            state=r.get('extensions',{}).get(KEY,{})
            refs=[ref for value in (before or {},b) for ref in value.get('road_endpoints',[]) if ref['road_id']==rid]
            for ref in refs:
                if any(state.get('point_state',{}).get(ref['point_id'],{}).get(k) for k in FLAGS):raise ValueError('교량에 연결한 잠긴 도로 끝점은 먼저 명시적으로 해제하세요: '+rid+' / '+ref['point_id'])
        d['version']=latest_version(d['version'],ENVIRONMENT_VERSION);d['revision']+=1;d.setdefault('bridges',{})
        # Bridges this one stands on get a rail opening; bridges standing on this one follow its deck.
        joined=before is not None and action not in ('LOCK','UNLOCK')
        hosts={j['bridge_id'] for j in deck_joints(environment.data,before) if j} if joined else set();guests=set(deck_guests(environment.data,before)) if joined else set()
        if action=='REMOVE':d['bridges'].pop(bid)
        else:
            d['bridges'][bid]=b;report['after']=deepcopy(b)
            if companions and action!='EDIT':raise ValueError('함께 옮길 다리는 기존 교량 편집에서만 지정합니다.')
            for gid,fields in sorted((companions or {}).items()):
                # A bridge standing on this deck follows it: same record, landings and deck re-laid.
                if set(fields)-{'points','water_ids',*PARAMETERS}:raise ValueError('함께 옮길 다리의 알 수 없는 값을 채택하지 않습니다: '+gid)
                g=deepcopy(d['bridges'][gid]);_editable(d,g,gid);g.update(deepcopy(fields));validate_record(g,require_foundations=False)
                from building_creator.generators.bridges import reset_foundations
                d['bridges'][gid]=reset_foundations(d,g)
            if action not in ('LOCK','UNLOCK'):
                hosts|={j['bridge_id'] for j in deck_joints(d,b) if j};kept=set(deck_guests(d,b))
                if guests-kept:raise ValueError('이 다리 상판에 이어진 다른 다리가 떨어집니다. 이어진 다리를 먼저 옮기거나 삭제하세요: '+', '.join(g[-6:] for g in sorted(guests-kept)))
                guests|=kept
        for other in sorted(hosts|guests):
            _editable(d,d['bridges'][other],other)
            if other not in report['affected_bridge_ids']:report['affected_bridge_ids'].append(other)
        if action not in ('LOCK','UNLOCK'):
            # A neighbour at the same curb gives up or regains part of its rounded corner.
            from building_creator.core.bridge_road_joints import signature
            for other,record in sorted(environment.data.get('bridges',{}).items()):
                if other!=bid and other in d['bridges'] and other not in report['affected_bridge_ids'] and signature(environment.data,record)!=signature(d,d['bridges'][other]):report['affected_bridge_ids'].append(other)
        desired=EnvironmentDocument(d)
        if desired.read_only:raise ValueError('미지원 교량 형식을 읽기 전용으로 보존합니다.')
        if action not in ('REMOVE','LOCK','UNLOCK'):
            from building_creator.generators.bridges import verify_support
            verify_support(d,b)
            for gid in sorted(companions or {}):verify_support(d,d['bridges'][gid])
        result.update(blocked=False,environment=desired)
    except (ValueError,KeyError,TypeError) as exc:report['reasons'].append(str(exc))
    _preview_scope(report,b,d,environment.data,coedit_roads)
    return result


def _preview_scope(report,candidate,document,source,coedit_roads):
    """Describe attempted targets even when protection prevents publication.

    Invalid candidates remain visible as values, but only valid finite geometry
    contributes preview bounds/part IDs. This never validates a blocked proposal
    or mutates its authoritative document, plan or identifiers.
    """
    report.update(after=None if report['action']=='REMOVE' else deepcopy(candidate),coedit_roads=coedit_roads,changed_roads=[],road_width_requests=[])
    parts=set();roads=set();waters=set()
    for key,record in (('before',report['before']),('after',report['after'])):
        report[key+'_bounds']=None
        if not record:continue
        for ref in record.get('road_endpoints',[]):
            if isinstance(ref,dict) and isinstance(ref.get('road_id'),str):roads.add(ref['road_id'])
        waters.update(v for v in record.get('water_ids',[]) if isinstance(v,str))
        try:
            validate_record(record,require_foundations=False);spec=shape(record)
        except (ValueError,KeyError,TypeError,ZeroDivisionError):continue
        parts.update(spec['part_ids']);report[key+'_bounds']=bounds_of(spec['footprint'])
    for rid in sorted(roads):
        old=source.get('roads',{}).get(rid);new=document.get('roads',{}).get(rid)
        if old is not None:
            report['road_width_requests'].append({'road_id':rid,'before_width':old['width'],'before_sidewalk':old.get('sidewalk',0),'requested_width':candidate.get('width'),'requested_sidewalk':candidate.get('sidewalk')})
            if new!=old:report['changed_roads'].append({'road_id':rid,'before':deepcopy(old),'after':deepcopy(new)})
    report.update(affected_part_ids=sorted(parts),affected_road_ids=sorted(roads),water_ids=sorted(waters))
def _capture_bindings(previous,live):
    """Refresh known physical fields while retaining opaque captured metadata."""
    from building_creator.core.road_connections import binding
    result=[]
    for i,new in enumerate(live):
        old=previous[i] if i<len(previous) else {};unknown=set(old)-set(new)
        if old.get('road_id',new['road_id'])!=new['road_id'] and unknown:raise ValueError('다른 도로로 옮길 기존 진입 참조의 미지 데이터를 먼저 보존하세요: '+str(old.get('road_id')))
        if any(old.get(k) for k in FLAGS) and binding(old)!=binding(new):raise ValueError('잠금·직접 수정된 기존 교량 진입 참조를 보존합니다: '+str(old.get('road_id')))
        merged=deepcopy(old)
        for key,value in new.items():
            if isinstance(value,dict) and isinstance(old.get(key),dict):merged[key]={**deepcopy(old[key]),**deepcopy(value)}
            else:
                if isinstance(old.get(key),dict) and not isinstance(value,dict) and old[key]:raise ValueError('교량 진입 참조의 중첩 데이터를 조용히 버리지 않습니다: '+key)
                merged[key]=deepcopy(value)
        result.append(merged)
    if len(previous)>len(live) and previous:raise ValueError('기존 교량 진입 참조를 제거하려면 해당 메타데이터를 먼저 명시적으로 보존하세요.')
    return result


