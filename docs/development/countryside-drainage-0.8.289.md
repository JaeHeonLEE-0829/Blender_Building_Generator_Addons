# 기존 배수 편집과 경작지 공존 — 0.8.289

시골의 두 배수로는 기존 Environment water_nodes/water_edges의 CHANNEL이다. 기존 수계 UI로 구역·구간·연결점을 명시하여 폭·깊이·강변·흐름·출구 수위를 편집한다. 별도 배수 권위나 새 수문 계산을 만들지 않았다. 기존 필지·보호 대지·농로·농가·동결 식생을 자동 변경하지 않으며 경작 침범과 역경사는 차단한다.

변경 경로 집중 native2와 실제 UI44입력 요청은 source288 `be2297cfb720eb2601e2e350cef22a0e2995a71dc97dc14ad1e8ca6e84efa42f`에서 실행했다. 실제 전환·경작 편집·농가2채 표본을 그대로 열고 기존 배수로를 선택했다. 폭1.05m·깊이0.55m·강변0.7m·흐름0.45의 취소/확정/Undo/Redo, 출구 -0.45m 편집, 역경사0.1m 차단/취소와 CtrlS를 수행했다. native 집중 시험에서는 경작 침범, 실제 변경 이후 취소·최종PERSIST 실패의 raw4/전체자원/관찰서명 복원을 확인했다. 기존 parcels/sites/roads/vegetation/City 값은 정확히 보존했다. 입력 횟수는 독립 시험 개수가 아니다.

같은 UI의 좁은 패널에서 차단 이유와 전체 ID가 잘리는 실패를 `ui-countryside-drainage-288/ui-1041.png`에 보존했다. 289는 기존 폭 기반 wrap만 재사용한다. 문서·계획·형상·트랜잭션 변경은 없다. 해당 실패 부분만 실제UI9요청으로 다시 확인했다. `ui-drainage-display-289/ui-1004.png`는 전체 이유/구간 ID, `ui-1005.png`는 영향을 받는 연결점과 구간의 전체 ID다. 취소의 네 raw 값과 모든 자원 포인터는 일치한다.

증거 루트 `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle`의 `current-validation.json`과 `validation-checkpoint-0289.json`에 출처·원시 기록 해시를 연결했다. source288 MCP전체/근접2장과 최종289 근접1장은 출처를 구분한다. 최종 `ui-drainage-display-289/Drainage.blend` SHA256 `a68b28d05f0b0d4fa4bef201219202b8f7ed320cbb898e9dc7a51ea7daabdae3`를 새 설치 프로세스에서 재열어 raw4, 계획 ID/재생성 해시, 실제 물/작물 접지와 Blueprint Text·원본·건물·site 참조를 확인했다. 파일은 재저장하지 않았다.

최종 설치0.8.289의 실제 전체 모듈 출처와 소스/설치/ZIP488파일 집합·바이트가 같다. 런타임 SHA256 `e80dfe293fbcacc19a23d24a37d960090e81a6ef20e07f2ddd193306bfb21257`, ZIP SHA256 `a01d398242804c066b981b0f5ed4c9b13069ac8872929a86ebd2d41bad45d529`. 사용자 실행5.2.3과 별도 시험5.2.4는 구분한다. 사용자 장면1/오브젝트0·모든 자원/World/설정/선택/미저장 상태 exact, 사용자 파일 저장·재열기와 OS 입력/focus 변경0이다. private 종료0/입력 desktop 비선택/초안·핸들러 잔존0, 현재 quit6199…555a 유지다. 과거 b696 손실은 미복구다.

일반 일곱 환경은 기존 게이트를 유지한다. 이번 표본은 F/W/M이나 C 전체 완료가 아니다. 경작 줄 방향, 수로 전면 필지/건물 작성, 수목 띠 간격, 자원·혼합 환경·최종 외형과 나머지 A–D/HDR/120프레임은 필수 미완료다. 기존 성능 실패도 유지한다. 다음은 기존 경작 확장의 명시적 줄 방향 편집이다.
