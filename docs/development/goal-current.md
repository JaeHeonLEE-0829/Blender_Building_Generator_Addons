# 현재 개발 진행도

## 0.9.1 이후 도로·다리 연결 실사용 보정 (미출시, 2026-11-26)

설치본에서 사용자가 직접 도로·다리를 놓으며 보고한 문제를 고쳤다. 버전 표기는 0.9.1 그대로이고 `v0.9.1` 태그는 옮기지 않았다.

- **지형**: 도로 절단점이 float32에서 기존 정점과 겹쳐 넓이 0 삼각형이 생기고, 그 때문에 다리 놓기가 "지면 삼각형이 퇴화·반전" 오류로 막히던 문제. 절단점을 가까운 정점에 용접하고, 넓이 0 면은 지지 판정에서 건너뛴다.
- **다리 착지 높이**: 도로에 닿은 자유 착지 다리의 끝은 도로 옆 흙이 아니라 도로면(보도가 있으면 보도 윗면, 도로 끝에 일직선으로 닿으면 차도면)에서 만난다. 이 경우에 한해 "진입점은 실제 지면 높이" 규칙을 완화했다(사용자 승인).
- **연결점 모듈**: 같은 높이로 만나는 곳에는 원판 광장·연석·문기둥 대신 끝면 사이를 덮는 평평한 받침만 깐다(관통 도로 옆 다리, 다리–다리, 다리 끝에서 시작하는 도로, 도로 끝–다리). 허브 형상 payload의 `ground_id` 키 때문에 허브가 지면으로 읽혀 이후 도로 편집이 접합 높이 오류로 막히던 문제를 고쳤다(`hub_ground_id`).
- **연결점은 둘 이상이 만나는 곳에만**: 서로 다른 도로·다리가 두 갈래 이상 만나지 않으면 연결점을 만들지 않고, 자동 연결점이 두 번째 갈래를 잃으면 지운다(직접 놓은 것은 `standalone`으로 보존). 허브 반경보다 짧은 도로는 양 끝이 모두 갈래로 잡혀 높이 차가 있는 교차로로 오인됐는데, 가까운 끝 하나만 갈래로 센다.
- **식생 높이 잡음**: 붓으로 올린 지형 위에 도로를 놓을 때, float32로는 같은 식물 높이가 배정밀도에서 1 ULP 달라져 "영향 밖 식생이 변경됨"으로 막히던 문제.
- **이미 차 있는 연석**: 도로 옆 클릭 지점에 다른 다리가 이미 내려와 있으면, 축을 따라 10 m 가까이 물러나 둑 아래 낮은 땅에 착지하던 것을 같은 도로를 따라 가장 가까운 빈 연석으로 옮긴다.
- **다리–다리 상판 접합**: 다리 놓기에서 다른 다리의 수평 상판을 클릭하면 그 상판의 가장자리·높이에 맞춰 붙는다. 붙는 쪽 상판 끝은 비스듬히 잘려 가장자리에 밀착하고, 받는 쪽 난간은 그 폭만큼 열린다. 접합 정보는 저장하지 않고 두 기록에서 매번 유도한다(`core/bridges.deck_joint`). 받는 다리가 더 낮으면 진입 경사가 도로에서 내려와 상판 높이로 수평하게 들어간다. 다른 다리가 올라서 있는 다리는 삭제·이동을 거절한다. 다리 중간을 "이미 연결된 지점"으로 보고 교체/갈래 대화상자를 띄우던 동작은 없앴다(그 대화상자가 허공에 외톨이 연결점을 만들었다).
- **차량교 (`VEHICLE`, 기록 버전 1.1.0)**: 보행교처럼 두 점을 찍어 어디든 놓는 차도 다리. 아스팔트 상판·중앙선·선택적 보도, 콘크리트 방호벽 위 난간, 머리 달린 교각, 종단 경사 15% 이내. 도로 끝에서 시작하면 그 도로의 폭·보도를 이어받고 아스팔트 받침으로 잇는다. 도로 옆에 붙으면 보도를 가로지르는 진입 경사를 깐다. 기존 `ROAD`(정렬된 두 도로 끝점 결합)는 그대로이고, 예전 애드온은 차량교가 든 문서를 읽기 전용으로 보존한다.
- **기존 다리의 종류 바꾸기**: 선택한 다리 카드 맨 위의 "이 다리를 차량교로 바꾸기 / 보행교로 바꾸기" 한 번으로, 같은 기록(ID 유지)을 자기 선 위에서 다른 종류로 다시 놓는다(`auto_merge.solve_bridge_conversion`, `building_creator.bridge_convert_kind`). 도로에 붙어 있던 끝은 도로에, 다른 다리 상판에 붙어 있던 끝은 그 상판에 남아야 하며, 그럴 수 없으면 이유를 말하고 거절한다(보행교 상판에 붙은 다리는 받는 다리를 먼저 차량교로 바꾸라고 안내). 다른 다리가 올라선 다리를 바꾸면 올라선 다리도 자기 선 위에서 새 상판 가장자리·높이에 맞춰 같은 변경 안에서 다시 놓는다(`propose(..., companions=...)`); 반대쪽 착지점은 제자리에 둔다. 요청한 폭이 그 자리에 맞지 않으면 보도 없이 → 차도 4 m → 3 m 순으로 줄여 놓고 무엇을 줄였는지 알린다. 도로 끝면에 일직선으로 맞닿은 다리는 그 도로의 폭·보도를 따른다. 결과·거절 사유는 버튼 아래에 남는다.
- **비스듬한 착지의 받침**: 관통 도로 옆 받침은 도로에 직각인 네모 판이 아니라 "도로 가장자리 ↔ 다리 끝면" 사이만 메우는 쐐기다. 네모 판은 비스듬히 온 넓은 다리의 상판까지 덮었고, 상판이 도로에서 내려가는 곳에서는 그 위에 떠 있었다.
- **차량교 종단**: 높이가 다른 두 도로 사이에서 상판이 양 끝보다 높이 솟지 않고 그 사이를 지난다(`THROUGH`). 짧은 다리도 15% 안에서 놓인다.
- **새로 놓을 다리와 선택한 다리의 분리**: `보행교 | 차량교` 선택은 "새로 놓을 다리 종류"로 이름 붙인 별도 상자에 두고 전용 폭 속성(`bridge_draw_*`)을 쓴다. 이전에는 이 선택이 선택한 다리의 폭·보도 값을 바꿔, 보행교 편집이 "보도 폭은 0" 오류로 막히고 [변경 확정]이 비활성화된 채 빠져나올 방법이 보이지 않았다. 보행교 편집 칸에서는 보도 폭을 숨기고 남은 값은 무시한다.
- **연결점이 다시 읽는다**: 도로·다리 커밋 뒤 모든 자동 연결점이 자기가 잇는 갈래를 다시 읽는다(`refresh_hub_ports`). 다시 놓인 다리의 옛 착지점을 계속 덮거나 같은 끝을 두 연결점이 겹쳐 덮지 않도록, 끝점 하나는 가장 가까운 연결점 하나만 맡는다. 차가 다니는 갈래인지는 포트에 기록(`paved`)해, 다리가 바뀌어도 연결점 형상이 연결점 기록 밖에서 달라지지 않는다.
- **이미 차 있는 연석(보강)**: 미끄러질 자리는 가까운 순서로, 발끝 모서리가 실제로 연석에 닿는 첫 자리를 고르고, 한쪽을 옮기다 반대쪽 끝이 도로에서 떨어지면 그 자리는 버린다.
- **다리 끝이 도로 가장자리를 따라 닫힌다 (`core/bridge_road_joints`)**: 관통 도로 옆에 선 자유 착지 다리의 상판 끝은 네모로 물러서지 않고, 도로 가장자리를 따라(도로가 꺾이면 꺾임까지) 비스듬히 잘려 도로 높이로 닿는다. 차량교는 도로 보도를 덮고 차도 가장자리까지 가서 아스팔트가 바로 이어지며, 보도 높이에서 차도로 내려가는 짧은 경사와 상판 아래 석축은 연결점이 만든다(포트 기록 `joint`). 다리 가장자리가 도로 가장자리로 돌아 나가는 모서리는 둥근 포장으로 메우고(보도, 다리·도로 모두 보도가 없으면 아스팔트), 방호벽·난간이 그 곡선을 따라 돌아 도로 가장자리에서 끝기둥으로 끝난다. 접합은 저장하지 않고 다리·도로 기록에서 매번 유도한다. 둥근 모서리의 크기는 같은 연석에 내려선 이웃 다리에 따라 달라지므로 그 이웃도 같은 변경에 포함한다(`signature`). 길 건너편에 내려선 다리는 이웃으로 세지 않는다.
- **도로의 실제 종단**: 교차로를 지나는 도로는 교차부에서 수평으로 깔리므로 노면이 기록된 두 점 사이 직선과 다르다(사용자 장면에서 최대 7 cm, 이 때문에 차량교 상판이 도로 보도 밑에 묻혀 보도가 입구를 가로질러 보였다). 접합 높이와 새 다리의 착지 높이는 실제로 깔린 노면을 따른다(`road_junctions.laid`). 기록상 직선 높이로 저장된 기존 착지는 그대로 인정한다.
- **접합된 상판의 메시**: 단면이 꺾이는 곳(가장자리·연석·도로 꺾임)마다 띠로 나누고, 비틀린 띠는 짧은 대각선으로 두 삼각형으로 자른다. 중앙선·난간·방호벽은 그 면을 그대로 따라가며, 중앙선은 접합부 1 m 앞까지 이어진다. 끝면은 띠마다 따로 세운다(꺾인 끝을 한 다각형으로 닫으면 도로면 높이에 밝은 조각이 생겼고, 비틀린 사각형에서는 중앙선이 면 아래로 묻혔다).
- **생성기 변경 자가 복구**: 애드온을 올린 뒤 예전 생성기로 만든 장면에서 다리를 고치면, 편집 범위 밖 형상이 새 생성기 결과와 달라 편집이 거절됐다. 거절 사유가 전부 "영향 밖의 형상이 변경됩니다"일 때는 장면을 현재 생성기로 한 번 다시 맞춘 뒤 같은 편집을 이어서 적용한다(`live_apply._try_regenerate_stale_scene`).
- **폭을 바꾸면 다리를 다시 놓는다**: 선택한 보행교·차량교의 차도·보도 폭만 바꿔 [교량 바로 적용]하면, 기록된 두 착지점에 그대로 두지 않고 자기 선 위에서 새 폭으로 다시 놓는다(`auto_merge.solve_bridge_resize`, `bridge_editor.refit`). 이전에는 넓어진 네모 끝이 만나는 도로와 겹쳐 "기존 보호 대상과 충돌"로 거절되고 [변경 확정]이 꺼진 채 남았다. 사용자가 건드리지 않은 상판 높이·진입 길이·교각 값은 새 계획을 따르고 직접 바꾼 값은 그대로 둔다. 이 다리에 붙어 있던 다리는 같은 변경에서 함께 다시 놓는다. 요청한 폭이 그 자리에 들어가지 않으면 옆 선으로 비켜 보고(같은 연석의 이웃 다리는 한쪽에만 자리를 남긴다), 그래도 안 되면 요청 폭과 현재 폭 사이에서 들어가는 가장 넓은 폭으로 놓은 뒤 무엇을 바꿨는지 선택한 다리 카드에 남긴다. 적용 뒤 편집 칸은 실제 기록 값으로 다시 읽고, 연결점은 갈래를 다시 읽는다. 함께 고친 것: 도로에 닿았는지 보는 거리가 차도 폭만으로 계산돼, 보도가 있는 넓은 다리가 비스듬히 붙으면 착지 높이가 도로가 아니라 옆 골짜기 바닥으로 잡히던 문제(`road_landing_height`).
- **같은 높이로 만나는 끝들의 일반 접합면 (`generators/connection_hubs._level_joint`)**: 도로 끝·다리 끝이 몇 갈래든, 어떤 각도로든 한 높이에서 만나면 하나의 규칙으로 잇는다. 접합부를 한 바퀴 돌며 각 갈래의 왼쪽 가장자리를 다음 갈래의 오른쪽 가장자리로 이어 가는데, 마주 보면 곧게, 꺾이면 모서리를 둥글게 돈다(바깥 모서리는 가까운 끝면이 허락하는 만큼 크게, 안쪽 모서리는 회전 반경만큼). 차도는 입구에서 입구까지 아스팔트 한 면, 보도가 있으면 꺾임 바깥을 따라 연석 위 보도 띠가 이어지고, 접합부 아래로 땅이 꺼지는 쪽에는 방호벽·난간이 선다. 이전에는 끝면 모서리들의 볼록 껍질을 한 재질로 덮어, 각도를 두고 만나면 뾰족한 아스팔트 조각이 되고 보도가 끊겼다. 끝면들이 서로 겹쳐 외곽선이 나오지 않을 때만 이전 받침으로 남는다.
- **접합부가 도로 끝을 제자리에 앉힌다**: 다른 갈래의 길목까지(또는 그 너머까지) 그려진 도로는 끝면이 그 갈래 앞을 가로막아, 도로 자신의 보도 끝과 다리 끝이 차로 앞에 남고 뚝 끊겨 보였다. 연결점이 갈래를 읽을 때 그런 도로 끝을 자기 선을 따라 필요한 만큼 물려 깨끗한 입구로 만들고(`core/connection_hubs.road_end_setback`, 포트 기록 `trim`), 도로 메시는 그 입구에서 멈춘다(`road_mesh`의 `_trims`). 그 사이는 일반 접합면이 곡선 차도·양쪽 보도·방호벽으로 잇고, 차도 둘이 만나면 중앙선도 곡선으로 이어 간다. 입구가 물러나 생기는 완만한 높이 차(거리의 10% 이내)는 접합면이 경사로 받는다. 갈래의 "안쪽 방향"은 그리기용 방향과 따로 기록한다(`into`): 그리기용 방향은 연결점 중심 위치에 따라 뒤집힐 수 있었다. 도로 기록 자체는 바꾸지 않으므로 다리를 지우면 도로는 원래 끝까지 다시 그려진다. 관통 도로 옆 접합과 도로교가 묶인 도로 끝은 물리지 않는다.
- **연결 규칙 (도시 건설 게임식, 경우별 처리 대신)**: ① 연결은 교차점(연결점)에서만 일어난다. ② 교차점은 자기 자리를 가진다: 각 갈래가 다른 갈래의 길목을 벗어날 때까지 물린 입구들 사이의 땅. ③ 한 도로 위에서 자리가 겹치는 접합부는 하나의 교차점으로 합친다. 도로 끝을 물린 구간에 옆으로 붙어 있던 다리는 같은 교차점의 갈래가 되고(`merged`), 사라진 도로 가장자리에 맞춰 닫히는 대신 네모 입구로 끝난다(`bridge_road_joints.in_junction`); 그 다리의 예전 연결점은 갈래를 잃고 정리된다. 합치면 물릴 길이가 늘 수 있으므로 더 붙을 다리가 없을 때까지 되풀이한다. ④ 갈래는 교차점 경계에서 멈춘다(도로 메시는 입구에서 끝난다). ⑤ 교차점은 입구에서 입구까지 한 면으로 포장한다: 꺾임은 둥글게, 보도는 바깥을 따라, 땅이 꺼지는 쪽은 방호벽. ⑥ 물림은 그 도로의 다음 교차로 5 m 앞까지만. 사용자 장면에서는 도로 C의 끝을 물린 구간에 차량교 두 개의 접합부가 걸쳐 있어 다리 난간 끝과 보도가 차로에 남았는데, 다리 셋과 도로가 한 교차점(갈래 4개)이 됐다.
- **연결 규칙 검토에서 고친 것 (네 관점 검토 + 독립 재현, 8건 확인)**: 보도가 있는 교차점에서 석축이 입구 전체를 보도 높이로 막아 차로를 가로지르는 15 cm 턱이 서던 것(입구에서는 보도 부분만 올린다). 높이를 점 개수로 나눠 보간해, 높이가 다른 입구 사이에서 중앙선이 노면 위로 뜨고 모서리에 수직 단이 생기던 것(지나온 거리로 보간하고, 중앙선은 그 아래 아스팔트 면에서 높이를 읽는다). 연결점이 평소 탐색에서 이미 찾은 옆 다리는 "합쳐진 갈래"로 표시되지 않아 예전 연결점이 계속 붙들던 것. 합쳐 들인 다리의 입구 끝까지 도로를 물리지 않던 것(물릴 길이의 하한을 그 입구 끝으로 올리고, 입구 전체가 물림 한도 안에 들어올 때만 합친다). 같은 끝들을 두 연결점이 나눠 가져 한쪽이 정리되면서 갈래를 데려가던 것(도로를 앉힌 교차점은 자기 끝들을 통째로 가진다). 도로 끝에서 15–30°로 떠나는 다리는 연결점 중심이 물린 입구 쪽으로 끌려가 양 끝을 못 찾던 것(중심은 그린 대로의 도로 끝 기준, 30° 이내는 물리지 않고 끝–끝으로 잇는다). 다리를 지워도 도로가 물린 채 남던 것(삭제 뒤 연결점이 갈래를 다시 읽고, 교차점이 놓아준 옆 다리는 제 연결점을 다시 받는다: `settle_hubs`). 한 면으로 포장할 수 없는 높이 차인데도 도로는 물리고 다리는 합쳐지던 것(물림·합치기는 사본에서 계산해 포장 가능할 때만 채택). 그 밖에 꺾인 도로의 다른 구간 옆 다리를 끌어들이지 않고, 곡선 끝 구간은 물리지 않으며, 한 구간짜리 도로는 양 끝이 절반씩만 물린다.
- **함께 선택한 다리의 종류 바꾸기**: 여러 다리를 선택하고 종류를 바꾸면 선택한 다리를 모두 바꾼다. 다른 다리를 받치는 다리를 먼저, 그 위에 올라선 다리를 다음에, 한 번에 하나씩 적용하고 결과를 카드에 모아 남긴다. 상판에 붙은 다리는 기록된 끝이 상판 가장자리 앞에서 멈춰 있어 "다시 붙일 자리가 없다"로 거절됐는데, 자기 축이 받는 다리 중심선과 만나는 곳을 겨냥해 다시 놓는다. 넓어진 다리가 같은 연석의 이웃과 겹치면 폭 편집과 같이 옆으로 비켜 놓는다.
- **검증(2026-11-26)**: `tools/verify_repo.py --strict` 통과, 단위 시험 205/205 파일 통과(추가: `test_terrain_float32_weld`, `test_bridge_road_landing`, `test_scatter_height_stability`, `test_bridge_deck_joints` 27건, `test_bridge_road_joints` 14건, `test_hub_level_joint` 8건, `test_hub_merged_junction` 2건), `tests/integration/test_guided_hub_ui.py` 5/5, 헤드리스 실제 적용 경로 연결 매트릭스 기존 12/12 + 상판 접합·차량교 7/7 + 종류 변환 4/4(왕복, 비스듬한 다리, 다른 다리가 붙은 다리의 동반 변환) + 예전 생성기 장면의 자가 복구 1/1. 사용자 화면의 Blender에서 "능선 도로 → 다른 다리 상판" 배치와 보행교 → 차량교 변환을 실제 버튼 경로로 확인했고, 경사 도로·꺾인 능선 도로에 비스듬히 붙은 차량교 두 개의 접합부를 화면과 위에서 쏜 광선(상판이 도로 보도보다 1.2 cm 위)으로 확인했다. 폭 편집은 사용자 장면의 짧고 비스듬한 차량교(차도 4 m)에 보도 1 m를 요청해 [교량 바로 적용] 경로로 확인했다(보도 0.75 m로 놓이고 안내가 남음, 연결점 2개 갱신). 단위 시험은 `PYTHONUTF8=1`로 돌린다(없으면 `test_cultivation_use`가 한글 표준입력 해석에서 실패).
- **알려진 한계**: 상판 접합은 받는 다리의 수평 구간에만 되고(진입 경사 구간·30° 미만 접근은 옆 지면에 착지), 수계 위 접합은 코드 경로만 있고 실사용 확인이 없다. 차량교는 평지에서 길이 약 12 m 미만이면 교대 위로 올라설 경사가 안 나와 거절된다. 도로 옆 접합은 다리가 도로와 30° 이상으로 만나고 입구가 도로 끝이나 곡선 구간에 걸치지 않을 때만 되며, 그 밖에는 이전의 쐐기 받침으로 남는다. 비스듬할수록 상판 연장부와 그 아래 석축이 커지고(폭 8 m 다리가 40°로 만나면 한쪽이 약 10 m), 연장부 아래의 지형·식생은 검사하지 않는다. 접합부는 도로 끝만 물린다: 다리 끝이 다른 갈래의 길목에 걸친 경우는 다리 기록을 다시 놓아야 하며 자동으로 자르지 않는다. 합치기는 도로 끝이 낀 접합부에서만 한다(관통 도로 옆 접합끼리 가까운 경우는 이웃 다리의 둥근 모서리만 줄인다). 세 갈래 이상 교차점에는 중앙선을 긋지 않는다. 차도 사이에 보행교가 하나라도 끼면 교차점 전체가 보도 포장이 된다. 물릴 길이는 도로의 그린 끝면을 기준으로 갈래마다 따로 계산하므로, 여러 갈래가 서로의 길목에 걸친 배치에서는 입구가 다른 갈래 앞에 남을 수 있다. 물린 도로 구간의 지형(도로 바닥)은 원래 도로 기록대로 남아, 경사 도로에서는 접합면 안쪽 모서리 근처에 몇 cm 솟을 수 있다. 폭을 넓혀 다시 놓은 끝이 이웃 다리 때문에 도로에서 0.7 m 넘게 물러나면 그 끝은 둥근 접합 대신 이전의 받침으로 남고, 요청 폭이 들어가지 않아 여러 후보를 시험할 때는 계산에 15–25초가 걸린다. 붙은 다리 위에 또 다리가 붙은 3단 이상은 함께 옮기지 않는다. 차량교가 차량교 상판에 붙을 때는 보도 윗면 높이에서 만난다. 지형을 다리에 맞춰 깎는 기능은 없다.

