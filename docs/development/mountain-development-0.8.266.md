# 0.8.266 — 비활성 산 환경과 기존 생성 UI

기존 Environment 지형 strokes에 능선 다섯 개, 기존 도로의 안정적 9점·8구간 등고 산길, 고도/경사별 수목대와 기존 암석 자원을 구성한다. ANIME/REALISTIC은 컴포지팅 전 능선 형상이 다르다. 새 권위 모델이나 저장 형식은 만들지 않는다.

별도 개발 프로세스의 명시적 opt-in에서만 기존 환경 패널에 계곡·바다·산 초안 선택을 노출한다. 기존 지면 확인과 원본 보존, 블록아웃·확정·결합 Environment/City 트랜잭션을 재사용한다. 일반 일곱 환경 활성화 조건은 그대로다. 초기 개발 생성 중 취소·오류는 작업 잠금을 해제하고, 빈 City1.2를 함께 게시한다. 이 빈 도시 게시 변경은 개발 초안에만 적용하며 기존 거주지 생성 동작을 넓히지 않는다.

증거 루트는 `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle`다. 순수 산 2개, 세 모듈 생성/취소/ID/paired publication 및 실패 2개는 중간 소스에서 실행했다. paired publication 조건을 개발 초안으로 한정한 최종 실질 수정 뒤 해당 실패 시험 1개가 통과했다. source는 각각 `development-start-266/result.json`, `development-start-narrow-266/result.json`에 보존하며 모두 최종 소스 시험이라고 합치지 않는다.

설치266 source `031f80c0d58cce1a8a8860bd5a79e1be51e8f4b7290f87e7d443ae839ef545d6`, ZIP `47f5fc31c159bcca811521cce0a5b9901655410744a2273e62d7d513ccfdce99`, 런타임470개 일치. `ui-mountain-266`은 API로 빈 시험 장면·카메라·조명만 준비했다. 실제 UI에서 산 선택→96m 입력→미리보기→취소→다시 미리보기→확정→Undo/Redo→CtrlS를 수행했다. 15개 입력 요청은 독립 시험 수가 아니다. 준비 전에는 권위 환경/도시 문서가 없다. 취소 전체 ID 목록, 미리보기/확정 문서·ID, Undo 문서 없음, Redo raw 문서·계획 exact를 검사했다.

MCP 실제 Eevee 전체·근접 렌더는 `ui-mountain-266/mcp-whole.png`, `mcp-near.png`다. 실제 산길 메시116정점과 실제 지면40점 대조에서 중심선 지면 간격0.0599973–0.0600011m, 지형36타일, 수목92/수풀82/풀76/암석150개를 기록했다. `Mountain.blend` UI 저장 표본을 새 설치본 프로세스에서 재열어 문서·참조·소유권을 대조했다. 실제 변경 후 취소와 PERSIST 실패의 raw 문서·계획·signature·전체 ID 복원, 직접 메시 편집 탐지, 기존 산길 폭 편집을 확인했다. 선택 사항인 `bc_city_plan`을 필수 키로 읽은 첫 재열기 검사 도구 오류는 보존하고 해당 지점만 수정한 `mountain-reopen-resume-266/result.json`을 최종 근거로 사용한다.

`user-preservation-0266.json`은 사용자26532 장면1/오브젝트0/World·설정·미저장·자원 exact와 quit6199…555a 보존을 확인한다. 사용자 파일은 저장·재열지 않았다. 시험은 비입력 Win32 desktop에서 실행하며 OS 입력·focus 변경이 없고 종료·임대·미리보기 핸들러 잔존0이다. 과거 b696 복구 파일 손실은 미복구로 유지한다.

산의 최종 자연 외형, 여러 환경·마을·자원 묶음·편집 통합, 전체 C/D 품질과120프레임은 미완료다. 계곡/바다의 나머지 필수 통합과 HDR 미통과도 유지한다. A–D 전체·완전 F/W/M·정식 성능 통과를 선언하지 않는다. 다음 작업은 기존 기반을 재사용한 시골 모듈이다.
