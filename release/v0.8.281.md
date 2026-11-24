# 해안 마을 지형 보존·제거 0.8.281

기존 마을 삭제 UI에서 해안 마을의 실제 지면 유지 또는 전용 지형 동시 제거를 명시적으로 선택한다. Environment.coasts와 기존 결합 트랜잭션을 사용하며 새 병렬 권위를 만들지 않는다. 체크섬이 있는 비실현 extension에 원본 마을·프레임·지면·구역·해안 자료를 정확히 보관하고 미지 자료도 보존한다.

지면 유지 시 원래 형상·식생·참조를 유지하며 해안/프레임의 소유권만 장면으로 이전한다. 마을 seed/expression/resource_version이 장면 전역 설정과 다르면 기존 생성기의 장면 소유 투영이 외형을 바꿀 수 있으므로 명시 차단한다. 전용 지형 제거는 가능하며 원래 설정은 이력에 보관한다. 이력 복원 UI와 장면 소유 로컬 생성 설정 지원은 후속이다.

실행 출처와 실패를 구분한다.
- 276 순수2 통과 및 직접 UV 편집 차단 통과. 삭제 시 실제 고아 재질3/모션 그룹1 누수 실패 보존.
- 277 정확한 객체 자원 receipt·내용/소유 검증·users0 정리로 REMOVE lifecycle 통과. 공유 보존 시험의 초기 행렬 관찰 오류는 도구 실패로 보존.
- 278 공유 자원/빈 cleanup 집중2 통과. 실제 UI21 입력 요청에서 양 모드·취소·Undo/Redo·CtrlS, MCP2 전체 렌더. 추가 미지 메타데이터 시험은 실제 손실 실패로 보존.
- 279 미지 IDprops/노드 메타데이터는 삭제 전 차단하고 receipt~폐기는 동기 COMMIT으로 보호. 늦은 메타데이터도 보존한다. 집중 native4 통과: 실제 변경 취소/PERSIST 실패에서 raw4문서·계획·전체ID·실제 객체 정확 복원, 안전한 제거와 자원 정리.
- 280 다른 village 생성 설정의 retain 명시 차단 순수1 통과. 실제 UI278 양 모드 저장본을 새 설치 프로세스로 재열어 raw4·계획·재생성 ID/hash·이력·native 접지/reconciliation 통과. 별도 REALISTIC 준비 표본의 실제 UI9 입력은 차단했지만 상태 문자열100자 잘림 실패를 발견했다.
- 281 기존 wrap으로 상태를 끝까지 표시. 실제 UI280 저장 표본을 변경 없이 열어 표시만 UI4 입력으로 확인하고 MCP 전체 렌더1 수행. 전체 lifecycle을 최종281에서 다시 실행했다고 주장하지 않는다.

자원 삭제는 제거 대상 객체의 정확한 pointer/session_uid receipt와 알려진 변경 없는 procedural 자료에만 적용한다. 사용자/미지 메타데이터와 공유·가짜 사용자 자료를 보존하고, 다른 작업의 전역 고아 자원을 정리하지 않는다.

증거 루트: D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/compositing-bundle/current-validation.json
실제 UI 표본: ui-coast-retirement-278/Retained.blend, Coast-retirement.blend. 차단 표본: ui-coast-guard-resume-280/Style-guard.blend. 실제 렌더: ui-coast-retirement-278/retained-whole.png, removed-whole.png 및 ui-coast-display-281/whole.png. UI281 ui-1004.png에서 전체 대상 UUID와 expression을 읽을 수 있다.

설치 폴더의 __file__/전체 모듈 출처와 소스·설치본·ZIP 파일 집합/바이트 일치. 사용자 PID26532 장면1·오브젝트0·모든 ID/World/설정/선택/미저장 상태 exact. 사용자 저장/재열기·OS포커스/입력 없음. private desktop 전환 없음, 시험/초안/핸들러/worker 잔존0. quit.blend 6199…555a 보존; 과거 b696 손실 미복구 유지.

A/B1/B2/C/D·전체/FWM/D120 gate 미완료이며 일반7환경은 비활성이다. 151.7ms/원래1초·.5초/400 스트레스 실패 유지, 무관 성능 재측정 없음. 다음은 시골의 경사지·단순 다각형 경작 편집과 남은 C 규칙/자원이다.

Source 9d61741c9d9393a839d3642841ec9b1d3c77b980ac809a818bd5187f20893747
ZIP 6aeb1f7e9f9f2ea714f939bb755e974fb1bd60af6b954a03bd715baab05c7f91
Runtime files 485