## 0.9.1 Guided Hub·도로/다리 자동 병합·연결점 모듈 (2026-11-25, 정리 2026-11-26)

24개 전문가 패널 대신 큰 그림을 먼저 만들고 뷰포트에서 클릭한 부분만 다듬는 Guided Hub를 기본 화면으로 도입했다(`ui/hub/`, `blender/selection_intent.py`, `operators/viewport_pick.py`, `operators/smart_fix.py`, `ui/gizmos/hud_overlay.py`). 선 미리보기 대신 실제 3D 결과를 바로 반영하고(`blender/live_apply.py`), 클릭으로 놓은 도로·다리의 교차점을 자동으로 합치며(`application/services/auto_merge.py`), 연결부는 `BRIDGEHEAD`·`PLAZA`·`ROUNDABOUT` 3D 연결점 모듈로 잇는다(`core|generators|application/commands|operators/connection_hubs.py`). 도로·다리·연결점 모듈의 1클릭 삭제와 `INFRA_ERASE` 클릭 지우개를 추가했다. 기존 패널은 삭제하지 않고 `CLASSIC` 모드에서 그대로 쓴다. [0.9.1 릴리스 노트](../../release/v0.9.1.md).

- **검증(2026-11-26)**: `tools/verify_repo.py --strict` 통과, 단위 시험 198/198 파일 통과, `tests/integration/test_guided_hub_ui.py` 5/5 통과. 첫 실행에서 실패한 7개 파일은 과거 버전 읽기 호환 시험이 요구하는 `.local/environment-v1/full-goal-20261025/`가 D: 드라이브 손상으로 떨어져 나가 있던 탓이었고, `chkdsk`가 되찾은 폴더를 제자리에 돌려놓은 뒤 모두 통과했다.
- **아직 확인하지 않은 것**: 설치본에서의 실제 UI 조작(특히 도로 놓기 — 구현 중 사용자가 반복해서 실패를 보고함), 건물·부품 카드와 조명·내보내기 카드의 실사용, 0.9.0에서 통과한 나머지 네이티브 통합 시험의 재실행.
- **환경 제약**: D: 드라이브에 불량 블록이 있어 교체 전까지 F400급 대규모 증거 생성과 D: 전체 스캔을 하지 않는다. `active-evidence/compositing-bundle`은 격리 폴더로 읽지도 지우지도 않는다. 사라졌던 Blender 사용자 폴더(`D:/BlenderUserData/Blender`)는 2026-11-26에 `chkdsk` 복구본에서 되돌렸다.

