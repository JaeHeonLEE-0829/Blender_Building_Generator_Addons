"""Explicit user-declared artwork parameters for a copied road sign Asset."""
from building_creator.assets.road_signs import PROFILES

KEY='org.buildingcreator.road_sign_art'
VERSION='1.0.0'


def validate(document,ports,sign=None):
    kind=document.get('semantic','').removeprefix('LIVING.')
    if kind not in PROFILES:raise ValueError('도로 표지 Asset의 용도가 다릅니다.')
    art=document.get('extensions',{}).get(KEY)
    if not isinstance(art,dict) or set(art)!={'version','rule','speed','arrow'} or art.get('version')!=VERSION or art.get('rule') not in ('KR','JP'):
        raise ValueError('도로 표지 자산의 명시적 표기 규칙이 필요합니다: '+document['asset_id'])
    if (kind=='SIGN_SPEED' and (type(art['speed']) is not int or art['speed'] not in range(10,81,10))) or (kind!='SIGN_SPEED' and art['speed'] is not None):
        raise ValueError('도로 표지 자산의 실제 속도 표기를 명시하세요: '+document['asset_id'])
    if (kind=='SIGN_DIRECTION' and art['arrow'] not in ('STRAIGHT','LEFT','RIGHT')) or (kind!='SIGN_DIRECTION' and art['arrow'] is not None):
        raise ValueError('도로 표지 자산의 실제 화살표 표기를 명시하세요: '+document['asset_id'])
    view=[p for p in ports if p['type']=='ROAD.SIGN_VIEW' and p.get('required')]
    if len(view)!=1 or view[0]['direction'][1]>-0.999999:
        raise ValueError('도로 표지에는 -Y 정면을 향하는 명시적 시인 포트 한 개가 필요합니다: '+document['asset_id'])
    if sign is not None and (art['rule']!=sign.get('rule') or (kind=='SIGN_SPEED' and art['speed']!=sign.get('speed')) or (kind=='SIGN_DIRECTION' and art['arrow']!=sign.get('arrow'))):
        raise ValueError('자산에 명시한 국가·속도·방향 표기가 시설의 도로 표지 설정과 다릅니다. 자동 변경하지 않습니다: '+document['asset_id'])
    return art
