# 명시 정지·후진 하역 연결 — 0.8.307

기존 마당 연결 UI에서 하역 접근을 전진 또는 정지 후 후진으로 선택한다. 후진은 기존 회차 원의 명시 접점에서 차체 자세를 유지한 채 정지·변속하고 선택한 하역 자세까지 연결한다. 좌우 선택은 후륜 궤적의 진행 방향 기준이다. 기존 site/yard/road/gate/Asset/Blueprint 권위를 유지하고 경로 탐색·다른 프리셋 대체·지형/건물 이동은 하지 않는다.

Environment1.47/service_connection1.1이며 기존1.0 전진 primitive/recipe의 canonical 바이트를 실제305 ZIP과 대조했다. 기존 하역 중심·방향·치수와 ID를 유지한다.1.0의 미지 loading_motion은 새 필드로 채택하거나 삭제하지 않는다.1.1을 구형 입력으로 덮어쓰는 것도 차단한다.305리더는 새 문서를 읽기 전용으로 보존한다. 새 환경 지원 tuple18파일은 AST 위치로만 확장했고 이전 백업·변경 목록을 보존했다.

연속 후진 BOX 코너의 해석 외접·후륜 위치와 차체 자세를 검사한다. 정지점에서 운동 방향이 바뀌므로 전체 속도 접선을 G1 통과라고 부르지 않는다. 실제 float32 면의 지지/기초·8% 경사·상부 여유 검사를 유지한다. 실제6구간과 정지점(39.10318301774699,43.74928278816405), 최대경사0.02945121031782165를 확인했다.

순수6unique는 계산3/문서3으로 실행 소스가 다르다. 초기 문서 시험은 canonical model dump를 공백 있는 JSON 문자열과 비교한 기대 오류1이 있었고 해당 case만 수정·11.196s 재검증했다. 실제 float32 지지/기초와 미지 필드 보호2는 최초 실행에서 통과했다. native306 두 case는489.391s에 통과했다. 실제 적용/해제·기어 stale 입력 차단·미리보기 취소·원래 구성 해시 및 PERSIST 이후 취소/실패의 raw4/모든 Blender ID/실현 상태 원복을 검증했다.307은 방향 안내 두 UI 파일과 버전만 수정했으며 같은 native 전체를 다시 실행하지 않았다.

실제307 UI48요청은43입력/5관찰이며 초기설정2와 비동작1019클릭을 포함한다.305 Service.blend의 기존 전진1.0을 준비로 읽은 뒤 LOAD→명시 REVERSE/RIGHT하역/LEFT진입, R8 미리보기/취소, RIGHT진입 차단, 정상 확정/UndoRedo, R8.2 편집, CLEAR/UndoRedo/복구, CtrlS를 수행했다. 입력을 독립 시험 수로 세지 않는다. 미리보기/확정 문서·ID·차체 정지 제안, UndoRedo raw4/자원 수, 기존 모든 권위 보존과 원격 실제 오브젝트/메시 재사용을 대조했다. CLEAR는 처음300의 연결 없는 모든 구성 해시를 복원했다.

MCP 전체/근접 렌더 두 장과 새 프로세스 재열기에서 raw4·구성 ID/재생성hash·실제 접지·참조/소유권·Blueprint Text를 확인했다. Reverse.blend SHA256 d93cb82540886c9321dd7e6de1f2ead10d6400e214e8e1a29ff9d915c68c2ca0.

설치307/502파일 source 10a81777f1f2865a686d6bdf4040868cd14854dbd6ab4aadc4e305c54ee75ad2, ZIP b91e1319d751f47ba51242460840d34217cca67aa9ec94cf52490b648a4cfbc1. 실제 설치 C:\Users\pllop\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons\building_creator의 전체 로드 모듈과 소스/설치/ZIP 집합·바이트를 대조했다. 사용자5.2.3/별도시험5.2.4를 구분한다. 사용자 장면1/오브젝트0·전체ID/설정/미저장 상태 exact, 사용자 저장/재열기·OS입력/desktop전환 없음, private종료0/초안핸들러0, quit6199…555a 동일이다. 과거 b696 손실은 미복구다. 새 별도 재열기는 D:/BuildingCreatorDevelopment/process-temp의 고유 TEMP를 사용했다. 기존 증거 임시 폴더는 보존했다.

정식 성능·전체식생공존·A/B1/B2/C/D/FWM/D120/HDR는 미완료이며 다른 일곱 환경은 비활성이다. 별도 도크·차량 동역학 필수라는 이전 기록은 승인 원문보다 넓힌 해석으로 industrial-scope-clarification-0307.json에 정정했다. 미검증 사실은 통과로 바꾸지 않으며 원문의 하역/회차/서비스공간·간격·표지·전력·비교와 전체 게이트를 유지한다. 다음은 실제 공단 서비스 도로의 보도 없는 표지 연결 공백과 원문 필수 항목/통합 검증이다. Goal은 active다.

근거: D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\validation-checkpoint-0307.json