## 0.9.0 통합·최적화·8환경 활성화 완료 (2026-11-24)

미병합 상태였던 `0.8.320`–`0.8.321` 및 분기 16–27 변경을 정식 저장소에 통합하고, B1/B2 결함(`ScaledPreview` `ID user count error` 11→0건, HDR EV float32 허용 오차, SceneLook 1.3–1.7 가드·뷰포트 조명 토글, 도시 편집 범위/프리셋 보안, 도로·지면·수계 버전 보존, `village_textures` 단일 건물 프리셋 `KeyError`)을 모두 수정했다. Core·Generator·Blender 런타임 전 계층의 무손실 성능 최적화(`SpatialIndex`, `FlushValidationContext`, 슬라이스 경계 `_apply_index`, `_MaterialSnapshot`, `foreach_set`)를 적용하고 8개 환경(`RESIDENTIAL`·`VALLEY`·`SEA`·`MOUNTAIN`·`COUNTRYSIDE`·`COMMERCIAL`·`INDUSTRIAL`·`GREEN`)을 개발 플래그 없이 정식 활성화했다.

- **F400 전체 네이티브 조립 최초 완주 및 독립 재열기 통과**: 기존 분기 25에서 4,200초 시간 초과로 중단됐던 동일 고정 입력에서 **733.80초** 만에 전체 조립·검증·저장 완료 (`PLAN` 87.43초, `APPLY` 19,737건 136.4초, `RECONCILE` 11.9초). 문서 해시 `50622a5b10bf2dfd3d67cc643d6fc49f5a795598398c5c61b51b9e0e8556daaa`, 계획 해시 `21408f22dc76f957b276de0e19991ee665d7db661b0db6504448d31c7234f24b`, 부품 26,253개·건물 400채·전선 3,120개·식생 100,000개·담장 지지 최대 오차 0.0052mm. 독립 Blender 재열기(열기 6.93초, 정합성 12.21초) 오류 0건.
- **8개 환경 비합성 렌더 & 477부품 재질 벤치마크**: 8/8 환경 모두 개발 플래그 없이 `ANIME`↔`REALISTIC` 비합성 Eevee 픽셀 차별화 및 Cycles 렌더 통과. F3 477부품 재질 적용 warm 2.52–2.81초(cold 4.26초).
- **자동 시험**: `tools/verify_repo.py --strict` 통과, 단위 시험 `tests/unit/test_*.py` **195/195 파일 통과**, 핵심 Blender 네이티브 통합 시험 및 `test_package` 통과. [0.9.0 릴리스 노트](../../release/v0.9.0.md).

---

**분기 27 인계 — 분기 25가 F400 전체 생성 계획을 기록하고 실제 APPLY에 진입했다.** [계획 영수증](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-ground-native-branch25/attempt-25/prospective-plan.json): 문서 `50622a5b10bf2dfd3d67cc643d6fc49f5a795598398c5c61b51b9e0e8556daaa`, 계획 `21408f22dc76f957b276de0e19991ee665d7db661b0db6504448d31c7234f24b`, 부품 26,253개. 변경 19,737건 중 515건 이상 적용 로그를 확인했다. 계획과 적용 분모는 다르다. 저장·독립 재열기·사후 보존 영수증 전에는 인수하지 않는다. 기존 실행을 다시 시작하지 않는다.

분기 26 — [설계 수정 범위](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/city-design-scope-branch26/result.json) 및 [도시 패널 출력](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/city-design-scope-branch26/panel.json). 후보 `993308cb791f9b413ba0bd9072cb8d9534f086d51d448030fe4ba46abbcdacb9`. ONE/ALL 선택 전에 모든 참조 장면의 마을·배치 수와 마을 미소속 배치를 구분한다. 같은 이름의 독립 설계 제외, 같은 ID를 가진 복제 장면 구분. 대화 중 수량이 같아도 소속이 바뀌면 차단하며 원래 분리/공유 경로를 유지한다. CityDocument와 레이아웃 호출 기록기로 확인, 설치 UI 미검증.

분기 27 — [수위 변경 미리보기](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/water-level-impact-branch27/result.json). 후보 `995a7302837df1eb376faae7fd76893ad5b3c398822fb239a6c62b696b71f4c5`. 편집 전/요청 월드 수위와 인접 잠금 연결점 ID·유지 수위를 기존 보고에 추가했다. 프레임 높이 11.25m의 고정 표본에서 16.25→16.75m 요청, 인접 잠금점 15.25m 유지, 역경사·잠금 대상 차단과 원문 보존 확인. 다른 마을 간 수계 연결 기능이나 실제 UI 통과가 아니다. 다음은 분기 25 기존 영수증을 확인하고 사설 UI에서 두 후보의 확인·취소·저장 경로를 검증하는 것. 최종 인수 0/5 완료·5/5 잔여(0%·100%), 규모별 구성 3/4 완료·1/4 잔여(75%·25%).

**최신 분기 25 상태 — 조건부 인계가 실제 실행으로 전환됐다.** 분기 20은 1,200초 한도로 종료됐고 마지막 APPLY 로그는 8,226/19,737이다(마지막 관측치, 완료 수량 아님). [종료](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-native-branch20/terminal.json) 및 전후 보존 기록 파일의 동일 SHA256 `b51b8500c05b31a5178a8c5a7c12bfceb8be058a52e44d6e031dbfddc227192d` 확인. 완성 저장본·재열기 없음. [분기 25 인계 승인](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-ground-native-branch25/admitted.json) 후 사설 작업자가 단일 잠금을 획득했고 프로세스 영수증이 생성됐다. 다음 행동은 **기존 분기 25 결과** 확인이며 다시 실행하는 것이 아니다. 저장본·독립 물리 집계·보존 인수 이전에는 F400을 완료로 올리지 않는다. 최종 인수 0/5 완료·5/5 잔여, 규모별 구성 3/4 완료·1/4 잔여.

**분기 25 인계 — 분기 20은 F400 계획 생성·PRECOMMIT·SNAPSHOT을 지나 실제 APPLY에 도달했다.** 변경 19,737건 중 3,531건 적용까지 관찰했다. 이는 장면 저장·재열기 인수가 아니다. 분기 20의 제한은 변경하지 않았다. [조건부 인계](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-ground-native-branch25/handoff-start.json)가 기존 `terminal.json`을 최대 420초 기다린다. 저장 전 timeout + before/after 동일 + 새 소스 증거 일치일 때만 [새 작업자](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-ground-native-branch25/prepared.json)를 1회 허용한다. 그 외에는 중단한다. 분기 25의 후보 SHA256 `1a5060638cf9b332a25d1bd7163d35831278340a613e08e119d0d1472e64e3e9`, writer 4200초·reader 1800초는 안전 종료 한도이지 성능 목표가 아니다. 재개 시 두 폴더의 기존 결과를 먼저 확인하며 중복 실행하지 않는다. MCP로 확인한 사용자 Blender는 미저장 변경이 있는 경로 없는 문서와 설치 .319였고, 읽기 전용 상태 조회 외 조작하지 않았다.

분기 24: [F400 고정 타일·정밀 높이 대조](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/height-cell-query-branch24/result.json). 동일 타일의 조회 셀에서 기존 부동소수점 무게중심 계산으로 도달할 수 없는 삼각형만 제외한다. 타일 (-30,-30), 대지 1·도로 2·식생 53개에서 기존/후보 메시 및 식생 동일, 정밀 함수 호출 35,066→4,830. 별도 높이/오류 비교 1,261/1,261·기존 시험 6/6. 전체 시간/품질/설치 UI 통과가 아니다.

분기 23: [보호 지형·식생 생성 대조](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/scatter-tile-reuse-branch23/result.json). 후보 `0ff88ea47430895c77a839df4e861deb57348f3949f2dd664c103a55e43b2d82`에서 새로 생성한 동일 타일 메시만 식생 높이 샘플러에 전달한다. 고정 표본의 cold 및 지형 편집 시 `tile_mesh` 8→4, 식생만 변경 4→4, warm 0→0, 계획·부품 해시 동일. 기존 시험 6/6, 높이 5개 비트 동일. 전체 인수 0/5 완료·5/5 잔여(0%·100%), 규모별 구성 3/4 완료·1/4 잔여(75%·25%).

**분기 22 인계 — F400의 기존 분기 20 작업자가 결합 트랜잭션에 진입했다.** 세 입력 인증, 분기 19 결합 문서 해시 일치, `commit BEFORE`와 `prepare_environment` 작업 스레드를 확인했다. 저장·독립 재열기·원본 전후 보존의 최종 판정은 아직 없다. 같은 조립을 시작하지 말고 `f400-native-branch20`의 기존 결과를 읽는다.

분기 21: [S1-L028 연결 영향 표시](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/village-connection-impact-branch21/result.json). 사설 후보 `67727b92bb7179abef4977cb3d2d946b8143f212fd6e5f24960a945439a7f055`의 MOVE/DELETE 대화상자에서 연결 도로·양 끝점·상대 마을을 표시한다. 미지원 연결은 도로로 표시하거나 해제를 제안하지 않는다. 두 마을 실제 문서와 레이아웃 호출 기록기로 양쪽 선택·무관 마을·불명 연결·원본 보존 및 명령 차단을 확인했다. 실제 설치 UI·수계 연결 완성은 아니다. 다음 설치 가능 시 실제 대화상자에서 검증한다.

