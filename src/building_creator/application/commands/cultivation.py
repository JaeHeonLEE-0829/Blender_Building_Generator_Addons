"""Explicit crop/dike and rectangular parcel edits; IDs and site authority stay put."""
import math
from building_creator.core.cultivation import KEY,EDIT_FIELDS,bounds,known,record,follows,SURFACE_VERSION,ROW_VERSION
from building_creator.application.commands.environment import validate_change

BOUNDARY_FIELDS=('center_x','center_y','width','depth')
FIELDS=(*EDIT_FIELDS,*BOUNDARY_FIELDS,'follow_terrain')
USE_OPERATIONS=('EDIT','TO_GENERAL','CREATE','RESTORE')
DEFAULTS={'dike_height':.3,'dike_width':.6,'row_spacing':1.3,'plant_spacing':1.2,'crop_height':.65,'seed':42,'row_yaw':0.,'follow_terrain':True}


def boundary(parcel):
    from building_creator.core.environment import bounds_of
    a,b,c,d=bounds_of(parcel['polygon']);return dict(center_x=(a+c)/2,center_y=(b+d)/2,width=c-a,depth=d-b)


def edit(environment,parcel_id,**changes):
    parcel=environment.data.get('parcels',{}).get(parcel_id)
    if parcel is None or not known(record(parcel)):raise ValueError('편집할 기존 경작 필지를 명시적으로 선택하세요: '+str(parcel_id))
    if not changes or set(changes)-set(FIELDS):raise ValueError('명시적 작물·둑·지형 추종 또는 필지 경계만 편집합니다.')
    if 'follow_terrain' in changes and type(changes['follow_terrain']) is not bool:raise ValueError('지형 추종은 명시적인 선택입니다.')
    if follows(parcel) and changes.get('follow_terrain') is False:raise ValueError('다각형·경사지 경작을 이전 평면 형식으로 자동 되돌리지 않습니다. 원래 상태는 Undo로 복원하세요.')
    angle=changes.get('row_yaw',0.)
    if type(angle) not in (int,float) or not math.isfinite(angle) or not -math.pi<=angle<=math.pi:raise ValueError('경작 줄 방향은 유한한 로컬 Z 회전 -180–180도입니다.')
    rotate=record(parcel)['version']!=ROW_VERSION and angle!=0.
    if rotate and not follows(parcel) and not changes.get('follow_terrain'):raise ValueError('줄 방향 편집은 명시적 지형 추종 경작을 선택한 뒤 수행하세요. 이전 평면 형식을 자동 전환하지 않습니다.')
    for k in BOUNDARY_FIELDS:
        if k in changes and (type(changes[k]) not in (int,float) or not math.isfinite(changes[k])):raise ValueError('필지 경계는 유한한 로컬 미터 값입니다: '+k)
    old=boundary(parcel);requested={**old,**{k:v for k,v in changes.items() if k in BOUNDARY_FIELDS}}
    if requested['width']<=0 or requested['depth']<=0:raise ValueError('필지 폭·깊이는 양수여야 합니다. 축소·대체하지 않습니다.')
    def update(d):
        p=d['parcels'][parcel_id];p['extensions'][KEY].update({k:v for k,v in changes.items() if k in EDIT_FIELDS and k!='row_yaw'})
        if changes.get('follow_terrain') and not follows(p):
            p['extensions'][KEY].update(version=SURFACE_VERSION,support='TERRAIN')
        if rotate or record(parcel)['version']==ROW_VERSION:
            p['extensions'][KEY].update(version=ROW_VERSION,row_yaw=changes.get('row_yaw',record(parcel).get('row_yaw',0.)))
        # Keep every authored point ID and cyclic order, including a rectangle
        # whose first point is not the minimum corner. Unedited axes stay exact.
        p['polygon']=[[value if all(requested[k]==old[k] for k in (axis,extent)) else requested[axis]+(value-old[axis])*requested[extent]/old[extent]
                       for value,axis,extent in zip(xy,('center_x','center_y'),('width','depth'))] for xy in p['polygon']]
    return validate_change(environment,environment.edited(update))


