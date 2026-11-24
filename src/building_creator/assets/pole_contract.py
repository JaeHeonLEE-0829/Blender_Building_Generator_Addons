"""Explicit channel-to-port identities for a copied user utility pole."""
from building_creator.assets.utility_poles import CHANNELS,PROFILES

KEY='org.buildingcreator.utility_pole_binding'
VERSION='1.0.0'


def resolve(document,projected_ports):
    semantic=document.get('semantic','');kind=semantic.removeprefix('LIVING.')
    if kind not in PROFILES:raise ValueError('전신주 Asset의 한국/일본 종류가 다릅니다.')
    binding=document.get('extensions',{}).get(KEY)
    if not isinstance(binding,dict) or set(binding)!={'version','rule','ports'} or binding.get('version')!=VERSION or binding.get('rule')!=PROFILES[kind]['rule']:
        raise ValueError('전신주 Asset의 명시적 한국/일본 규칙·채널 매핑이 필요합니다: '+document['asset_id'])
    mapping=binding.get('ports')
    if not isinstance(mapping,dict) or set(mapping)!=set(CHANNELS) or any(not isinstance(v,str) or not v for v in mapping.values()) or len(set(mapping.values()))!=len(CHANNELS):
        raise ValueError('전력 세 채널과 통신 채널에 서로 다른 포트 ID를 명시하세요: '+document['asset_id'])
    ports={p['port_id']:p for p in projected_ports};result=[]
    for channel in CHANNELS:
        port=ports.get(mapping[channel]);expected='UTILITY.TELECOM' if channel=='TELECOM' else 'UTILITY.POWER'
        if port is None or port['type']!=expected or not port.get('required'):
            raise ValueError('지정한 전신주 채널의 포트 ID·종류가 다릅니다: '+document['asset_id']+' / '+channel)
        result.append({'channel':channel,'port':port})
    return result
