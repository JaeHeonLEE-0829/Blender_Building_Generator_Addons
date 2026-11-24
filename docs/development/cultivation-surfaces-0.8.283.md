# 경사지·단순 다각형 경작 편집 0.8.283

기존 Environment.parcels와 org.buildingcreator.cultivation extension을 재사용한다. 기존1.0의 사각 경작 형상/읽기를 유지하며, 사용자가 지형 추종을 선택하고 미리보기·확정할 때만 extension1.1/TERRAIN으로 전환한다. 이전281 리더는 새 extension을 읽기 전용으로 보존하며 raw 문서를 다시 쓰지 않는다. Environment1.40/혼합1.41 권위와 City/site/BuildingBlueprint는 그대로다.

토양·둑·작물 열을 기존 지형 타일의 실제 유한 삼각형에 클리핑하며 지면이나 보호 높이를 평탄화하지 않는다. 오목 구간 밖을 가로지르는 경작 열을 만들지 않고 ID와 무관한 로컬 격자/시드로 실제 작물을 배치한다. 실제 경사35% 초과·안쪽 경계 붕괴·둑 예각 마이터 폭4배 초과·빈 지면·잠금·직접 수정·미지 자료 덮어쓰기는 차단한다. 외부/적용 지면의 자동 편집과 계단식 자동 대체는 지원하지 않는다.

경계는 기존 필지 ADD/MOVE/DELETE 도구로 편집한다. 경작 패널의 기존 경계 도구 버튼은 선택 필지/구역/점 참조를 그 도구로 전달하며 병렬 경계 모델을 만들지 않는다. 미리보기·PreparedEnvironment·ChangeSet/결합 Transaction·Blender Adapter·실제 토양/작물 root 접지 검증을 연결했다. 변경 없는 RNA 표시 값은 원본 double과64비트 시드로 재사용한다.

실행 출처:
- pure source afaa88e2…febd9c: 집중8 실행에서5 통과,3은 시험 준비의 City1.2 누락과 정상 annotation 형상 불변을 변경으로 기대한 가정 오류. 해당3만 고쳐 재실행 통과. 서로 다른8개 시험이며11개로 합산하지 않는다.
- 설치 후보282 ed54de…4519: native 경계 경로의 city변수 이름 오류 실제 실패. 다른 시험은 Blender가 지원하지 않는 혼합형 IDprops 배열을 사용한 도구 오류. 두 실패 보존.
- 최종283: 위 변수와 시험 자료를 바로잡고 native2 통과. 오목6점·0.8m국소 경사지 필지에서 기존 boundary operator와 실제 접지·다른 메시/권위 유지, 실제 메시 변경 후 취소와 전체 PERSIST 실패의 raw4·계획·ID목록/signature 정확 복원, 사용자 UV 직접 수정 차단.
- 실제 설치본 UI58 입력 요청: 별도 소유 표본에 API로 한 사각 필지 추종/국소bump만 준비. 두 번째 평면 필지의 실제UI 명시 전환/미리보기 취소/확정/UndoRedo, 경사지 필지의 실제UI 오목 점 이동/UndoRedo/범위 밖 차단/점 추가/삭제/CtrlS. 준비와 UI를 구분한다.
- MCP Eevee512x320 전체/근접2렌더. 경작 메시4, 작물1441, 정점29206/면24925, 지형64타일/기존 나무18/농가1. 실제 토양/작물 접지1352점 최대오차2.7894973754494234e-7m. 이는 단회 정확성 관찰이며 성능p95가 아니다.
- 새 프로세스로 실제 UI 저장본 재열기: 네 raw 문서·계획/참조/원래 점ID, 모든 재생성 component ID/hash, native접지/annotation·reconciliation·Blueprint Text/계획/소스장면/배치root/site참조 정확. 저장본 바이트 불변.

증거: D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/compositing-bundle/current-validation.json. 표본 ui-cultivation-surface-283/Cultivation.blend SHA dc204fc9505a1f99eed973e6f8da9ddeef188375bf1d093e80f7fa6738f1f8e5. 실제UI ui-1034/1048/1055.png와 mcp-whole.png/mcp-near.png.

실제 설치 폴더 __file__/전체 모듈 출처와 소스·설치본·ZIP487파일 집합/바이트 일치. 보존 중인 사용자 Blender는5.2.3, 이번 별도 UI/렌더/재열기 프로세스는 디스크 설치본5.2.4다. 이 차이를 동일 버전 시험으로 합치지 않는다. 사용자 PID26532 장면1/오브젝트0·World·모든ID/설정/선택/미저장 상태 exact. 사용자 파일 저장·재열기나OS포커스/입력 없음. private desktop 전환 없음, 시험 프로세스/초안/핸들러/worker잔존0. quit6199…555a 보존; b696과거 손실 미복구 유지.

명시적 용도 전환·상세 배수·자원·다른 환경 공존과 최종 자연 외형/표현 품질은 필수 후속이다. 기존1.0 경작을 읽거나 다른 필지를 편집하는 것만으로 추종 전환하지 않는다. A/B1/B2/C/D·전체/FWM/D120 gate 미완료, 일반7환경 비활성, 과거151.7ms/원래1초·.5초/400스트레스 미통과 유지. 다음은 기존 site/수동 배치 권위와 연결한 명시적 경작 용도 전환이다.

Source 3e8173a615d97417a40a345012243afa8bce72241cf72d99d10dcfd50899051b
ZIP 352d8ce8fc63b49a1498cb0df434935ec5c9c404315e4aec273bea4f6dfac774