def set_use(environment,parcel_id,operation,*,history_id='',settings=None):
    """Explicit existing parcel use, preserving its boundaries and site authority."""
    from copy import deepcopy
    from building_creator.core.parcels import editable
    from building_creator.core.cultivation_use import archive,selected,history,known as known_history
    d=environment.data;p=d.get('parcels',{}).get(parcel_id)
    if p is None or operation not in ('TO_GENERAL','CREATE','RESTORE'):raise ValueError('기존 필지와 명시적 용도 전환을 선택하세요: '+str(parcel_id))
    editable(d,p)
    scope=(p,d['regions'][p['region_id']],d['grounds'][p['ground_id']],d['frames'][p['frame_id']],d.get('villages',{}).get(p['owner_id'],{}),record(p) or {})
    if any(v.get(k) for v in scope for k in ('locked','detached','user_modified','overrides')):raise ValueError('잠금·분리·직접 수정된 필지·지면·소유자를 보존합니다: '+parcel_id)
    if d['regions'][p['region_id']]['kind']!='COUNTRYSIDE':raise ValueError('이번 경작 용도는 명시적으로 선택한 시골 구역의 기존 필지에서 사용합니다: '+parcel_id)
    if not known_history(history(p)):raise ValueError('변경·새 버전의 경작 보관 기록을 먼저 보존하세요: '+parcel_id)
    value=record(p)
    if operation=='TO_GENERAL':
        if not known(value):raise ValueError('일반 필지로 전환할 기존 경작 설정이 없습니다: '+parcel_id)
    else:
        if value is not None:raise ValueError('기존 경작 설정을 새 작물로 덮어쓰지 않습니다. 기존 편집 또는 명시적 일반 필지 전환을 사용하세요: '+parcel_id)
        refs=[sid for sid,s in d['sites'].items() if s.get('parcel_id')==parcel_id]
        if refs:raise ValueError('경작 전환이 기존 건물 보호 대지를 덮습니다. 건물·진입로를 자동 변경하지 않습니다: '+parcel_id+' / '+', '.join(refs))
        fences=[fid for fid,f in d.get('fences',{}).items() if f.get('parcel_id')==parcel_id]
        if p.get('yard') or fences:raise ValueError('경작 전환이 기존 마당·담장·대문을 덮습니다: '+parcel_id+' / '+', '.join(fences))
        if operation=='RESTORE':value=selected(p,history_id)
        else:
            if not isinstance(settings,dict) or set(settings)-set(EDIT_FIELDS) or set(EDIT_FIELDS)-{'row_yaw'}-set(settings) or type(settings.get('seed')) is not int:raise ValueError('새 경작의 작물·둑·완전한 정수 시드를 모두 명시하세요.')
            ground=d['grounds'][p['ground_id']]
            direction=settings.get('row_yaw',0.)
            if type(direction) not in (int,float) or not math.isfinite(direction) or not -math.pi<=direction<=math.pi:raise ValueError('경작 줄 방향은 유한한 로컬 Z 회전 -180–180도입니다.')
            value={'version':ROW_VERSION if direction else SURFACE_VERSION,'support':'TERRAIN','level':ground.get('origin',[0,0,0])[2],**{k:deepcopy(v) for k,v in settings.items() if k!='row_yaw' or direction},'extensions':{}}
    def update(data):
        parcel=data['parcels'][parcel_id]
        if operation=='TO_GENERAL':archive(parcel)
        else:parcel.setdefault('extensions',{})[KEY]=deepcopy(value)
    desired=validate_change(environment,environment.edited(update))
    if operation!='TO_GENERAL':
        from building_creator.core.cultivation_use import check_protected
        check_protected(desired,parcel_id)
    return desired
