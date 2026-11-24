# 새 시골 초안의 수목 띠 간격 — 0.8.291

기존 시골 생성 UI에서 새 초안의 수목 띠 간격4.5–24m를 명시한다. 두 띠를 같은 지면/프레임에 배치하고 원래 수목 형태·변형·크기·회전 규칙으로 기존 frozen_points에 확정한다. 미리보기는 실제 수목 수와 간격을 표시한다. 크기·간격 입력이 바뀐 오래된 미리보기는 확정하지 않는다. 간격을 생략한 기존 생성 호출은 원래 두 띠의9개씩 위치 산술과 모든 변형 값을 정확히 유지한다.

선택한 간격으로 새 띠의 점을 생성할 뿐 기존 수목을 다시 배치하지 않는다. 생성 후에는 기존 식생 추가/제거/교체 브러시와 개별 수정/잠금을 사용한다. 새 전체 띠 재간격 도구를 구현한 것으로 표시하지 않는다. 선택 간격을 기록하는 `org.buildingcreator.countryside_creation` 1.0.0은 `draft_only`의 비실현 작성 기록이며 실제 위치/변형/ID 권위는 기존 frozen_points와 보호/제외 ledger다. 이 작성 기록을 바꿔도 기존 수목을 재생성하지 않는다.

기존 Environment/City/Blueprint, 블록아웃→PlanDiff→ChangeSet→결합 Transaction→Adapter를 재사용한다. 잠금·사용자 수정·제외/제거 기록·미지 데이터는 그대로 보존한다. 수관과 지정 범위를 만족하지 않는 간격은 이유를 표시하고 차단하며 수목을 줄이거나 축소해 대체하지 않는다. 수목 수 차이는 사용자가 지정한 실제 간격의 결과이며 F장면이나 성능 통과를 위한 구성 축소가 아니다.

증거 루트 `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle`의 `current-validation.json`/`validation-checkpoint-0291.json`에 원시 기록 해시를 연결했다.

- 순수6은 미리보기 수목 수 표시 보완 직전 source `b9b6c4594759339af92ec1c3436f753e1353acf29313b3f06e9b72e57d433f90`에서 통과했다. 새간격3/직접영향 시골3이며 기존290 ZIP과 원본 수목 전체 값을 비교했다. 결정성·범위·잠금/수동 수정/제거/미지 ledger의 비재생성을 포함한다. 이후 생성/트랜잭션 변경은 없다.
- 최종 native3: 실제12개 수목/농가/작물 생성, 농가 원본 실체화 후 최종PERSIST 실패의 raw4/전체자원 복원, 간격 변경 후 stale 미리보기 확정 차단이다.
- 실제UI16입력: 별도 빈 장면·카메라/World/태양만 API로 준비했다. COUNTRYSIDE 선택→128m→간격12m→미리보기12개 확인→취소→확정→Undo/Redo→CtrlS를 실제 입력으로 수행했다. 미리보기/확정의 환경·City 문서와 ID가 같고 취소의 raw4/모든 포인터, Undo/Redo의 raw4/자원 개수가 일치한다. 입력 요청은 독립 시험 개수가 아니다.
- 최종 MCP Eevee 전체/띠 근접2: `ui-countryside-treebelt-291/mcp-whole.png`, `mcp-near.png`. 실제 GN 입력 점12개(띠마다6개)의 위치·크기·회전·변형을 원본 값의 정확한 float32 표현과 대조했다. 농가1/경작4/작물1,680/배수2/지형64타일 표본이다. 전체 품질/성능/F/W/M 통과가 아니다.
- `ui-countryside-treebelt-291/Countryside.blend` SHA256 `aea854c0166d78bce39ecededb8a4b982db0cf9afaab34ee827078719e00ee52`를 새 설치본 프로세스에서 재열었다. raw4·계획 ID/재생성 해시·물/작물·실제 식생 점/속성·Blueprint Text/원본/건물/site 참조와 표본 바이트를 유지했다.

실제 설치0.8.291의 전체 모듈 출처는 Blender5.2 사용자 설치 폴더이며 소스/설치/ZIP488파일 집합·바이트가 같다. 런타임 SHA256 `2205a2cd6e51f90c2af16d0278fac27aefdc5e46edd7f4f3cca4866a0418d7ae`, ZIP SHA256 `ff91ca5ba2cf3b9abe26cc19db40f0b7b48a72e576364ffa64e534cb145e51a7`. 사용자 실행5.2.3과 별도 시험5.2.4는 구분한다.

사용자 장면1/오브젝트0·World/설정/선택/미저장 상태/모든 자원 exact, 사용자 파일 저장·재열기/OS 입력/focus 변경0이다. private 종료0/입력 desktop 비선택/초안·핸들러0, 현재 quit6199…555a 동일이다. 과거 b696 손실과 성능 실패는 보존한다.

수로 전면 필지/건물 작성, 전체띠 공동 재간격, 시골 자원·마을·혼합 환경과 최종 품질, 나머지 C/HDR/D·전체 A–D/F/W/M/120프레임은 미완료다. 일반 일곱 환경 활성화 조건은 유지한다. 다음은 기존 필지/site/진입 권위를 재사용하는 명시적 수로 전면 기능이다.