분기 22: [횡단보도 공동 편집 회귀 17/17](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/crossing-coedit-contract-branch22/result.json). 분기 17의 이전 문구 기준 실패는 보존하고 별도 시험본 `4ca599500c9a73857c918976856d5b3fc6a457b7b5a9edb781b70fb2ea91238d`에서 양쪽 횡단보도 ID·부모 ID·거부 사유·변경 전 기록과 두 문서 불변을 검사했다. 차단 보고에서 대상 하나를 빼면 실패함을 확인했다. 기존 후보·작업 트리 시험 파일·설치본 변경 없음. 최종 인수 0/5 완료·5/5 잔여(0%·100%), 규모별 구성 3/4 완료·1/4 잔여(75%·25%).

**분기 20 인계 — F400 네이티브 후보 작업자를 1회 시작했다.** 분기 15의 .319 작업자는 시설·담장·식생 입력을 인증했으나 결합 환경 문서 검증 중 1200초 제한으로 종료했다. 저장본·재열기 없음. [종료 영수증](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-combined-branch15/terminal.json), `before.json`과 `after.json`의 파일 해시까지 일치한다. 같은 실행은 반복하지 않는다. 분기 19 새 런타임에서 [기존 전선 시험 분리 실행 11/11](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/wire-clearance-branch19/isolated-pair-check/isolated-suite.log) 및 [F400 전체 결합 문서](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/wire-clearance-branch19/combined-document/full-document.json)가 통과했고 분기 18과 같은 `50622a5b10bf2dfd3d67cc643d6fc49f5a795598398c5c61b51b9e0e8556daaa`이다. 분기 20은 [새 사설 실행기 해시](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-native-branch20/prepared.json)·단일 잠금·별도 기준 사본을 사용하며, 입력을 만든 .318/.319와 관측하는 미설치 후보 `32fd606962e87357cf49b6156f067b57e558368751d53d5f4bcc59070359e922`를 분리했다. `f400-native-branch20/terminal.json`, `after.json`, `attempt-20/native-result.json`, `reader/reopen-result.json`, `reader/render-result.json` 순으로 **기존 결과부터 확인**한다. 문서 통과는 네이티브 저장·재열기·성능 통과가 아니다. 최종 인수 0/5 완료·5/5 잔여(0%·100%), 규모별 구성 3/4 완료·1/4 잔여(75%·25%).

**분기 19 — 전선 통과 여유 후보.** 분기 15 스택의 `validate_world_curves`에 대응해 큰 곡선 집합의 수평 범위로 비교 후보를 줄이고 원래 순서에서 같은 3D 거리·접속점 검사를 수행한다. 후보 `32fd606962e87357cf49b6156f067b57e558368751d53d5f4bcc59070359e922`. [대조 8/8](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/wire-clearance-branch19/isolated-pair-check/result.json): 64개 원거리 곡선의 상자 거리 호출 2016→0, 임계값 위·아래 및 최초 충돌 ID 일치. 최초 시험 묶음은 90초 제한으로 영수증 없이 종료되어 통과가 아니다. 같은 실행을 반복하지 않는다. 최신 후보 전체 문서 결과는 `wire-clearance-branch19/combined-document`에서 확인한다.

**분기 18 — F400 결합 환경 문서 전체 검증 통과(Blender 조립 아님).** [집중 시험 17/17과 첫 충돌 ID](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fence-validate-branch18/focused.json) · [결합 문서](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fence-validate-branch18/full-document.json). 런타임 `a9fe358ec89d83650a4a1aa644795a188d6d020f3007fec6397c061bebed0fe9`는 담장 검증 한 번 동안 같은 프레임의 지지 범위·대지·통로·식생 투영을 재사용한다. 고정 원본과 세 체크포인트에서 만든 편집 가능 `EnvironmentDocument` SHA256 `50622a5b10bf2dfd3d67cc643d6fc49f5a795598398c5c61b51b9e0e8556daaa`. 필지·대지 각 400, 시설 860, 담장 400, 전선 구간 780, 식생 100000. 이전 작성 데이터 수량과 달리 전체 문서 검증까지 완료했으나 네이티브 실체·UI·실측 시간은 미검증이다.

**분기 17 — 횡단보도 검증.** 후보 `cbccb94b1467f9262c22223c35b4e05c35ae21b9ce5105408985acec190fb264`: [집중 시험 16/17, 비교 3/3](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/crossing-geometry-branch17-followup/focused.json). 1차 실패 영수증 보존. 누락 시험 도우미를 명시한 후, 부모 후보에서도 동일한 `명시적 재연결` 대 `명시적 공동 편집` 문구 불일치를 관찰했다. 해당 시험을 통과 처리하지 않는다. 240초 전체 문서 제한으로 이 해시에는 결과 없음. 후속 분기 18의 증거를 소급하지 않는다. 분기 15는 재실행하지 않고 기존 종료·보존·저장·재열기 영수증만 확인한다. 최종 인수 0/5 완료·5/5 잔여(0%·100%), 규모별 구성 3/4 완료·1/4 잔여(75%·25%).

**분기 16 — F400 필지 검사 후보, 설치·성능 인수 아님.** 분기 15의 실제 스택에서 필지와 도로의 교차 면적 검사를 관찰했다. 별도 .321 파생 런타임 `6aeedbbf7466b16c3a75d5174a4c41e505adf77373ef57941775d071626984cb`의 Core 필지 검사만 변경했다. 한 번의 검사 안에서 세계 좌표 도형과 지면 루트를 재사용하고, 경계 상자가 엄격히 떨어진 쌍만 정밀 검사에서 제외한다. [기존 시험 7/7 및 판정 대조 7/7](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/parcel-broadphase-branch16/result.json). [실제 고정 입력의 필지 검사](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/parcel-broadphase-branch16/fixture-result.json): 필지 400·대지 400·도로 21, 정밀 면적 호출 800회, 원문과 문서 해시 보존. 결합 성공이나 속도 배율·정식 시간 통과는 입증하지 않는다. 재결합 전 전체 환경 유효성·후속 설치/UI 검증 필요.

**분기 15 — F400 사설 작업자 실행 중에 작성한 체크포인트.** [하네스](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-combined-branch15/protocol.txt) · [입력 해시](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-combined-branch15/before.json). `worker.py` SHA256 `1acc16ced0e7b091f03e30f1d7e2bf93f789020e7739535fcea786ef71b0b0c9`. .319 설치 트리 읽기 전용, 공용 잠금 1회, 기준 파일 복사본. 시설·담장 인증 로그를 확인했다. 이후 **재실행하지 말고** 같은 증거 폴더의 `terminal.json`, `after.json`, `attempt-15/native-result.json`, `reader/reopen-result.json` 및 `reader/render-result.json`을 먼저 확인한다. 제한은 writer 1200초, reader 900초. 성공 시 저장 해시·물리 집계·보존을 대조하고 실패 시 마지막 스택과 영수증에서 다음 원인을 선택한다. 최종 인수 0/5 완료·5/5 잔여(0%·100%), 규모별 구성 3/4 완료·1/4 잔여(75%·25%).

**분기 14 인계 — F400은 작성 데이터를 다시 생성할 필요가 없지만 실제 결합 장면은 아직 없다.** [체크포인트 대조](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/f400-checkpoint-branch14/audit.json), 검사 소스 `194c14e0ef0c5ccb8db6cb1405db966b3143d391e240e86a0fb9a85625f1b669`. .319 시도의 `.blend`는 기준 파일과 같은 SHA256 `d40d58d94e502ac1a4c79cf6d12547e574a9d8699a0bc5fc365908bab0e97f6c`다. 별도 JSON 3개의 입력 키와 payload digest를 원래 정규화 함수로 검증했다. 담장 400·시설 860·전선 span 780·식생 동결 점 100,000은 작성 데이터 수량이지 재열린 실제 오브젝트 집계가 아니다. 다음은 고정 입력 복사본에서 기존 `combined transaction` 내부를 단계별 계측·보존하는 새 실행기로 결합 후 저장하고 독립 재열기로 실체를 검사하는 것. 이전 실행기 단순 재시작 금지. 분기 13 기각 유지. 최종 인수 0/5 완료·5/5 잔여(0%·100%), 규모별 구성 3/4 완료·1/4 잔여(75%·25%).

**분기 13 인계 — 복사한 루트에서 미사용 Render Layers의 장면 참조만 끊는 방식은 기각한다.** [사전 하네스](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/preview-scene-reference-branch13/protocol.txt) · [판정·소스 해시](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/preview-scene-reference-branch13/verdict.json). 독립 시험 런타임 SHA256 `963c96a13e143114d6bcce4f5f28c90906c48053b29d60c1163336fd2b3a47af`. 같은 48→24 표본에서 쓰기 오류 11→11, 호출 밖 0, 별도 프로세스 읽기 0. 도달 그래프의 직접 장면 참조는 1→0이지만 파일 목록에는 원래 장면·World·그룹이 그대로 남고 복사 루트만 추가됐다. 예상 그래프 대비 차이 0(그룹 2·노드 31·링크 30·내장 이미지 5), RGBA16 디코딩 픽셀 동일. 원본 그래프·관측 ID 및 users, 설치 .319·동결 .320/.321·캡처 영수증·실제 사용자 quit.blend 해시 보존. 제품 반영·동일 조건 재시험 금지. 장면이 파일에 남는 경로·오류 원인은 미확정이다. 다음 독립 작업은 S1-L264 F400의 기존 부분 표본과 계약 입력을 대조해 누락된 실제 구성을 완성하는 것. .320 설치 UI, .321 EV +0.75 실제 조작·저장·재열기, 정식 성능·복구·공존·배포 인수도 미완료. 최종 인수 0/5 완료·5/5 잔여(0%·100%), 규모별 구성 3/4 완료·1/4 잔여(75%·25%).

**분기 12 인계 — 명시적 ID 쓰기 방식은 채택하지 않는다.** 동일 표본에서 전달 ID를 루트 1개에서 8개(트리 2·이미지 5·장면 1)로 바꿔도 `ID user count error`는 쓰기 11→11, 읽기 0→0이다. [대조 결과](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320-repair1/private-native-1/snapshot-explicit/baseline-comparison.json): 두 라이브러리 모두 이미지 5·그룹 3·장면 1·World 1로 목록이 같고, 재열기 참조와 24×24 RGBA16 픽셀도 동일하다. 제품·설치·기존 증거에 변경 없음. 다음 구현 후보는 원본을 건드리지 않고 작업용 그래프에서만 미사용 Render Layers의 장면 역참조를 제거하는 방법이다. 연결된 입력·불명 노드는 임의로 삭제하지 말고, 동일 출력과 원본 users 보존을 확인하기 전에는 배포하지 않는다. 같은 ID 목록 시험은 재실행하지 않는다. 최종 인수 0/5, 규모별 구성 3/4.

분기 12 — `private-native-1/snapshot-explicit`에서 분기 11 실행기를 복제하고 제품 `ScaledPreview`의 write 호출만 가로채 루트·중첩 그룹·이미지·직접 참조 장면을 명시적으로 전달한다. 이전 저장본/PNG 해시 대조, 같은 제품 작업자 1회·별도 읽기 1회, 각 120초. 쓰기 오류·소스 보존·재열기 의존성·PNG 픽셀·라이브러리 목록의 추가/누락을 기록한다. 오류가 남거나 불필요한 데이터가 늘면 이 방법을 제품에 채택하지 않는다. 기존 실행·영수증·설치본은 보존한다.

