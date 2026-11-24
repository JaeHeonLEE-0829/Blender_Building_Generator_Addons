"""Explicit coastal parameter proposals on the existing Environment authority."""
from building_creator.application.commands.environment import validate_change

FIELDS=('level','beach_width','beach_height','inland_slope','shallow_width','shallow_depth',
        'offshore_width','offshore_depth','wave_amplitude','wave_length','wave_speed')


def edit(environment,coast_id,**changes):
    if coast_id not in environment.data.get('coasts',{}):raise ValueError('편집할 실제 해안을 명시적으로 선택하세요: '+str(coast_id))
    if not changes or set(changes)-set(FIELDS):raise ValueError('명시적인 해안 단면·수위·파도 입력만 편집합니다.')
    return validate_change(environment,environment.edited(lambda d:d['coasts'][coast_id].update(changes)))
