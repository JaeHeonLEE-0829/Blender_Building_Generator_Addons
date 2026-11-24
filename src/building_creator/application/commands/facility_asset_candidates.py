"""Read-only spatial projections for explicit Environment facility Assets.

The immutable Asset record remains the only source of the mesh, materials and
connection metadata. This module does not install a replacement, alter a
facility or produce a second placement document.
"""
from copy import deepcopy
from building_creator.application.commands.village_assets import validate
from building_creator.assets.spatial import inspect
from building_creator.assets.living import PROFILES

HISTORY_KEY='org.buildingcreator.facility_asset_history'


def history_record(facility, identity):
    """Select an exact prior copied asset from one explicitly chosen facility."""
    from building_creator.application.commands.village_assets import merge_records
    history=facility.get('extensions',{}).get(HISTORY_KEY)
    if (not isinstance(history,dict) or set(history)!={'version','records'} or
        history.get('version')!='1.0.0' or not isinstance(history.get('records'),list)):
        raise ValueError('지원하는 시설 자산 이력이 없습니다: '+facility.get('facility_id',''))
    records=merge_records(history['records'])
    matches=[v for v in records if v['asset']['asset_id']+'@'+v['asset']['version']==identity]
    if len(matches)!=1:raise ValueError('복원할 시설의 이전 자산을 명시적으로 선택하세요: '+identity)
    return deepcopy(matches[0])


def retain_previous(facility,new_record):
    """Archive exact prior inputs in this facility before an explicit replacement."""
    from building_creator.application.commands.village_assets import merge_records
    from building_creator.core.values import canonical_json
    old=facility.get('asset_copy')
    if old is None:return
    if canonical_json(old)==canonical_json(new_record):raise ValueError('선택한 자산은 이미 이 시설에서 사용 중입니다. 중복 교체하지 않습니다.')
    extensions=facility.setdefault('extensions',{})
    history=extensions.get(HISTORY_KEY)
    if history is None:history={'version':'1.0.0','records':[]}
    if not isinstance(history,dict) or set(history)!={'version','records'} or history.get('version')!='1.0.0' or not isinstance(history.get('records'),list):
        raise ValueError('시설 자산 이력의 미지원 데이터는 추측해 변경하지 않습니다: '+facility['facility_id'])
    # Check conflicts even against the new input: equal ID/version with unequal
    # bytes is never an update to an immutable registered Asset.
    merge_records(history['records'],[old],[new_record])
    extensions[HISTORY_KEY]={'version':'1.0.0','records':merge_records(history['records'],[old])}


def candidate(record, facility_kind):
    """Validate an exact copied Asset and return conservative local footprints.

    This is deliberately observational: callers must still check host support,
    protected objects, source freshness and transactional publication. In
    particular, merely obtaining this projection never changes an Environment.
    """
    if facility_kind not in PROFILES:
        raise ValueError('지원하지 않는 기존 생활시설 종류입니다: '+str(facility_kind))
    asset=validate(record).to_dict()
    if record['realization'].get('kind')!='MESH':
        raise ValueError('생활시설 대체 후보에는 실제 메시 자원이 필요합니다.')
    if asset['semantic']!='LIVING.'+facility_kind:
        raise ValueError('선택한 에셋의 용도와 기존 생활시설이 다릅니다: '+asset['asset_id'])
    # A copied realization can be external to an older Asset document. Inspect
    # that exact snapshot without changing or rehashing the immutable document.
    projected=deepcopy(asset)
    projected.setdefault('extensions',{})['org.buildingcreator.geometry']=deepcopy(record['realization'])
    report=inspect(projected)
    if report['reasons']:
        raise ValueError('생활시설 대체 에셋의 공간 계약을 확인하세요: '+asset['asset_id']+' / '+', '.join(report['reasons']))
    if facility_kind=='STREETLIGHT':
        emitters=[a for a in report['anchors'] if a['role']=='LIGHT.EMITTER']
        power=[p for p in report['ports'] if p['type']=='UTILITY.POWER']
        if len(emitters)!=1 or len(power)!=1:
            raise ValueError('가로등에는 명시적인 광원 앵커 한 개와 전력 포트 한 개가 필요합니다: '+asset['asset_id'])
        q=emitters[0]['transform']['rotation_quaternion']
        if abs(q[1])>1e-7 or abs(q[2])>1e-7:
            raise ValueError('기존 가로등 광원은 아래 방향만 지원합니다. 기울어진 광원 앵커는 자동 보정하지 않습니다: '+asset['asset_id'])
    if facility_kind in ('POLE_KR','POLE_JP'):
        from building_creator.assets.pole_contract import resolve as pole_ports
        pole_ports(asset,report['ports'])
    art=None
    if facility_kind.startswith('SIGN_'):
        from building_creator.assets.sign_contract import validate as sign_art
        art=sign_art(asset,report['ports'])
    if not report['bounds'] or not report['dimensions'] or any(v<=0 for v in report['dimensions']):
        raise ValueError('생활시설 대체 메시의 실제 XYZ 치수가 필요합니다: '+asset['asset_id'])
    low,high=report['bounds']
    def rectangle(lo,hi):
        return [[lo[0],lo[1]],[hi[0],lo[1]],[hi[0],hi[1]],[lo[0],hi[1]]]
    footprints=[rectangle(low,high)]
    for area in report['clearance']:
        x,y,z=area['transform']['position'];a,b,c=area['dimensions']
        if a<=0 or b<=0 or c<=0:raise ValueError('시설 사용·통과 여유의 치수는 양수여야 합니다: '+asset['asset_id'])
        footprints.append(rectangle([x-a/2,y-b/2],[x+a/2,y+b/2]))
    return {'binding':{'asset_id':asset['asset_id'],'asset_version':asset['version'],
                       'content_hash':asset['content_hash'],'binding_mode':'EXACT'},
            'record':deepcopy(record),'bounds':deepcopy(report['bounds']),
            'dimensions':deepcopy(report['dimensions']), 'footprints':footprints,
            'anchors':deepcopy(report['anchors']),'ports':deepcopy(report['ports']),
            'clearance':deepcopy(report['clearance']),'sign_art':deepcopy(art)}