**분기 11 인계:** .320 고정 표본의 제품 미리보기 결과(48→24픽셀)와 임시 `.blend`를 보존했다. [새 Blender에서 작업자 방식으로 재열기](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320-repair1/private-native-1/snapshot-reopen/comparison.json): 노드 그룹 2·노드 31·링크 30·내장 EXR 5개 바이트 해시·직접 참조 장면 1개의 검사 항목 차이 0. 쓰기 로그 11건·읽기 로그 0건의 `ID user count error`. 이 표본에서 참조 결손은 발견되지 않았지만 오류 원인은 미해결이다. 실제 설치본·후보·원본 캡처 영수증·사용자 복구 SHA 보존. 다음은 동일 저장본을 대조 기준으로 명시적으로 의존 ID를 넘기는 쓰기 방식과 경고·의존성·출력 픽셀을 한 번 비교하는 것. 기준 완화나 사용자 장면 전체 저장으로 대체하지 않는다. 제품·설치 변경 없음. 전체 인수 0/5, 규모별 구성 3/4.

분기 11 사전 검사: 첫 실행은 복구 파일 해시 불일치로 Blender 시작 전에 중단. 설치·후보·캡처 해시는 일치했고 경로 기반 재조회에서 실제 사용자 복구 파일은 기존 SHA와 같았다. 실행기에서 알려진 사용자 프로필의 정확한 복구 파일을 필수 경로로 고정한다. 없거나 기존 SHA와 다르면 다시 중단하며 복구 파일을 생성·복원하지 않는다.

분기 11 — `grouped-village-compositor-0320-repair1/private-native-1/snapshot-reopen`에서 기존 합성 시험 표본 하나로 제품 `ScaledPreview`를 1회 생성한다. 쓰기 전 노드·링크·중첩 그룹·이미지(포장 바이트)·명시적 장면 참조를 기록하고 제품 작업자의 실제 frame.blend와 manifest를 보존한다. 별도 factory 프로세스에서 동일한 append 경로로 루트 하나만 열어 항목별로 대조한다. 전체 UI/시험 반복·사용자 설치 변경 없음. 공유 자원 1회, 프로세스별 120초, 차이/실패는 그대로 보존한다.

**분기 10 인계:** .320 수정 후보의 [격리 Blender 9/9](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320-repair1/private-native-1/native.json)와 187개 모듈 재로드는 통과했다. [설치본·후보·복구 파일](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320-repair1/private-native-1/host.json) 전후 동일. [단일 미리보기 계측](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320-repair1/private-native-1/id-probe/measure.json)에서 `ScaledPreview`의 `bpy.data.libraries.write(...,{tree},...)` 4회 각각 호출 내부에만 `ID user count error` 11개씩, 밖에는 0개였다. 관측한 원래 장면·이미지·노드 그룹의 포인터 및 users 변화는 0개였다. 저장된 복사본의 의존 관계 전체 또는 저장/재열기 보존을 입증하지 않는다. 다음은 별도 최소 표본에서 preview 스냅샷의 실제 필요한 ID 의존성과 재열기 후 참조를 대조하고 안전한 직렬화 방법을 선택하는 것. 기존 9개 시험을 그대로 반복하지 않는다. 실제 설치는 .319, .320 설치 UI 및 .321 EV+0.75 저장/재열기 미실행. 최종 인수 0/5, 규모별 구성 3/4.

분기 9 결과: 격리 후보 187개 모듈 재로드, 9/9 통과. 단 `process.log`에서 합성 장면·이미지·노드 그룹의 `ID user count error` 44건을 관찰했다. 분기 10은 `private-native-1/id-probe`에서 미리보기 시험 1건만 계측한다. 제품 소스 변경 없이 `ScaledPreview`가 호출하는 `libraries.write` 전후 로그 경계 및 원래 장면·이미지·노드 그룹의 포인터·users를 비교한다. 자원 잠금 1회·시간 제한 후 종료하고, 원인 구분 없이 제품 결함 또는 무해하다고 단정하지 않는다.

분기 9 — 사용자 Blender PID 4764가 계속 실행 중이라 실제 설치는 시도하지 않는다. `grouped-village-compositor-0320-repair1/private-native-1`에서 설치용 `native.py`의 입력 경로만 별도 후보로 지정한다. 동결 소스의 재등록·로드 출처와 변경된 9개 Blender 통합 시험을 격리 factory 프로세스에서 1회 실행한다. 잠금 1회·420초 제한, 전후 .319 설치 트리·복구 파일·후보 해시 대조. 이 결과는 설치본·UI 인수가 아니며 실패 시 같은 실행을 반복하지 않는다.

**분기 8 인계:** Blender 5.2.4 독립 프로세스에서 .321 repair3의 [Eevee 픽셀 검증](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/hdr-response-0321-repair3/proof/attempt1/native/result.json) 통과. 기존 EV+1과 가림을 추가한 EV−0.5 각각에서 노출·중립 출력의 최대 RGB/알파 오차는 모두 0이었다. 두 사례에서 정리 후 Blender ID 목록과 원본 서명이 일치했고, [호스트 결과](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/hdr-response-0321-repair3/proof/attempt1/host-result.json)에서 후보와 전역 복구 파일 보존을 확인했다. 이전 .321 실패 기록은 그대로 유지한다. 설치본은 .319이고 사용자 장면·설치는 변경하지 않았다. 다음은 .320 설치 가능 시 동일 후보의 네이티브 및 실제 UI 검증, 이어서 .321 설치 UI에서 EV+0.75 조작·저장·재열기. 이번 결과는 Cycles·일반 BSDF·B2 전체 또는 정식 성능 인수가 아니다. 최종 인수 0/5, 규모별 구성 3/4.

분기 7 결과: 수정 후보 `b248a6ae6f16554b91a8662f11557cfa3f76289fc4367979ae1a5b8f2acf5656`에서 17/17 통과. 분기 8: `repair3/proof`에서 기존 `native_acceptance.py`를 변경 없이 사용하여 독립 factory Blender·사설 설정·장면 복사본의 Eevee 픽셀을 1회 검사한다. 실행기만 자원 점유 1회 시도, 자식 프로세스 300초 한도로 제한한다. 기존 사용자 프로세스에 연결하지 않고 설치·UI·F400도 건드리지 않는다. RGB 1e-6, 알파 0 기준은 변경하지 않고 실패 위치·입력·보존 영수증을 남긴다.

분기 7 — `hdr-response-0321-repair3`에 분리. `generators/compositing.py`에서 기존 포트 순서를 유지하며 요구된 측정 RGBA 포트를 선언한다. `core/scene_look.py`에서 병합 중 새 버전이 먼저 덮인 값 대신 병합 시작 시의 소유 문서 버전으로 과거 필드를 판별한다. 다른 역할의 동명 필드·사용자 확장은 보존한다. 포트 실제 연결 및 사전 키 순서에 대한 회귀를 추가하고 해시 동결 후 영향 시험 1회(120초 한도). PID 4764 사용자 Blender 및 설치본은 건드리지 않는다.

**최근 인계:** 설치본 .319 유지. .320 수정본의 [단위 16/16](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320-repair1/pure.json)과 [독립 F25](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/village-managed-reuse-0320/proof/run-c482820d8500c212f15fb3f9edef01e095133876283a2d4207c3b367ada07769/result.json)는 통과, 실제 설치·UI는 미실행. .321 분기 6은 [14/16](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/hdr-response-0321-repair2/pure.json)이며 실제 .224 ZIP의 이전 판독기 시험이 통과했다. 두 차단점은 측정 EV에서도 그래프 인터페이스가 `EXPOSED_FULL`을 누락하는 것과, 일반 입력으로 복귀할 때 문서 병합이 표준 노출 메타데이터를 알 수 없는 필드로 취급하는 것이다. 다음 수정 위치는 `generators/compositing.py`의 인터페이스 구성 및 `core/scene_look.py`의 역할별 선언 필드다. 실제 사용자 확장 필드는 보존해야 한다. 변경 없이 반복하거나 .321을 배포하지 않는다. 전체 인수 0/5, 규모 표본 구성 3/4.

분기 5 결과는 13/16. 두 오류는 새 `EXPOSED_FULL` 입력을 전용 검증 뒤 일반 역할 검사에서 거부한 제품 결함이고, 하나는 격리 시험 폴더에 실제 .224 ZIP이 없는 준비 오류다. 분기 6은 `hdr-response-0321-repair2/candidate/src/building_creator/core/compositing.py`에서 1.6 전용 역할만 허용한다(구버전·임의 역할·입력 출처 검사는 그대로 유지). .320 수정본에서 다시 동결하고 원본과 해시가 같은 .224 ZIP을 시험용 복사본으로 제공한다. 소스가 바뀐 후보의 합성 영향 시험을 1회 실행하고 결과와 무관하게 이 묶음을 종료한다.

분기 3 통과: F25 독립 가져오기 두 프로세스(각 25채), 서로 다른 ID, 동일한 물리 배치와 캐시 비사용 기준 계획. 세 키트 148,030바이트 저장 후 새 프로세스에서 3/3 디스크 적중. 이동·회전 UI 및 정식 성능은 별도다. 분기 4는 설치 직전 실행 중인 Blender PID 4764를 감지해 중단했다. .319 유지, 설치·리로드·native 시험 없음, 전역 복구 SHA 보존. 사용자 세션에 연결하거나 종료하지 않으며 자동 폴링하지 않는다.

분기 5: 설치와 독립적으로 `hdr-response-0321-repair1`에 원래 .321 변경 13개의 이전/이후 바이트를 대조하여 수정 .320 위에 다시 적용한다. 원래 .321과 새 후보의 차이가 `application/commands/village.py` 하나뿐인지 대조한다. 비공개 후보의 변경 경로 단위 시험만 한 번 실행하고, 설치·GPU 렌더·UI는 보류한다.

**분기 4 (조건부 설치 및 실제 모듈 검증):** 수정 후보의 509파일 해시 `c482820d8500c212f15fb3f9edef01e095133876283a2d4207c3b367ada07769`에서 변경 시험 16/16 통과. F25 두 프로세스의 최종 영수증까지 통과할 때만 `repair1/batch.py publish`로 원본 .319 작업본·설치본·ZIP 동등성과 변경 전 바이트를 대조해 배포한다. Blender가 열려 있거나 자원 잠금 불가 시 중단한다. 성공 시 이전 `native.py`를 수정 후보 옆에 그대로 복사해 별도 factory 프로세스로 리로드와 변경 경로 9개를 한 번 검사한다. 사용자 장면을 열지 않고 전역 복구 파일 해시를 대조한다. 실패하면 UI로 넘어가지 않는다.

## 2026-11-20 분기 3 — 수정 후보 동결과 F25 독립 증거

