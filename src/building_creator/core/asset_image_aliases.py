"""Declared immutable Asset image sources and explicit copied-source aliases."""
IMAGE_KEYS=tuple('material.texture_'+channel for channel in ('color_image','roughness_image','normal_image','height_image'))
KEY='org.buildingcreator.asset_image_aliases'


def slots(document):
    for record in document.get('extensions',{}).get('org.buildingcreator.asset_realizations',{}).get('records',[]):
        for geometry in (record.get('realization',{}),record.get('asset',{}).get('extensions',{}).get('org.buildingcreator.geometry',{})):
            appearance=geometry.get('appearance',{})
            if not isinstance(appearance,dict):continue
            for key in IMAGE_KEYS:
                if isinstance(appearance.get(key),str) and appearance[key]:yield appearance,key


def aliases(document):
    value=document.get('extensions',{}).get(KEY)
    if value is None:return {}
    if not isinstance(value,dict) or set(value)!={'version','paths'} or value['version']!='1.0.0' or not isinstance(value['paths'],dict):
        raise ValueError('지원하지 않는 사용자 Asset 이미지 복사 참조입니다.')
    paths=value['paths']
    if any(not isinstance(k,str) or not k or not isinstance(v,str) or not v for k,v in paths.items()):raise ValueError('사용자 Asset 이미지 원본 참조가 잘못됐습니다.')
    originals={a[k] for a,k in slots(document)}
    if set(paths)!=originals:raise ValueError('사용자 Asset 이미지 원본 참조가 누락되거나 추가됐습니다.')
    return paths
