# 경작 필지 편집 0.8.269

기존 Environment1.40 경작 필지의 작물·둑 설정과 로컬 사각 경계를 명시적으로 선택해 편집한다. parcel polygon/point_ids, site→placement/BuildingBlueprint 권위를 재사용하며 새 공개 형식을 추가하지 않았다. 보호 level·지형/도로/건물/식생·미지 데이터는 유지한다. 원본 값 읽기→입력→원본/결과 경계·대상 scope ID와 차단 이유→확정/취소를 기존 준비계획/결합 트랜잭션으로 연결했다. 변경 없는 RNA 표시값은 원본 double을 정확한 입력 영수증으로 재사용하고 시드는 문자열에서 완전한 정수로 읽는다.

기존 EnvironmentAdapter가 annotation 업데이트 때 새 메시를 연결하지 않던 결함을 수정했다. native 사후 검사가 이 누락을 차단했고, 검사 생략 없이 실제 메시 연결을 바로잡았다.

실행 근거: D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle.
- pure269 집중3 통과: b7cc9c…81b6f. 이후 Enum 문자열 수명 보완.
- native candidate3 중2 통과/1 실패: a9132d…ceaa. 실제 변경 취소/PERSIST 실패/미세 직접 수정 탐지와 공유 해안 guard 회귀는 통과. 경계 resize 확정의 annotation 불일치 실패는 보존.
- 실패점만 수정해 확정1 통과: e21061…b71fa. 이후 제품 문구/버전 메타만 보완한 최종 소스.
- 최종 설치 UI30입력 요청(30독립시험 아님): 선택/읽기/높이·둑·간격·시드18446744073709551615·중심/폭 편집, 취소/잘못된 폭 차단, 확정/native UndoRedo/CtrlS. 준비는 기존267 소유 표본 재열기와 카메라/표시 설정이며 문서 데이터 편집을 UI로 대신하지 않았다.
- 최종 설치 MCP Eevee 전체/근접 렌더. 실제 경작 메시4/작물1674/정점20872/면5610, 지형64/나무18/농가1. 실제 작물 지지와 필지 annotation 면/좌표/재질 인덱스를 검사했다.
- 새 설치 프로세스 재열기: 네 raw 문서·계획 정확, Blueprint Text/원본 설계/배치 root/site참조 유지. 실제 annotation 메시 변경 뒤 취소, 전체 crop+annotation 적용 뒤 PERSIST 실패에서 raw/계획/signature/전체ID 정확 복원.

UI 도구 초기 오류: open_mainfile 직후 context.window가 아직 None인 준비 코드1건을 기록하고 별도 실패 프로세스만 종료했다. 이후 window 설정을 기존 시작 timer에 맡겨 재개했으며 런타임 재설치/전체 시험은 반복하지 않았다. 증거 비교 도구의 첫 assertion은 정상 revision+1을 불변 대상에 포함한 오류였다. revision 증가를 별도 검증하고 나머지 권위 보존 검사를 유지했다.

설치 C:\Users\pllop\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons\building_creator의 __file__/전체 로드 모듈 출처와 작업 소스·설치본·ZIP 480파일 집합·바이트 일치.
Source a28faeb605e4543eb17c51699276e17ac593f00a23597a4c23bfb1d897ea76e3
ZIP 55cb9cf0bb107acb632a24f622daa27c0bd178450c94b96457bd592126e20f47
UI 저장 Cultivation.blend SHA8ff27cf4691dcb74a6e5b2a0b68f0696132d83bf4a259677a1490bdc6df89430.

사용자 PID26532 장면1/오브젝트0/World·모든ID·선택·설정·미저장 상태 exact. 사용자 파일 저장·재열기/OS입력 없음. private desktop 실제 입력 desktop으로 전환 없음, 시험 ID/초안/핸들러/임대 잔존0. quit6199…555a 보존; 과거 b696 손실 미복구 유지.

지원은 평면 지지가 있는 로컬 축 사각 경작 필지다. 경사지/임의 다각형·명시적 용도 전환·상세 배수·자원/복수환경 공존·최종 외형은 필수 후속이다. 이번 기록은 C 전체·D120·F/W/M·성능 통과가 아니다. 일반7환경 gate와 A/B1/B2/C/D 미완료, 과거151.7ms/원래1초·.5초/400스트레스 실패 유지. 다음은 실제 녹지 군락 규칙이며 기존268 산포를 군락 완료로 표시하지 않는다.