`grouped-village-compositor-0320-repair1`에서 원래 `batch.py`를 재사용하고 수정 부모·파일 해시를 대조한 새 `frozen.json`을 만든다. 배포 가드가 같은 해시의 변경 시험 16개 전체를 요구하므로 그 묶음만 1회 실행한다. 성공하면 원래 `accept.py`로 기존 F25 표본을 cold/fresh 별도 프로세스에서 각 1회 가져와 ID 독립성·캐시·계획 등가성을 대조한다. 이는 UI 시간 시험이 아니다. 실패 시 해당 단계에서 종료하고 이전 영수증을 보존한다. 이 분기에서는 사용자 설치·복구 파일·F400을 건드리지 않는다.

## 2026-11-20 재개 — 0.8.320 영향 시험

**인계:** 수정 후보에서 직전 오류 **6/6 통과**(6.761초). 원본 스냅샷 대비 바뀐 파일은 `application/commands/village.py` 하나이며 실행 모듈이 수정 후보에서 로드됐음을 확인했다. [수정본·출처별 결과](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320-repair1/result.json). 기존 후보의 10개 성공은 수정본에서 재실행한 것으로 합산하지 않는다. 설치·Blender UI·F400은 실행하지 않았다. 다음은 원래 실패 영수증을 보존한 채 수정 후보를 새 해시로 동결하고, 그 해시로 F25 독립 가져오기 및 배포 선행 조건을 확인하는 일이다. 321도 수정 부모 기준 재결합이 필요하다. 기존 `run.py`를 단순 재실행하지 않는다.

분기 1 결과: 원래 후보 16개 중 10개 통과·6개 오류(7.155초); 모두 `application/commands/village.py:569`에서 `ground_resources` 이름을 찾지 못했다. [원본 결과](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320/pure.json). 자원 잠금 해제 확인. 원래 후보의 검증은 여기서 종료한다.

분기 2: `grouped-village-compositor-0320-repair1/snapshot`에 별도 복사본을 만들어 `_merge_documents`에 지면 자원 모듈의 지역 import를 추가한다. 호출자 `merge`의 지역 import는 이 함수에 보이지 않는다. 원본과 분리한 수정본에서 직전 오류 6개만 1회(120초 한도) 확인하고 종료한다. 이 시험만으로 설치·배포하지 않는다.

분기 1: `grouped-village-compositor-0320/snapshot`의 마을·시설 삭제·계획 ID·합성 변경 묶음. `batch.py focus`가 319 기준 ZIP과 후보 해시, 시험 출처를 대조한 뒤 변경 단위 시험 16개만 수행한다. 대기 PID가 종료되었고 F400의 마지막 로그는 `combined transaction`이며 해당 시도에는 완성 저장본이 없다. F400을 재실행하거나 321을 먼저 설치하지 않는다. 공유 자원 1회 획득 시도, 시험 1회(120초 한도), 실패 시 원인 기록 후 종료. 기존 증거·사용자 설치·장면은 덮어쓰지 않는다. 최종 인수 0/5, 규모별 표본 구성 3/4(성능 인수 아님).

**배경 노출과 VFX 공존 검증을 묶은 0.8.321 후보를 준비했다.** Eevee 단일 프레임에서 사용자가 선택한 배경 EV를 추가 1회 렌더하고, 같은 EV에서 그 결과를 사용할 수 있다. 현재 지원 대상은 발광 배경 재질과 World이며, 다른 설정에는 기존 분리 합성 경로를 사용한다. 이전 EV+1 최대 RGB 오차 0.007728은 남아 있다. 기존 표본과 가림을 추가한 EV–0.5 표본, 설치본의 실제 EV+0.75 조작·저장·재열기를 0.8.320 뒤에 직렬 배치했다. 현재 설치본은 0.8.319이며 새 후보의 픽셀·UI 통과는 대기 중이다. [후보·검증 범위·원본 증거](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/hdr-response-0321/current-validation.json)


**0.8.320 후보에서 네 작업을 한 배포로 묶었다.** F25 마을의 전체 블록아웃과 독립 가져오기 캐시, 마을 삭제 시 소속 시설 및 사용자 자원 보호, 계획 부품 ID 조회, 최종 합성의 발광 판별과 회화 미리보기 해상도를 함께 변경했다. 통합 후보는 509개 런타임 파일이며 현재 설치본은 0.8.319다. F25 전용 후보는 실행 전에 이 묶음에 포함했다. 기존 F400 실행은 400개 대지와 800개 출입구를 보호한 식생 100,000개를 구성한 뒤 Blender 결합 트랜잭션에 진입했다. F400 저장·재열기, 0.8.320 설치·UI·렌더 결과는 대기 중이다. [실행 순서와 소스별 증거](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/grouped-village-compositor-0320/current-validation.json)


F25 마을 가져오기에서 건물 윤곽과 전체 지형·도로·시설의 첫 표시를 구분하고, 서로 다른 마을의 건물 ID를 유지하면서 세 건축 키트의 계산을 재사용하도록 0.8.320 후보를 묶었다. 실행 중인 0.8.319는 F400의 환경 문서와 계획 9,073개 부품을 다시 대조하고 기존 시설·담장에 이어 식생을 구성 중이다. 0.8.320의 실측·설치·UI 결과는 직렬 실행 뒤 기록한다. [통합 후보와 이어서 실행할 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/integrated-village-0320/continuation.json)

**현재 설치본은 0.8.319다.** 마을 좌표·지면 문서 버전, 교대·수계 충돌, 시설 검증의 반복 계산, 합성 캡처·실패 복구, 조명 프리셋의 장면 참조 분리를 한 번에 반영했다. 작업본·설치본·ZIP 503개 파일의 바이트와 실제 설치 경로에서 리로드한 185개 모듈을 확인했다. 첫 후보의 순수 시험 69/72와 수정판의 영향 범위 18/18을 구분한다. 실제 Blender에서는 투명 합성 패스, 조명 브라우저 저장·적용 및 지형 적용 마을의 이동·취소·확정이 통과했다. 교대 시험의 자원 목록 분류와 합성 실패 주입용 EXR의 압축 형식은 시험 도구 수정 후 두 사례만 재검증한다. [0.8.319 변경·증거](../../release/v0.8.319.md) · [설치본 네이티브 결과](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/integrated-0319-repair/run-6e5def9563cb/native/native.json) · [묶음 실행 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/integrated-0319-repair/run-6e5def9563cb)

시설을 갖춘 F25를 저장해 다른 위치와 회전으로 처음 가져온 시험에서 25채의 실제 미리보기 600개 선분 끝점은 세계 좌표와 최대 0.0163mm 차이였다. 확정 전 취소 실행에서는 첫 그리기 147.231초, 요청 후 복원 0.189초를 관찰했다. 첫 블록아웃 1초 기준을 넘겼다. 원본 문서와 Blender 자원 목록은 정확히 복원됐다. 첫 UI 확정은 시험 도구가 읽기 전용 사이드바 속성을 쓰는 지점에서 중단됐다. 실제 패널 클릭·저장·재열기는 별도 증거가 필요하다. [F25 실제 관찰 및 복원](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/integrated-0319-repair/current-validation.json)

다음 가져오기 후보에는 자체 지형 마을의 건물 윤곽을 먼저 표시하고, 읽기에서 검증한 환경·도시·설계 스냅샷을 병합에서 재사용하는 변경을 함께 준비했다. 건물 윤곽과 전체 환경 블록아웃의 시간은 구분한다. 이 후보의 실행 및 성능은 미검증이다. [변경 파일 대조](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/village-import-full-plan/candidate/source-comparison.json)

**0.8.318은 큰 지형에서 보호 대지 모서리가 급경사로 실현되는 반올림 문제를 수정했다.** 작업·설치·ZIP 503개 파일이 일치한다. 지형·보호 범위 집중 시험 22개를 실행했고 별도 Blender에서 설치본을 리로드했다. 0.8.317의 400채 저장본을 그대로 열어 지형 보정과 전체 조립을 이어간다. [설치 및 실제 실행 출처](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/terrain-precision/current-validation.json)

## 0.8.317 환경 표현 전환과 마을 범위 보존

실제 환경 패널에서 자원 버전 6의 시골 표본을 애니메이션풍에서 사실적 표현으로 바꿨다. 구성요소 ID 145개, 식생 메시 64개의 점 위치·크기·회전 및 형태·변형 슬롯 33개가 보존됐다. 같은 실행에서 Undo/Redo와 Ctrl+S를 수행했고, 별도 Blender에서 설치 모듈을 리로드한 뒤 저장본의 문서와 실제 식생을 대조했다. 시골 개발 환경은 전용 프로세스에서만 허용했다. 첫 실행의 일반 활성화 차단도 보존했다. [실제 UI](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/expression-scopes/ui/run-20261119T102342Z-899216/expression-action.png) · [저장 표본](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/expression-scopes/ui/run-20261119T102342Z-899216/Expression.blend) · [MCP Eevee 렌더](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/expression-scopes/ui/run-20261119T102342Z-899216/realistic-whole.png) · [재열기](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/expression-scopes/ui/run-20261119T102342Z-899216/reopen-proof.json)

버전 5와 6의 계획·식생 ID, 단일 마을 선택과 나머지 마을의 계획 보존, 복사 원본과 잠금·끊어진 선택 차단, 이전 기본 자원의 명시적 업그레이드는 순수 시험 15개로 확인했다. 실제 UI 시연 범위는 시골 표본의 장면 전체 전환이다. [변경 경로 시험](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/expression-scopes/pure-result.json) · [설치 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/expression-scopes/stage-0317.json)

## 외부 지면을 공유하는 독립 마을의 도로 연결 (0.8.316)

동일 프리셋으로 만든 마을 A·B, 외부 지면과 도로 선택은 시험 준비에서 구성했다. 실제 Blender UI에서 범위 밖 끝점을 선택해 차단 사유를 확인하고 취소했다. 올바른 끝점으로 바꿔 미리보기·확정·Undo·Redo·저장을 수행했다. 새 프로세스에서 환경·도시·계획의 원문, 양 끝 메시의 접합, 두 설계의 독립성과 외부 원본 해시가 일치했다. 전용 MCP로 두 마을과 연결 도로를 Eevee로 렌더했다. [UI 저장 표본](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-wm-0315/ui-20261119T091514Z-623ac7/M.blend) · [전체 렌더](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-wm-0315/ui-20261119T091514Z-623ac7/M-overview.png) · [검증 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-wm-0315/current-validation.json)

0.8.316의 변경 경로 순수 시험 17개가 통과했다. 설치본 네이티브 시험에서는 연결 중인 A의 이동을 차단했고, 재열기 후 시험 메모리에서 A의 전신주 두 개, A와 연결 도로를 명시적으로 삭제한 뒤 B와 외부 지면의 해시가 유지됐다. 전용 데스크톱이 종료됐고 전역 quit.blend 해시는 전후 일치했다. W의 도로교·보행교 각각 24m·교각 4개와 연결 수계의 재열기·렌더는 0.8.222 기록을 재사용한다.

## 고정 규모 표본 진행

0.8.318에서 동일한 400개 대지의 2,000곳을 다시 측정해 모두 통과했다. 최대 높이 오차는 0.001244mm다. 환경 원문·400채의 배치·3개 원본 설계를 유지하며 4,096개 지형 타일 중 2,455개를 갱신했다. 이 기준 장면에서 전체 시설·담장·전선·식생 10만 개를 일괄 조립한다. [보정된 기준 장면](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/base-400-precision-318-306e9517-913c15efd2/baseline-400.blend) · [접지·설치·조립 진행 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/terrain-precision/current-validation.json)

