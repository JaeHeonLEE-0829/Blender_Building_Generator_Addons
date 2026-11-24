"""Pure water edits; proposals reuse Environment nodes/edges and City refs."""
from copy import deepcopy

from building_creator.core.values import new_id
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.water_network import VERSION,ENVIRONMENT_VERSION,FIELDS,FLAGS,report as graph_report,position as validate_position
from building_creator.core.parcels import root


def _editable(d,record,identity,*,own_lock=False):
    if own_lock:record={**record,'locked':False}
    region=d.get('regions',{}).get(record.get('region_id'));ground=d.get('grounds',{}).get(record.get('ground_id'))
    if region is None or ground is None:raise ValueError('수계 구역·지면을 명시적으로 선택하세요: '+identity)
    target=d['grounds'][root(d,record['ground_id'])];village=d.get('villages',{}).get(record.get('owner_id'),{})
    if any(v.get(k) for v in (record,region,ground,target,village) for k in FLAGS) or record.get('attachments'):
        raise ValueError('잠금·분리·사용자 수정·부착물이 있는 수계 대상을 보존합니다: '+identity)
    if ground['kind']!='TERRAIN' or ground.get('surface_version',1)<2:raise ValueError('현재 수계 편집은 환경 소유 삼각형 지형을 지원합니다. 외부·복사·연결 지면은 자동 변경하지 않습니다: '+record['ground_id'])
    if target.get('applications') or ground.get('application_target'):raise ValueError('적용 지형의 수계 편집은 지형 적용을 Undo한 뒤 수행하세요. 기존 0.8.11 제한을 유지합니다: '+record['ground_id'])


def _source(environment,city):
    if environment.read_only or city is None or city.read_only or city.data['version']!='1.2.0' or not environment.data.get('frames'):
        raise ValueError('편집 가능한 기존 환경·도시와 좌표계가 필요합니다.')
    return environment.to_dict()


def _unused(d,city,category,key,ids):
    from building_creator.application.commands.road_connections import mentions
    for name,records in d.items():
        if not isinstance(records,dict):continue
        for identity,value in records.items():
            if name==category and identity==key:continue
            if mentions(value,ids):raise ValueError('삭제할 수계의 기존 참조를 먼저 명시적으로 처리하세요: '+key+' / '+name+' / '+str(identity))
    if mentions(city.data,ids):raise ValueError('도시가 삭제할 수계 대상을 참조합니다: '+key)


def level_impact(data,report):
    """Display witness from the captured authority, never a solver or a stored water level."""
    a,b=report.get('before'),report.get('after')
    if report['action']!='NODE_EDIT' or not a or not b:return None
    if a['position'][2]==b['position'][2]:return None
    def height(node):return data['frames'][node['frame_id']]['origin'][2]+node['position'][2]
    nid=report['node_id'];fixed={}
    for eid in report['affected_edge_ids']:
        edge=data.get('water_edges',{}).get(eid)
        if not edge or nid not in (edge['source_id'],edge['target_id']):continue
        other=edge['target_id'] if edge['source_id']==nid else edge['source_id'];v=data['water_nodes'][other]
        if v.get('locked'):fixed[other]=height(v)
    return dict(before=height(a),requested=height(b),fixed=sorted(fixed.items()))


def _finish(environment,city,d,report):
    d['version']=latest_version(d['version'],ENVIRONMENT_VERSION);d['revision']=environment.data['revision']+1
    result={'environment':environment,'city':city,'report':report,'blocked':True}
    try:
        desired=EnvironmentDocument(d)
        if desired.read_only:raise ValueError('미지원 수계 데이터가 있으므로 기존 문서를 보존합니다.')
        from building_creator.core.water_surface import layout
        from building_creator.core.environment import bounds_of
        before,after=layout(environment.data),layout(d);changed=[];affected_nodes=set(report['affected_node_ids']);affected_edges=set(report['affected_edge_ids'])
        for key in sorted(set(before)|set(after)):
            a,b=before.get(key),after.get(key)
            if a==b:continue
            value=b or a;identity=value['identity'];category='water_nodes' if key.startswith('water-node:') else 'water_edges'
            if identity in environment.data.get(category,{}):_editable(environment.data,environment.data[category][identity],identity)
            (affected_nodes if category=='water_nodes' else affected_edges).add(identity)
            changed.append({'identity':identity,'category':category,'before_bounds':bounds_of(a['outline']) if a else None,'after_bounds':bounds_of(b['outline']) if b else None})
        def ground_shape(s):return None if s is None else {k:s[k] for k in ('ground_id','outline','vertices','faces','burial')}
        terrain=[change for change in changed if ground_shape(before.get(('water-node:' if change['category']=='water_nodes' else 'water-edge:')+change['identity']))!=ground_shape(after.get(('water-node:' if change['category']=='water_nodes' else 'water-edge:')+change['identity']))]
        report.update(affected_node_ids=sorted(affected_nodes),affected_edge_ids=sorted(affected_edges),surface_changes=changed,terrain_changes=terrain)
        report['network']=graph_report(d);result.update(environment=desired,blocked=False)
    except (ValueError,KeyError,TypeError) as exc:report['reasons'].append(str(exc))
    return result


