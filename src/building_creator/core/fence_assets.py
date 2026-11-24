"""Explicit copied panel bindings within the existing fence authority."""
from copy import deepcopy

KEY='org.buildingcreator.fence_panel_assets'
VERSION='1.0.0'
ENVIRONMENT_VERSION='1.35.0'


def known(value):
    if not isinstance(value,dict) or not isinstance(value.get('panels'),dict):return False
    if value.get('version')=='1.0.0':return set(value)=={'version','panels'} and all(isinstance(k,str) and isinstance(v,dict) for k,v in value['panels'].items())
    if value.get('version') in ('1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):
        return (set(value)=={'version','panels','history','modes'} and isinstance(value['history'],dict) and isinstance(value['modes'],dict) and
                all(isinstance(k,str) and isinstance(v,dict) for k,v in value['panels'].items()) and
                all(isinstance(k,str) and isinstance(v,list) for k,v in value['history'].items()) and
                all(isinstance(k,str) and v in ('FOLLOW','STEP') and k in value['panels'] for k,v in value['modes'].items()))
    return (value.get('version') in ('1.1.0','1.2.0') and set(value)=={'version','panels','history'} and
            isinstance(value['history'],dict) and all(isinstance(k,str) and isinstance(v,dict) for k,v in value['panels'].items()) and
            all(isinstance(k,str) and isinstance(v,list) for k,v in value['history'].items()))


def corner_context(part,parts,*,orthogonal_only=False):
    """Derive one actual incoming end and outgoing end in the corner frame."""
    import math
    length=part['length'];a,b=part['a'],part['b'];u=[(b[i]-a[i])/length for i in (0,1)];n=[-u[1],u[0]]
    center=[(a[i]+b[i])/2 for i in (0,1)]
    incoming=[p for p in parts if p['role']=='PANEL' and p['edge_id']!=part['edge_id'] and abs(math.dist(p['b'],center)-length/2)<1e-6]
    if len(incoming)!=1:raise ValueError('코너의 이전 경계 패널을 유일하게 확인할 수 없습니다: '+part['part_id'])
    previous=incoming[0];v=[(previous['b'][i]-previous['a'][i])/previous['length'] for i in (0,1)]
    dot=sum(u[i]*v[i] for i in (0,1))
    cross=u[0]*v[1]-u[1]*v[0]
    if orthogonal_only and abs(dot)>1e-6:raise ValueError('기존 코너 기록은 직교 경계만 지원합니다: '+part['part_id'])
    if abs(cross)<0.05:raise ValueError('너무 평행하거나 되접힌 경계는 사용자 코너로 연결할 수 없습니다: '+part['part_id'])
    relative=[previous['b'][i]-a[i] for i in (0,1)]
    return {'incoming_position':[sum(relative[i]*u[i] for i in (0,1)),sum(relative[i]*n[i] for i in (0,1)),0],
            'incoming_direction':[-sum(v[i]*u[i] for i in (0,1)),-sum(v[i]*n[i] for i in (0,1)),0]}


def checked(fence,parts,*,allow_seam=False):
    """Validate every bound part against the current topology and exact input."""
    from building_creator.application.commands.fence_asset_candidates import piece
    value=fence.get('extensions',{}).get(KEY)
    if value is None:return {}
    if not known(value):raise ValueError('미지원 담장 자산 기록은 변경하지 않습니다: '+fence['fence_id'])
    by_id={p['part_id']:p for p in parts}
    from building_creator.application.commands.village_assets import merge_records
    for pid,history in value.get('history',{}).items():
        if pid not in by_id:raise ValueError('패널 자산 이력의 기존 부품 ID가 끊어졌습니다: '+pid)
        merge_records(history,[value['panels'][pid]] if pid in value['panels'] else [])
    for pid,record in value['panels'].items():
        part=by_id.get(pid)
        if not part or part['role'] not in ('PANEL','POST','END','CORNER','SWING','SLIDE'):raise ValueError('사용자 담장 자산의 기존 부품 ID가 끊어졌습니다: '+pid)
        if part['role'] in ('SWING','SLIDE') and value['version'] not in ('1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):raise ValueError('사용자 대문에는 명시적 1.5 부품 기록이 필요합니다: '+pid)
        if part['role']=='CORNER' and value['version'] not in ('1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):raise ValueError('코너 자산에는 명시적 1.4 부품 기록이 필요합니다: '+pid)
        if part['role'] in ('POST','END') and value['version'] not in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):raise ValueError('기둥·마감 자산에는 명시적 1.2 부품 기록이 필요합니다: '+pid)
        samples=fence.get('samples',{}).get(pid,[])
        if len(samples)<3:raise ValueError('사용자 담장 부품의 접지 표본이 없습니다: '+pid)
        mode=value.get('modes',{}).get(pid)
        if mode and (part['role']!='PANEL' or part['mode']!=mode):raise ValueError('명시적 패널 경사 모드가 기존 부품과 다릅니다: '+pid)
        if not mode and part['role'] not in ('SWING','SLIDE') and max(samples)-min(samples)>1e-4:
            raise ValueError('사용자 기둥·마감은 현재 평평한 접지만 지원합니다. 지형을 자동 보정하지 않습니다: '+pid)
        piece(record,{**part,'corner_context':corner_context(part,parts,orthogonal_only=value['version'] not in ('1.6.0','1.7.0','1.8.0','1.9.0'))} if part['role']=='CORNER' else part)
        if part.get('boundary_clips'):
            if value['version'] not in ('1.7.0','1.8.0','1.9.0'):raise ValueError('절단 경계 사용자 자산에는 명시적 1.7 이상 기록이 필요합니다: '+pid)
            from building_creator.generators.fence_assets import panel
            from building_creator.core.fence_seams import distance
            geometry=panel(record,part,samples,fence['fence_id'],mode)
            if any(distance(clip,vertex)<0 for clip in part['boundary_clips'] for vertex in geometry['vertices']):
                if value['version'] not in ('1.8.0','1.9.0'):raise ValueError('사용자 메시가 절단 경계를 통과합니다. 자동 절단하지 않습니다: '+pid)
                if part.get('seam_point_id') and not allow_seam:raise ValueError('절단 접합의 반대쪽 기둥 단면과 사용자 자산을 함께 명시적으로 적용하세요: '+pid)
                from building_creator.generators.fence_assets import clipped_panel
                clipped_panel(record,part,samples,fence['fence_id'],mode)
    return value['panels']


def assign(fence,part_id,record,*,role='PANEL',slope_mode=None):
    """Replace or remove one explicit binding while retaining prior records."""
    from building_creator.application.commands.village_assets import merge_records
    from building_creator.core.values import canonical_json
    result=deepcopy(fence);ext=result.setdefault('extensions',{});value=ext.get(KEY,{'version':VERSION,'panels':{}})
    if not known(value):raise ValueError('미지원 담장 자산 기록은 변경하지 않습니다: '+result['fence_id'])
    value=deepcopy(value);previous=value['panels'].get(part_id)
    if record is not None and value.get('version') in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):merge_records(value['history'].get(part_id,[]),[record])
    if previous is None and record is None:raise ValueError('기본 패널에는 제거할 사용자 자산이 없습니다: '+part_id)
    if previous is not None:
        if record is not None and canonical_json(previous)==canonical_json(record):raise ValueError('같은 사용자 자산을 중복 교체하지 않습니다: '+part_id)
        if value['version']=='1.0.0':value.update(version='1.1.0',history={})
        history=value['history'].get(part_id,[])
        merge_records(history,[previous],[record] if record is not None else [])
        value['history'][part_id]=merge_records(history,[previous])
    if record is None:del value['panels'][part_id]
    else:value['panels'][part_id]=deepcopy(record)
    if role in ('POST','END') and value['version'] not in ('1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):
        if value['version']=='1.0.0':value['history']={}
        value['version']='1.2.0'
    if slope_mode:
        if value['version']=='1.0.0':value['history']={}
        if value['version'] not in ('1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):value.update(version='1.3.0',modes={})
        value['modes'][part_id]=slope_mode
    elif value['version'] in ('1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):value['modes'].pop(part_id,None)
    if role=='CORNER':
        if value['version']=='1.0.0':value['history']={}
        if value['version'] not in ('1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):value['modes']={}
        if value['version'] not in ('1.7.0','1.8.0','1.9.0'):value['version']='1.6.0'
    if role in ('SWING','SLIDE'):
        if value['version']=='1.0.0':value['history']={}
        if value['version'] not in ('1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0'):value['modes']={}
        if value['version'] not in ('1.6.0','1.7.0','1.8.0','1.9.0'):value['version']='1.5.0'
    ext[KEY]=value
    return result
