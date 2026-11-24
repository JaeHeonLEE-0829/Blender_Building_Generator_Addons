# 비활성 계곡 개발 모듈

`generators/valley.py`는 새 Environment 문서에 실제 사면 지형·두 상류·합류·명시적 낙차·하류·출구와 로컬 식생을 작성한다. 기존 지형 strokes, water_nodes/water_edges, vegetation이 유일한 권위다. 시드 선택은 새 문서/객체 ID를 사용하지 않는다. 표현은 합성 전부터 사면의 반경·높이가 다르다. 공개 형식은 기존 Environment1.37/식생6/수계1.1을 사용한다.

일반 generator/서비스/UI의 거주지 전용 게이트는 유지한다. 별도 개발 호출에서만 `_development_regions=('VALLEY',)`를 명시하고 같은 EnvironmentService → PlanDiff → ChangeSet → Transaction → Blender Adapter를 사용한다. 프레임 투영·이전 계획 seed에도 이 명시적 개발 선택이 전달된다. 다른 여섯 비거주 환경은 이 개발 옵션으로도 생성하지 않는다. 일반 사용자용 일곱 환경은 모두 비활성이다.

증거 루트: `D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/compositing-bundle`.

- 최초 후보 `3f9e3caff4864a6163dc07228b6822ed380b690a90d0d139e8af08d0171e4359`: 순수3개 및 `valley-candidate-263`의 native1개. 한 native시험 안에서 실제 메시/UV/접합 reconciliation, 흐름 편집, 실제 변경 후 취소, PERSIST 실패, 직접 메시 편집 보호와 저장을 검사했다. 주장하는 독립 시험 수는1개다.
- 설치0.8.263 `a0f59c020b0fa09d15d6e21edb3d977a0a40526f57401c9299d654561a0a42b4`: 기존 거주지 계획 seed/국소 의존성/식생 난수 스트림의 집중 회귀3개. `valley-installed-render-263`은 실제 설치본 재열기·MCP 전체/근접 렌더이며 낮은 하류 수위와 높은 기본 지형의 시각 결함을 발견했다. 시각 통과로 쓰지 않는다.
- 수정 후보 `8ba4704b66f621111eb554c44ffd4448bae569ca5547e79e89e335ff50bae5fc`: 지형/수위를 새 초안의 종단 기울기에 맞추고 능선과 물길을 분리했다. 수정 순수3개 및 `valley-candidate-264` native1개 통과. 물리 접합·충돌·품질 조건은 바꾸지 않았다.
- 설치0.8.264 `790bb1156e50288c24beb3e3386896df80ea5848102476fc5bf4a719806b21c7`: `valley-installed-render-264/result.json`의 별도 프로세스 재열기, raw/계획/형상 reconciliation, persisted plan hash 재사용, frame1/120의 실제 Scene Time 필드 변화와 MCP가 요청한 전체·근접 Eevee512×320 렌더. MCP는 사용자 Blender의 TCP 전달만 사용했고 시험·렌더는 별도 BG 프로세스에서 실행했다. 사용자 입력/화면 전환은 없었다. 이미지·API 증거를 실제 UI 입력으로 분류하지 않는다.

두 설치본의 실제 모듈 출처와 source/install/ZIP 바이트 확인은 stage/reload264 기록에 있다. 최종 설치459파일/ZIP `b93a3dfcff7eebb788860b92165d98eb69d375ccc971ab30f4eaacbc7aa95698`. 사용자26532 장면1/오브젝트0/World·선택·미저장상태와 모든ID exact, 사용자 저장/재열기없음, 현재 quit6199…555a 동일. 개발 프로세스와 임대는 종료됐다.

초기 dense 형태 버전을 이전 자원 버전으로 검증한 오류, 생성 후보의 식생 반경 제외 부족, 일반 게이트가 개발 생성도 차단한 결과는 개발 실패로 보존한다. 기존 식생/사용자 데이터를 삭제해서 해결한 것이 아니라 새 초안의 후보 생성과 명시적 비활성 개발 경로를 수정했다.

**남음:** 계곡 일반 UI·직접 편집 통합·확장된 절벽/젖은 암석·표현 품질, 바다 실제 모듈과 나머지 C, B2 HDR 배경EV1 오차, 통합 B 게이트 및 D120/완전F/W/M. frame1/120 두 시점 필드 검사나 단회 렌더 시간은120프레임 렌더/정식 p95가 아니다. 과거 성능 실패와 native GPU 커브 표시 제한을 유지한다.