def node(environment,city,region_id,action,*,node_id='',position=None,role=None):
    d=_source(environment,city);region=d['regions'].get(region_id)
    if region is None:raise ValueError('수계를 편집할 기존 구역을 명시적으로 선택하세요.')
    before=d.get('water_nodes',{}).get(node_id) if node_id else None
    if action not in ('CREATE','EDIT','REMOVE','LOCK','UNLOCK') or action!='CREATE' and before is None:raise ValueError('기존 수계 연결점과 작업을 선택하세요.')
    if action=='CREATE' and node_id:raise ValueError('신규 수계 연결점이 기존 ID를 덮어쓰지 않습니다.')
    nid=node_id or new_id('wnod');candidate=deepcopy(before) if before else {'water_version':VERSION,**{k:region[k] for k in ('ground_id','owner_id','frame_id')},'region_id':region_id,'extensions':{}}
    if candidate['region_id']!=region_id:raise ValueError('선택한 연결점의 원래 구역을 유지하세요: '+nid)
    _editable(d,candidate,nid,own_lock=action in ('LOCK','UNLOCK'));affected=sorted(eid for eid,e in d.get('water_edges',{}).items() if nid in (e['source_id'],e['target_id']))
    if action not in ('LOCK','UNLOCK'):
        for eid in affected:_editable(d,d['water_edges'][eid],eid)
    report={'action':'NODE_'+action,'node_id':nid,'edge_id':'','before':deepcopy(before),'after':None,'affected_node_ids':[nid],'affected_edge_ids':affected,'reasons':[]}
    if action=='REMOVE':
        if affected:raise ValueError('연결된 구간을 먼저 명시적으로 해제하세요: '+nid+' / '+', '.join(affected))
        if set(candidate)-{'water_version',*FIELDS,'position','role','name','extensions',*FLAGS} or candidate.get('extensions'):raise ValueError('수계 연결점의 미지 데이터를 먼저 보존하세요: '+nid)
        _unused(d,city,'water_nodes',nid,{nid});d['water_nodes'].pop(nid)
    else:
        if action in ('LOCK','UNLOCK'):candidate['locked']=action=='LOCK'
        else:
            if position is not None:candidate['position']=list(position)
            if role is not None:candidate['role']=role
        d.setdefault('water_nodes',{})[nid]=candidate;report['after']=deepcopy(candidate)
    return _finish(environment,city,d,report)


