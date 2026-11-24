"""Portable resource transport. Authority remains LightingPreset/SceneLook."""
from copy import deepcopy
import base64,hashlib
from building_creator.core.lighting_presets import LightingPreset
from building_creator.core.values import digest

VERSION='1.2.0'
KEY='org.buildingcreator.village.lighting_resource'
LIMIT=64*1024**2


def lighting(resource):
    if not isinstance(resource,dict) or set(resource)!={'version','preset','hdri'} or resource.get('version')!='1.0.0':raise ValueError('지원하지 않는 마을 조명 자원 형식입니다.')
    preset=LightingPreset(resource['preset'])
    if preset.read_only:raise ValueError('지원하지 않는 조명 프리셋 자원입니다.')
    if len(preset.dumps().encode('utf8'))>1024**2:raise ValueError('마을 조명 프리셋 JSON은1MiB 이하만 지원합니다.')
    light=preset.data['look']['lighting'];item=resource.get('hdri');raw=None
    if light['hdri']:
        if not isinstance(item,dict) or set(item)!={'name','size','sha256','base64'} or item.get('name') not in ('environment.exr','environment.hdr') or light['hdri']!=item['name']:raise ValueError('묶음 HDRI는 명시된 단일 상대 자원만 사용합니다.')
        size=item.get('size');encoded=item.get('base64')
        if type(size) is not int or not 0<size<=LIMIT or not isinstance(encoded,str) or len(encoded)>4*((LIMIT+2)//3):raise ValueError('묶음 HDRI는64MiB 이하만 지원합니다.')
        try:raw=base64.b64decode(encoded,validate=True)
        except (ValueError,TypeError) as exc:raise ValueError('묶음 HDRI 전송 바이트가 잘못됐습니다.') from exc
        actual={'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
        if any(actual[k]!=item.get(k) or actual[k]!=light.get('hdri_source',{}).get(k) for k in actual):raise ValueError('묶음 HDRI의 크기·내용 해시가 다릅니다.')
        if (item['name'].endswith('.exr') and not raw.startswith(b'v/1\x01')) or (item['name'].endswith('.hdr') and not raw.startswith((b'#?RADIANCE',b'#?RGBE'))):raise ValueError('HDRI 확장자와 실제 파일 헤더가 다릅니다.')
    elif item is not None:raise ValueError('조명에 없는 HDRI를 묶음에서 추측해 사용하지 않습니다.')
    if preset.data['look']['compositing'].get('enabled'):raise ValueError('미검증 합성은 마을 조명에 자동 포함하지 않습니다.')
    return preset,raw


def validate(resources):
    if not isinstance(resources,dict) or set(resources)!={'version','lighting'} or resources['version']!='1.0.0':raise ValueError('지원하지 않는 마을 자원 목록입니다. 원본을 유지합니다.')
    lighting(resources['lighting'])


def export(preset,resource=None):
    result=deepcopy(preset)
    # A local resolved source receipt is not a portable World authority.
    for village in result['payload']['environment']['villages'].values():
        current=village.get('extensions',{}).get(KEY)
        if current is not None:
            if current.get('version')!='1.0.0':raise ValueError('새 버전 묶음 조명 참조는 자동 변환하지 않습니다.')
            village['extensions'].pop(KEY)
    if 'resources' in result['payload']:
        validate(result['payload']['resources'])
        result['payload'].pop('resources')
    if resource is not None:
        validate({'version':'1.0.0','lighting':resource})
        from building_creator.core.environment import latest_version
        result['version']=latest_version(result['version'],VERSION);result['payload']['resources']={'version':'1.0.0','lighting':deepcopy(resource)}
    result['sha256']=digest(result['payload']);return result
