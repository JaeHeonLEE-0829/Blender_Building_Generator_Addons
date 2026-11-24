# 바다 개발 흐름 — 일반 활성화와 구분

Environment1.39 `coasts`가 명시적 지면·구역·소유자·프레임·안정적 해안 점 ID와 수위·해변·해저·파도 입력을 소유한다. 기존 Environment/City·계획·부분 갱신·PreparedEnvironment·결합 Transaction·Blender Adapter·환경 미리보기와 modal monitor를 재사용했다. 별도 저장/배치 권위를 추가하지 않았다. 0.8.264 리더는 새 문서를 정확히 보존하며 읽기 전용으로 처리한다.

육지·해변·얕은 해저·외해의 연속 단면, 실제 해안에서 자른 물 영역, 유한한 거품 띠와 metre-space UV를 생성한다. Scene Time Geometry Nodes가 실제 정점을 변형하고 거품 재질에도 시간을 전달한다. 애니메이션풍과 사실적 표현은 해상도·파도 조합이 달라 합성 없이도 형상 차이가 있다. 파도만 바꾸면 지형 타일을 다시 만들지 않는다. 파고/깊이·소유권·기존 보호 대상·실제 사용자 메시/UV/GN 편집을 검증한다.

일반 generator·UI의 일곱 환경 게이트는 그대로다. C 개발 UI는 별도 시험 프로세스에서 명시적인 `_development_regions` opt-in을 사용했다. 이 값은 파일에 저장하지 않으며 시험 파일 재열기만으로 일반 환경이나 UI가 활성화되지 않는다. 사용자 Blender에서는 이 집합이 비어 있음을 확인했다.

증거 루트: `D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/compositing-bundle`.

- 순수5개: 단면 접지·최대 파고·영역 면적·면 방향·UV·결정성·ID·잠금·미지 데이터·이전 리더 보존. 중간 API 형상 소스 `b24c607e6137b88a2e5296bb9db29ce9e2c209167f04a94ba2e960eb204165d7`의 native1개와, 편집 연결 소스 `526e85af35ea818b3a5fe6d9501faa9086f933b525624b298d13ce8863c652da`의 native2개를 구분한다. 최종 전수 시험으로 합치지 않는다.
- 설치0.8.265 소스 `2eee1c057e1d2708b446baf9e6189012cfa71013f8be180c55ae7ce1b190d14d`, 469파일. ZIP `d7baeffc2b90ba3411daa5f6f738420549a3ed76b7c198d66118d9154a2508a4`. stage/reload/user-preservation0265에서 실제 설치 폴더의 모든 로드 모듈과 source/install/ZIP 집합·바이트 일치를 확인했다.
- `ui-coast-265`: 별도 비입력 Win32 데스크톱의 실제 `window.event_simulate` 입력. 시작 설정/팝업 종료 후1003/1004 명시적 해안 선택,1005 LOAD,1006 해변6.5,1007 미리보기,1008 취소,1009/1010 과도한 파고2 차단,1011 취소,1012 파고.3,1013 미리보기,1014 확정,1015 Undo,1016 Redo,1017 CtrlS. 입력 단계 수를 독립 시험 수로 바꾸지 않는다. API 시험 장면 준비와 제품 UI 입력은 별도다.
- `UI-proof.json`: 취소와 차단 후 raw/계획/전체ID exact. Undo 원래 raw/계획, Redo 확정 raw/계획 exact. 안정적 coast/point/scope ID·미지 데이터·수정하지 않은 RNA 표시 필드의 원래 double을 보존했다.
- `mcp-render-proof.json`, `mcp-whole.png`, `mcp-near.png`: 실제 설치본에서 MCP 요청으로 Eevee512×320 전체 frame1/근접 frame120 렌더. 카메라 준비는 API이며 UI 작업으로 분류하지 않는다. 렌더 후 raw/계획 exact.
- `coast-reopen-265/result.json`: 실제 UI가 저장한 `Sea.blend`를 새 설치본 프로세스에서 재열어 raw/계획/참조·소유권·미지 데이터·실제 UV/GN을 검증했다. 일반 환경 차단 유지, 실제 수위 변경 후 취소·PERSIST 실패에서 raw/계획/전체ID exact. 표본 SHA `1faa79916230367c00ca94df3895032d68bba4169a88e0a6849a14447e1fd244` 동일.
- `coast-realistic-265/result.json`: 별도 실제 사실적 GN의 frame1/60/120에서7,605 정점 검사. Python 단면 계약과 native 변형 최대오차0.000001735m. Cycles320×200/64samples/denoise off의 명시적 집중 렌더와 저장. 전체 D 품질/120프레임 렌더나 정식 p95가 아니다.

UI 종료 명령의 MCP TCP 응답은 timeout으로 기록됐다. 별도 lifecycle 영수증은 job/draft/preview/handler0, launcher native exit0/desktop handle closed 및 사용자 입력 데스크톱 Default 유지다. 종료 명령을 반복하거나 UI 전체를 다시 돌리지 않았다. 사용자26532 장면1/오브젝트0/World·선택·미저장·모든ID exact, 사용자 저장·재열기없음. 현재 quit6199…555a 동일, 과거b696 손실 미복구. 임시 시험 프로세스·자원 임대는 종료됐다.

**미완료 요구:** 보호 대상/마을과의 해안 공동 편집·자원 묶음/기존 다른 환경과의 합성 및 C 전체 표현 검증은 아직 구현·통합 검증을 이어가야 한다. 현재 개발 단면은 로컬 지형 격자에 맞춘 직선이고, 임의/복잡 해안 일반화와 구분한다. 해저 아래의 투명한 광학 표현·원경·자연스러운 연결과 기타 C/D 품질은 최종 통합 기준으로 남긴다. A/B1/B2/C/D·완전F/W/M·D120 통과를 뜻하지 않는다. 이전 성능/HDR/native GPU 화면 표시 미통과를 유지한다.