def edge(environment,city,action,*,edge_id='',source_id='',target_id='',kind=None,width=None,depth=None,bank_width=None,wet_width=None,flow_speed=None,index=0,position=None):
    d=_source(environment,city);before=d.get('water_edges',{}).get(edge_id) if edge_id else None
    if action not in ('CREATE','EDIT','REMOVE','ADD_POINT','MOVE_POINT','DELETE_POINT','REVERSE','LOCK','UNLOCK','LOCK_POINT','UNLOCK_POINT') or action!='CREATE' and before is None:raise ValueError('기존 수계 구간과 작업을 명시적으로 선택하세요.')
    if action=='CREATE' and edge_id:raise ValueError('신규 수계 구간이 기존 ID를 덮어쓰지 않습니다.')
    eid=edge_id or new_id('wedge')
    if action=='CREATE':
        source=d.get('water_nodes',{}).get(source_id);target=d.get('water_nodes',{}).get(target_id)
        if not source or not target:raise ValueError('연결할 두 기존 수계 연결점을 명시적으로 선택하세요.')
        candidate={'water_version':VERSION,**{k:source[k] for k in FIELDS},'source_id':source_id,'target_id':target_id,'kind':'CHANNEL','control_points':[],'point_ids':[],'point_locks':{},'width':2,'depth':1,'bank_width':1,'wet_width':.2,'flow_speed':1,'extensions':{}}
    else:candidate=deepcopy(before)
    _editable(d,candidate,eid,own_lock=action in ('LOCK','UNLOCK'))
    if action not in ('LOCK','UNLOCK','LOCK_POINT','UNLOCK_POINT'):
        for nid in (candidate['source_id'],candidate['target_id']):_editable(d,d['water_nodes'][nid],nid)
    report={'action':'EDGE_'+action,'edge_id':eid,'node_id':'','before':deepcopy(before),'after':None,'affected_node_ids':sorted({candidate['source_id'],candidate['target_id']}),'affected_edge_ids':[eid],'affected_point_ids':[],'reasons':[]}
    if action=='REMOVE':
        known={'water_version',*FIELDS,'source_id','target_id','kind','control_points','point_ids','point_locks','width','depth','bank_width','wet_width','flow_speed','name','extensions',*FLAGS}
        if set(candidate)-known or candidate.get('extensions'):raise ValueError('수계 구간의 미지 데이터를 먼저 보존하세요: '+eid)
        if any(candidate.get('point_locks',{}).values()):raise ValueError('잠긴 제어점을 먼저 명시적으로 해제하세요: '+eid)
        _unused(d,city,'water_edges',eid,{eid,*candidate['point_ids']});d['water_edges'].pop(eid)
    else:
        if action in ('LOCK','UNLOCK'):candidate['locked']=action=='LOCK'
        elif action in ('LOCK_POINT','UNLOCK_POINT'):
            if type(index) is not int or not 0<=index<len(candidate['point_ids']):raise ValueError('잠금을 변경할 기존 제어점을 명시적으로 선택하세요.')
            pid=candidate['point_ids'][index];candidate['water_version']=VERSION;candidate.setdefault('point_locks',{})[pid]=action=='LOCK_POINT';report['affected_point_ids']=[pid]
        elif action in ('CREATE','EDIT'):
            for key,value in (('kind',kind),('width',width),('depth',depth),('bank_width',bank_width),('wet_width',wet_width),('flow_speed',flow_speed)):
                if value is not None:candidate[key]=value
        elif action=='REVERSE':
            candidate['source_id'],candidate['target_id']=candidate['target_id'],candidate['source_id'];candidate['control_points'].reverse();candidate['point_ids'].reverse()
        elif action=='ADD_POINT':
            if type(index) is not int or not 0<=index<=len(candidate['point_ids']):raise ValueError('제어점을 추가할 기존 구간을 선택하세요.')
            validate_position(position)
            candidate['control_points'].insert(index,list(position));candidate['point_ids'].insert(index,new_id('wpt'))
            report['affected_point_ids']=[candidate['point_ids'][index]]
        else:
            if type(index) is not int or not 0<=index<len(candidate['point_ids']):raise ValueError('편집할 기존 수계 제어점을 선택하세요.')
            pid=candidate['point_ids'][index];report['affected_point_ids']=[pid]
            if candidate.get('point_locks',{}).get(pid):raise ValueError('잠긴 수계 제어점의 위치·수위를 보존합니다: '+pid)
            if action=='MOVE_POINT':validate_position(position);candidate['control_points'][index]=list(position)
            else:
                _unused(d,city,'water_edges',eid,{pid})
                from building_creator.application.commands.road_connections import mentions
                if mentions({k:v for k,v in candidate.items() if k not in ('control_points','point_ids','point_locks')},{pid}):raise ValueError('수계 제어점의 미지 참조·부착물을 먼저 명시적으로 처리하세요: '+pid)
                candidate['control_points'].pop(index);candidate['point_ids'].pop(index)
                if 'point_locks' in candidate:candidate['point_locks'].pop(pid,None)
        d.setdefault('water_edges',{})[eid]=candidate;report['after']=deepcopy(candidate)
    return _finish(environment,city,d,report)