0.8.318의 F400 시설 체크포인트에 실제 시설 860개와 전선 span 780개가 저장됐다. 전체 담장과 네이티브 조립을 이어간다. 0.8.319 후보에는 마을 미리보기 좌표의 이중 변환, 지면 명령의 문서 버전 하향, 교대의 수로 충돌 누락, 합성 입력 복원 실패 시 자원 잔존을 수정했다. 시설 충돌 검사는 같은 환경을 검사하는 동안에만 담장과 시설의 투영을 재사용한다. 후보 실행 소스와 변경 시험은 동결했다. 현재 설치본은 0.8.318이다. [시설 체크포인트](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-400-20261119T114018Z-87d7abc4/checkpoints/facilities-7eda29c027d0f66ed3a3b1a08176fbcddac4e80556913eda5abd1535dbd36cbd.json) · [0.8.319 묶음 및 실행 소스](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/integrated-0319/frozen.json)

F400 시설·담장 체크포인트의 실제 입력과 내용이 일치하면 0.8.318의 작성 결과를 넘겨받는다. 이전 프로세스의 종료와 원본 보존 결과를 확인한 뒤, 변경 경로를 모아 시험하고 통과한 소스를 한 번 설치해 네이티브 검증과 F25 가져오기를 직렬로 실행한다. 8환경 표현과 이전 조경 비교는 같은 설치본의 후속 렌더로 묶는다. F3·F25·F100의 이동·높이·재질, F400 이동 및 국소 편집의 정식 성능 판정은 별도로 남는다.

0.8.317에서 500m 지형과 400채를 저장했다. 보호 대지의 중심·모서리 2,000곳 중 1,996곳이 통과했다. 나머지 4곳의 실제 메시 삼각형은 급경사였다. Blender의 32비트 정점 좌표에서 평탄부 끝이 설계 모서리보다 안쪽에 놓였다. 가장 가까운 유효 면까지의 수평 거리는 0.61–7.32µm였다. 이 저장본에서 지형 생성과 접지를 이어서 검증한다. 10만 식생과 전체 시설을 갖춘 F400의 조립·재열기·성능은 아직 미검증이다. [2,000곳 접지 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/base-400-batched-317-20261119T102722Z-fd1716c4/native-pad-contacts.json) · [차단된 네 지점의 실제 삼각형](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/base-400-batched-317-20261119T102722Z-fd1716c4/pad-contact-survey/survey.json)

F400은 0.8.317에서 400개 필지의 기존 작성 결과를 이어서 사용한다. 거의 수평인 도로 양 끝 좌표에 5.69×10⁻¹⁴m 이하의 차이가 있어 시험 도구의 정확한 축 일치 비교가 막혔다. 유한한 도로 선분에 대한 투영으로 고쳐 8,400개 도로·대지 조합을 대조했다. 전면 전이 400곳·후면 전이 380곳을 반영한 뒤 실제 Blender 실체화에 들어갔다. 보호 대지의 1mm 검사와 구성 수량은 그대로다. [작성 근거와 이어서 실행할 폴더](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/base-400-batched-317-20261119T102722Z-fd1716c4) · [원래 검사와 수정된 검사의 출처](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/base-400-batched-317-20261119T102722Z-fd1716c4/grade-continuation.json)

0.8.316에서 300m 지형·건물과 필지 100세트·식생 25,000개·필지당 담장 28부품과 코너 4개·대문 1개를 저장했다. 새 Blender에서 도로 11개, T자 10개, 횡단보도와 표지 각 20개, 자판기 10개, 한국형 전신주 200개와 전선 760곡선의 실제 24,320분할을 대조하고 Eevee로 전체를 렌더했다. 식생 접지의 최대 오차는 0.00000120m였다. 조립 시 지형 타일 1,444개의 메시 포인터를 유지했고, 재열기 검사와 렌더 후 자원 및 전역 복구 파일이 보존됐다. [F100 저장 표본](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-100-verge-20261119T092011Z-9468af51/attempt-20261119T092752Z-a0c63df0/assembled-100.blend) · [F100 렌더](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-100-verge-20261119T092011Z-9468af51/reopen-20261119T100528Z-ceab0b35/overview.png) · [실측](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-100-verge-20261119T092011Z-9468af51/reopen-20261119T100528Z-ceab0b35/reopen-result.json) · [보존](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-100-verge-20261119T092011Z-9468af51/reopen-20261119T100528Z-ceab0b35/process-preservation.json)

0.8.315 표본에서는 일곱 번째 행(`parcel-6-*`) 측면 패널 10곳의 실제 급경사가 차단됐다. 새 표본은 해당 도로 1개와 보호 대지 10개의 전이 폭을 실제 사이 거리 1.03m에 맞췄다. 보호 높이·필지 배치·건물·시설 구성을 유지한 상태로 3,400개 담장 접지 영역이 모두 통과했다. 0.8.315의 [이전 차단 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/contact-survey-100/20261119T085956Z-dfdcb0/survey.json)을 보존했다. F25는 0.8.315, F100은 0.8.316의 구성 검증이며 F400 실체화, 규모별 작업 성능·실패 복구 및 전체 게이트는 남아 있다.

## 개발·통합·최종 인수의 검증 재사용

W 저장 표본의 연결 수계와 교량을 유지한 채 카메라가 1.2m 이동하는 120프레임을 Eevee에서 1100×800으로 렌더했다. 모든 프레임에서 흐르는 물이 보였고 120개 이미지의 디코딩된 RGB 해시가 모두 달랐다. 60프레임에서 카메라·시드를 고정하고 물의 시간 속성만 고정한 대조군을 렌더했다. 수면 표본 366곳 중 200곳에서 변화가 검출됐고 동일 설정 반복의 평균 차이는 0이었다. Blender 5.2.4에서 0.8.222 원본의 복사 장면으로 수행한 D 애니메이션 증거다. 8환경의 표현 비교와 D 전체 판정은 별도로 남는다. [120프레임과 대조 측정](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/camera-water-sequence/run-4b31170abed7489389f1de8fb6878017/result.json) · [60프레임](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/camera-water-sequence/run-4b31170abed7489389f1de8fb6878017/frames/0060.png)

완성 표본을 직접 여는 [규모별 동작 측정기](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/saved_timing.py), [W 카메라·수면 120프레임 실행기](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/camera-water-sequence/launch.py), [8환경 표현 일괄 렌더 실행기](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/environment-visual-matrix/launch.py)를 준비했다. 실행기 준비와 실제 측정·렌더 판정은 각 결과 기록에서 구분한다.

- 개발 시 `tools/verify_runtime.py --only`에 영향받는 시험을 묶어 전달한다. 연결된 변경을 설치·리로드한 뒤 한 사용자 흐름에서 미리보기, 확정, 차단·복구, Undo/Redo와 저장을 관찰한다. 단순 입력은 이벤트 기록으로 남기고 실제 UI 증거는 의미 있는 상태 전환에서 캡처한다. 손실·참조·직접 편집·호환성 위험은 해당 경로에서 확인한다.
- 통합 시험 보고서는 매 단계에서 지금까지의 전체 로그를 읽을 수 있게 유지하며, 새로 끝난 결과만 추가로 쓴다. 기존 로그 5개 재생에서 매 단계의 UTF-8 파일이 종전 형식과 바이트 단위로 일치했고, 쓰기량은 32,043바이트에서 9,174바이트로 줄었다. [기록 대조](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/validation-reuse/runner-replay.json)
- 규모 표본은 기존 설계와 단일 기반 장면을 재사용한다. 재열기 한 번으로 구성·참조·원본·실제 메시를 대조하고 같은 프로세스에서 전체 렌더를 얻는다. 공통 실행기는 표본·권위 문서·검증 코드·설치본·ZIP 및 기존 산출물의 근거를 대조한다. 동일 F25 재요청에서 2.26초, Blender 시작 0회, 새 렌더·검증 파일 0개였다. [재사용 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/reuse-f25.json)
- 정식 성능 집계는 해당 실행 소스의 후보와 과거 취소 기록을 읽고 각 파일 안의 전체 해시·반복 횟수를 검증한다. 0.8.6 보존 자료에서 읽은 JSON 155개가 26개로, 입력 10,609,679바이트가 4,942,253바이트로 줄었다. 150ms 취소 실패를 포함한 집계가 같아 보고서를 추가로 쓰지 않았다. [오프라인 대조](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/validation-reuse/audit-replay.json)
- 최종 인수는 F3·F25·F100·F400·W·M의 기존 저장본과 실행 소스를 먼저 연결한다. W의 24m 교량·수계 구성과 과거 재열기·렌더를 재사용한다. M은 외부 지면과 두 독립 마을을 연결한 동작에 집중한다. 장면별 실제 UI, 형상과 복구, 정식 성능의 증거는 구분한다. 성능은 해당 최종 표본에서 cold와 warm 20회를, 전체 표현은 서로 다른 Eevee 16개·Cycles 8개 및 120프레임 카메라·물의 승인 요구를 유지한다. 이미 일치하는 산출물은 여러 요구에서 함께 참조한다. [W/M 표본 대조](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-wm-0315/coverage.md)

첫 배포 일정을 따로 정할 경우의 선택지는 거주지 한 환경으로 한정한 프리뷰다. 그 경우 거주지용 Eevee 2개·Cycles 1개를 먼저 판정하고, 다른 일곱 환경의 고유 렌더 21개와 표현 비교를 전체 인수로 이관한다. 절감되는 것은 첫 배포 전 실행량이며 전체 A–D 수량은 같다. 현재 기능 활성화 조건, 데이터 복구 검사, 정식 성능 기준과 배포 승인은 그대로 적용한다. 이 범위 분리는 미승인 제안이다.

120프레임 검증에서는 움직이는 카메라와 수계가 함께 보이는 저장 표본을 사용해 한 시퀀스에서 두 동작을 검사한다. 0.8.264 계곡의 프레임 1·120 상태 비교와 0.8.250 합성 고정 프레임은 각 버전의 동작 근거로 유지한다. 연속된 120개 결과의 누락·정지·불연속과 출력 순서는 시퀀스가 준비된 뒤 대조한다. [계곡 검증](valley-development-0.8.264.md) · [합성 검증](compositing-provider-coverage-0.8.250.md)

## F25 구성 표본 저장·재열기 (0.8.315)

100m 지형의 점유 필지 25개에서 대지와 건물의 참조를 확인했다. 실제 123·112·185부품 건물 원본을 각각 9·8·8채가 공유한다. 필지마다 패널 23개·독립 기둥 3개·마감 2개, 코너 4개와 폭 4m 미닫이 대문 1개가 있다. 도로 6개, T자 교차로 5개, 횡단보도와 표지 각 10개, 자판기 5개, 일본형 전신주 50개를 연결했다. 전선은 45경간에 실제 곡선 180개이며 곡선마다 32분할이다. 조립 전후 지형 타일 196개의 오브젝트·메시 포인터와 실현 서명이 같았다. [조립 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-25-20261119T074314Z-f894d01c/assembly-result.json) · [저장된 Blender 표본](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-25-20261119T074314Z-f894d01c/attempt-20261119T074724Z-e50613ea/assembled-25.blend)

