"""Observational comparison of a chosen village bundle with current authority.

This is not an authorization to remove a village or a substitute for verifying
external resources. The normal village save/import validators remain required.
"""
from building_creator.application.commands.village import capture,FORMAT
from building_creator.core.values import digest


def compare(environment,city,village_id,blueprints,preset,*,textures=None,lighting=None,ground_snapshot=None,environment_snapshot=None,vegetation_checked=False):
    if not isinstance(preset,dict) or preset.get('format')!=FORMAT or not isinstance(preset.get('payload'),dict):raise ValueError('지원하는 마을 묶음을 명시적으로 선택하세요.')
    payload=preset['payload']
    if digest(payload)!=preset.get('sha256'):raise ValueError('마을 묶음 내용 해시가 다릅니다.')
    current=capture(environment_snapshot if environment_snapshot is not None else ground_snapshot if ground_snapshot is not None else environment,city,village_id,blueprints,preset.get('name'),include_connections=True)
    if lighting is not None:
        from building_creator.application.commands.village_resources import export
        current=export(current,lighting)
    if textures is not None:
        from building_creator.application.commands.village_textures import export
        current=export(current,textures,include_retained=True)
    actual=current['payload'];fields=('environment','city','blueprints');differences=[key for key in fields if payload.get(key)!=actual.get(key)]
    tested=[]
    if textures is not None:
        tested.append('texture_resources')
        if payload.get('texture_resources')!=actual.get('texture_resources'):differences.append('texture_resources')
    if lighting is not None:
        tested.append('resources.lighting')
        if payload.get('resources')!=actual.get('resources'):differences.append('resources.lighting')
    if ground_snapshot is not None:
        from building_creator.application.commands.ground import PORTABLE_LINK_SOURCE
        saved={gid:g for gid,g in payload.get('environment',{}).get('grounds',{}).items() if PORTABLE_LINK_SOURCE in g.get('extensions',{})}
        actual_ground={gid:g for gid,g in actual['environment'].get('grounds',{}).items() if gid in saved}
        if not saved:raise ValueError('선택한 묶음에 명시적인 연결 지면 복사본이 없습니다.')
        tested.append('ground.linked_snapshot')
        if saved!=actual_ground:differences.append('ground.linked_snapshot')
    if vegetation_checked:
        from building_creator.application.commands.vegetation_resources import KEY
        saved={gid:v for gid,v in payload.get('environment',{}).get('vegetation',{}).items() if KEY in v.get('extensions',{})}
        actual_vegetation={gid:v for gid,v in actual['environment'].get('vegetation',{}).items() if gid in saved}
        if not saved:raise ValueError('선택한 묶음에 명시적인 식생 원본 복사본이 없습니다.')
        tested.append('vegetation.static_resources')
        if saved!=actual_vegetation:differences.append('vegetation.static_resources')
    # Serialized resource packages can intentionally rebase source references.
    # They need a separate resource-aware comparison before deletion is allowed.
    resource_keys=sorted(k for k in payload if k not in fields)
    return {'village_id':village_id,'document_fields':list(fields),'different_fields':differences,
            'documents_equal':not differences,'resource_packages':resource_keys,'tested_resources':tested,
            'deletion_authorized':False,'coverage':'AUTHORITY_DOCUMENTS_AND_SELECTED_RESOURCES' if tested else 'AUTHORITY_DOCUMENTS_ONLY'}
