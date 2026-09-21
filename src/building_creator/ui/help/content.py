"""Bilingual, stage-specific help presented at the user's selected detail level."""
from building_creator.ui.localization.strings import tr

HELP = {
    'SETUP': ('Choose a building type and deterministic seed.', '건물 유형과 재현 가능한 시드를 선택하세요.'),
    'SITE': ('Set the footprint width, depth, orientation and setbacks.', '대지 폭, 깊이, 방향과 이격 거리를 설정하세요.'),
    'MASSING': ('Set floor counts, heights, offsets and taper.', '층수, 층 높이, 오프셋과 테이퍼를 설정하세요.'),
    'FACADE': ('Configure facade bays before placing openings.', '개구부 배치 전에 입면 베이를 구성하세요.'),
    'DOORS': ('Entrances reserve facade space and access clearance.', '출입구는 입면 공간과 접근 여유 공간을 확보합니다.'),
    'OPENINGS': ('Adjust window size, frames and mullions.', '창 크기, 프레임과 창살을 조정하세요.'),
    'EXTERIOR': ('Balconies, porches and railings require valid hosts.', '발코니, 포치와 난간에는 유효한 호스트가 필요합니다.'),
    'ROOF': ('Roof geometry provides drainage and fixture context.', '지붕 형상은 배수와 설비 배치의 기준을 제공합니다.'),
    'FIXTURES': ('Fixtures expose anchors, ports and clearances.', '설비는 앵커, 연결 포트와 여유 공간을 제공합니다.'),
    'MEP': ('Routes use ports, pins and clearance obstacles.', '배관 경로는 포트, 경유점과 여유 공간 장애물을 사용합니다.'),
    'MATERIALS': ('Choose surface colors and rendering style.', '표면 색상과 렌더링 스타일을 선택하세요.'),
    'AGING': ('Surface aging is separate from structural destruction.', '표면 노후 효과는 구조 파괴와 별개입니다.'),
    'VEGETATION': ('Plants preserve access and service clearances.', '식재는 접근 및 유지보수 여유 공간을 보존합니다.'),
    'LIGHTING': ('Adjust fixture lighting and window glow.', '설비 조명과 창문 발광을 조정하세요.'),
    'DESTRUCTION': ('Author damage first; build simulation explicitly.', '손상을 먼저 편집하고 시뮬레이션은 명시적으로 생성하세요.'),
    'FINISH': ('Check health and save an editable snapshot before export.', '내보내기 전에 상태를 검사하고 편집 가능한 스냅샷을 저장하세요.'),
}


def stage_help(stage, language='KO', detail='BRIEF', stage_node=None, stage_names=None):
    index = language == 'KO'
    from building_creator.application.services.extensions import localized_document
    pack_help=localized_document('help','org.buildingcreator.help.'+stage.lower()+'.'+detail.lower(),language)
    lines = [pack_help or HELP.get(stage, ('Inspect this stage before applying changes.', '변경 적용 전에 이 단계를 확인하세요.'))[index]]
    if detail == 'DETAILED':
        lines.append(tr('help', language))
        lines.append(('Locked stages preserve committed outputs. Component seed locks preserve random choices.',
                      '잠긴 단계는 확정된 출력을 보존합니다. 구성 요소 시드 잠금은 무작위 선택을 유지합니다.')[index])
        if stage_node is not None:
            names = stage_names or {}
            dependencies = [tr(names.get(key, key), language) for key in stage_node.get('depends_on', [])]
            lines.append(('Depends on: ' if not index else '선행 단계: ') + (', '.join(dependencies) or ('None' if not index else '없음')))
            lines.append(('State: ' if not index else '상태: ') + stage_node['state'])
    return lines