별도 Blender에서 식생 1만 개의 실제 점 좌표·종류·크기·회전과 인스턴스 원본 메시 12개를 대조했다. 풀 8,700개, 수풀 800개, 암석 300개, 나무 200개다. 환경·도시·계획과 건물 원본 해시가 일치했고 검사 후 임시 Blender ID 잔존은 0개였다. 900×850 Eevee 전체 렌더 뒤에도 저장 표본과 원본 입력·설치 파일이 보존됐다. 이 실행은 격리된 백그라운드 Blender에서 수행했다. 실제 UI 조작은 아래 F3 조명과 독립 담장 시험에 각각 기록돼 있다. [재열기 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-25-20261119T074314Z-f894d01c/reopen-20261119T075103Z-71e16561/reopen-result.json) · [전체 렌더](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-25-20261119T074314Z-f894d01c/reopen-20261119T075103Z-71e16561/overview.png) · [보존 기록](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-25-20261119T074314Z-f894d01c/reopen-20261119T075103Z-71e16561/process-preservation.json)

이 실행의 임시 폴더에는 복구 파일이 없었다. 별도로 사용자 전역 Temp의 기존 quit.blend를 읽어 이전 UI 검증 때와 동일한 SHA256을 확인했다. [전역 복구 파일 대조](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/authority-v2/assembly-25-20261119T074314Z-f894d01c/reopen-20261119T075103Z-71e16561/global-recovery.json)

## 독립 담장의 패널 이음 (0.8.315)

건물이 있는 필지 한 곳에서 기존 패널 ID를 유지하며 세 경계의 중간 기둥을 패널에 결합했다. 실제 Blender 결과는 패널 23개·독립 기둥 3개·마감 2개로 28개이며, 코너 4개와 폭 4m 미닫이 대문 1개를 별도로 확인했다. 미리보기 취소와 저장 단계 실패 주입에서 문서·계획·실제 자원이 복원됐다.

별도의 0.8.313 F3 복사본에서는 시험 준비로 금속 담장과 경계 하나를 지정했다. 실제 패널에서 일체형을 선택하고 미리보기·확정·Undo·Redo·저장을 수행했다. 새 Blender 프로세스에서 패널 12개와 환경·계획·도시 해시를 대조했다. 전용 MCP로 접합부의 Workbench 근접 렌더를 남겼다. 0.8.314의 필지 분할 버전 회귀와 4m 대문의 차단 기록을 포함한 출처는 [검증 기록](integral-fence-panels-0.8.315.md)에 있다.

## F3 통합 표본과 실제 조명 UI (0.8.313)

독립된 100m 비탈진 거주지 표본에 원래 139·123·477부품 설계의 건물 3채, 대지와 필지 3세트, 연결된 담장·대문 3세트, 식생 1,000개를 실현했다. T자 교차로·횡단보도·표지·자판기·한국형 전신주 2개·전선 곡선 4개를 포함한다. 전선은 실제 Blender 곡선당 32분할이다. 설치본에서 구성한 695오브젝트 표본의 형상·설계·참조 해시는 f3-freeze-spec/result.json에 기록했다.

실제 조명 UI에서 낮·밤을 각각 클릭하고 Ctrl+S로 저장했다. Ctrl+Z로 낮, Ctrl+Shift+Z로 밤이 복원됐고 환경·계획·도시 문서 해시가 유지됐다. 전용 MCP로 낮 전체·교차부·대문 진입부와 밤 전체를 렌더했다. 최종 밤 표본을 새 Blender에서 다시 열어 조명·권위 문서·건물 원본과 배치를 대조했다. 사용자 데스크톱과 기존 복구 파일이 보존됐다. 구성 준비, 설치본 실제 UI 입력 및 검증 출처는 fixed-hillside-0311/integrated-f3-0313.json에 구분했다.

이 F3 검증 직후에는 fixed-scale-network-0313/frozen-designs.json의 123·112·185부품 설계를 규모별 표본의 입력으로 고정했다. W/M, A–D 및 환경 활성화 조건과 기존 미통과 기록은 유지한다.

## 이전 F3 부분 표본 0.8.313

건물 139/123/477부품, 식생 1,000개, 대지·필지 3세트, 도로 두 개와 T자·횡단보도, 표지·자판기·전신주 한 개를 실제 설치본 트랜잭션으로 실현했다. 별도 프로세스 재열기와 낮·밤 전체 및 교차부 렌더를 완료했다. 횡단보도 검증은 설계와 실제 float32 메시 각각의 전면적을 검사하고 물리적 측벽의 경계 좌표를 사용한다. 311/312의 실패 원문은 별도 보존했다. 가지 보도의 기존 식생 간섭, 담장·대문 3세트, 둘째 전신주·전선, 실제 UI/MCP는 미통과·미검증이다. 기록은 fixed-hillside-0311/checkpoint-0313.json이다.

## 상업지 간격과 실패 복원

0.8.310 신규 초안에 주도로 차도 폭, 같은 도로 쪽 상가 중심 간격, 자판기와 인접 벤치·쓰레기통 사이 간격을 연결했다. 조정한 필지를 기존 site와 건물이 참조한다. 310 소스에서 변경 경로 순수 시험 2개 및 기존 상업지·표지 회귀 3개가 통과했다. 실패 주입에서는 문서가 복원된 뒤 새 재질 21개와 노드 그룹 1개가 남았다. 원시 실패 기록은 compositing-bundle/commercial-spacing-native-0310/result.json이다.

0.8.311은 시작 건물 원본을 생성하는 경로에 기존 동기 구간별 Blender 자원 할당 기록을 적용했다. 실패 시 미게시 건물 원본을 해제한 다음 해당 작업이 생성한 미사용 자원만 정리한다. 설치본에서 같은 저장 직후 실패를 주입해 문서와 자원 목록이 정확히 원복됐다. 취소·오래된 미리보기 차단 및 8m 차도·72m 상가 중심 간격·21m 보도 시설 간격의 실제 확정도 검증했다. 원시 기록은 commercial-spacing-native-0311/result.json이다.

0.8.311 설치본 UI에서 8/72/21m 입력, 미리보기, 확정, Ctrl+S와 별도 프로세스 재열기를 검증했다. 상가 3곳·횡단보도 4개·시설 10개·광장 1개의 참조 및 문서 해시가 일치했다. 전체·거리 눈높이·횡단보도·상가 전면 렌더와 저장 표본은 compositing-bundle/ui-commercial-spacing-0311에 보존했다. 다음 단위는 기존 F3 및 W/M 근거와 미충족 조건 대조다.

## 0.8.309 공단 필지 간격

사용자 화면과 분리된 설치본 창에서 신규 192m 공단의 필지 간격을 28m로 입력하고 블록아웃·확정·Ctrl+S를 수행했다. 경계 좌표는 -14m와 +14m다. 두 공장의 필지·대지·배치·설계·도로 전면/구간 참조, 문서와 계획 해시가 새 프로세스에서 일치했다. 창의 원본 파일은 그대로 유지됐다. 설치본의 세부 시험은 24m, 실제 UI는 28m로 구분한다.

UI 미리보기 관찰기는 백그라운드 모듈 로딩과 겹쳐 중단됐다. 같은 프로세스와 원래 미리보기를 보존하고 별도 MCP 관찰기로 이어갔다. 첫 재열기 시험의 전역 dirty=False 기대는 실패했다. 새 프로세스에서 파일을 연 직후 dirty=True였고 검사 전후 상태와 파일 바이트가 같았다. 근거는 compositing-bundle/validation-checkpoint-0309.json, ui-industrial-gap-0309/Industrial.blend 및 whole.png다.

다음은 상업지 초안의 가로 폭·상가 간격·시설 간격과 보행/점포 출입 여유다. 기존 교차로·횡단보도·시설 바인딩·필지·site를 재사용한다. 공단 및 상업지 일반 활성화와 전체 게이트는 미완료다.

## 이전 체크포인트 0.8.308

0.8.308 도로변 표지의 생성·이동 경로 검증을 마쳤다. 설치본 UI의 생성·취소·차단·Undo/Redo와 이번 이동·저장은 서로 다른 시험 장면에서 수행했다. 기존 생성 UI 기록과 Redo 세부 차이는 그대로 보존했다.

별도 시험 장면에서 기존 표지 값을 읽고 구간 거리 10m를 12m로 변경하여 미리보기·확정·Ctrl+S를 수행했다. 환경 문서에서 표지 하나와 문서 리비전만 변경됐다. 도로·구간 ID와 이격·방향은 유지됐다. 새 프로세스에서 접지·도로 연결, 두 건물의 Blueprint와 필지 참조, 전선 네 경간을 검증했다. 표본과 전체·근접·정면 렌더는 compositing-bundle/ui-roadside-edit-20261119b에 있다.

이전 Redo 기록에서 주소가 달라진 자원은 생성한 표지의 오브젝트·메시·재질 각 하나다. 별도 네이티브 시험에서 실제 정점·면·재질 슬롯·컬렉션과 자원 개수 비교가 통과했다. 그 시험 마지막 경로 검사가 실패한 기록은 유지한다. 별도 등록 시험과 최종 UI/MCP·재열기에서 설치 폴더의 실제 경로와 모듈 출처를 확인했다. bc_city_plan은 이 표본에 없는 속성이다.

## 공단 비교와 간격 구현 기록

공단의 진입부·하역 공간·전선 여유 비교는 0.8.308 저장 표본을 별도 Blender에서 열어 수행했다. 결과는 compositing-bundle/industrial-comparison-0308의 measures.json, result.json, entry.png, loading.png, wire.png에 있다. 실제 16곡선의 32분할 형상과 지면 삼각형을 대조한 최소 지상고는 5.921m(기준 4.5m)였다. 가로 4m·세로 10m의 하역 구역, 4m 대문, 진입 반경 8.2m를 같은 표본에서 확인했다. 작업 전후 문서와 원본 파일 해시는 동일하다.

0.8.309 개발판에서 새 공단의 두 필지 경계 사이 거리(m)를 선택할 수 있다. 기본값은 기존 배치이며 명시적으로 선택한 경우에만 적용한다. 공장의 초기 X는 생성된 필지에서 읽는다. 간격 24m의 필지·공장·대지 연결, 0·음수·범위 초과·NaN 차단, 기존 기본 공단 생성의 집중 순수 시험 3개를 통과했다. stage-0309.json에 소스·설치본·ZIP 502개 파일 일치를 기록했다. 설치본의 네이티브·UI·재열기 결과는 위 0.8.309 체크포인트에 기록했다. 공단과 다른 환경의 일반 활성화는 B 통과에 따른다. A–D 및 F/W/M의 종합 검증, HDR EV1, 151.7ms와 원래 이동·재질 목표, 400채 스트레스 미통과는 유지한다.

세부 출처는 compositing-bundle/validation-checkpoint-0308.json, [전체 승인 범위](approved-goal-full.md), [작업 대장](approved-work-ledger.json)에 있다.

## 2026-11-15 유지보수 결과

- C: 222.26 MiB 감소, D: 5.741 GiB 감소. 파생 캐시 파일 32,893개와 빈 캐시 디렉터리 4,903개가 정리됐다.
- 오프라인 기록의 크기와 재생 시간은 216 MB에서 2.3 MB, 18.7초에서 4.7초로 줄었다. Blender UI 실측 결과는 없다.
- [당시 보고서](maintenance-and-harness-2026-11-15.md)와 상세 증거는 D:/BuildingCreatorDevelopment/maintenance/20261115-harness에 있다.
