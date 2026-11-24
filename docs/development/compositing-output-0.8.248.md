# Captured output colors and optional connector independence — 0.8.248

MCP를 활성화하지 않은 Blender에서도 새 고정 프레임 합성을 재열어 사용할 수 있다. 캡처 당시의 출력 색 설정을 고정 입력에 저장하고, 원본 또는 현재 뷰 설정과 혼동하지 않는다. 원본 재질·장면·조명은 수정하지 않는다. 전체 B2/A–D 완료가 아니다.

## 구현

- 출력 관찰3은 미지정 runtime RNA getter를 호출하거나 기본값을 권위 설정으로 넣지 않는다. 명시적으로 지정한 값(기본값과 같은 값도 포함)은 계속 관찰한다. Schema가 사라진 명시 설정은 조용히 수용하지 않고 차단한다. 원시 확장 데이터와 실제 제공자 설정은 보존한다. 기존 관찰1/2 바이트·판정은 그대로다.
- Native color temperature/tint, display/view/sequence 색 설정을 캡처 입력3에 고정한다. 파생 RGB whitepoint를 다시 setter로 넣지 않아 정확한 native 파라미터를 유지한다. display→transform→look 순서를 지킨다.
- SceneLook1.6 / 합성1.4 / 캡처 영수증1.4 / 준비 입력3. 이전1.5 문서는 읽기 중 수정하지 않으며 실제246 리더는 새 문서를 read-only로 보존한다.
- 미리보기·재캡처는 고정한 색 파라미터를 사용하고 취소/실패 스냅샷은 이전 색 설정을 복원한다. 출력 색 커브 미지원은 파일 할당 전에 차단한다. 기존 같은 장면 경로의 지원 범위를 줄이지 않는다.
-248은 캡처한 전체 색 설정과 실제 출력을 추가 대조한다. 일반 RNA presentation 필터가 제외하는 시퀀서 name도 직접 수정으로 검출한다.247 해시 형식을 바꾸지 않는다. 이전 입력2에 기준이 없는 시퀀서 값을 다르게 덮으려는 전환은 대상ID/이유로 차단한다.

## 검증 출처

-247 후보 순수17: 실제246 이전 리더 read-only,1.5 읽기 호환, 준비 입력3 버전, 결정성/ID/미지 데이터/입력 계약. Core 두 파일은248과 동일하다.
-248 후보 native4: 선택 도구 등록/해제와 미지정 getter 비실행, 명시 default·float32 편집 탐지/재등록 값 유지, 정확한 native CCT/tint/gamma 복사, 고정 입력의 색 사용과 취소 복원·시퀀서 편집 차단. 실행 후보의 전체 런타임 SHA는 설치248과 같다. 등록 RNA를 ID.items로 읽거나 원래와 같은 시퀀서 이름을 부적합 변경으로 고른 초기 fixture 오류는 보존한다.
-247 설치 실제 UI6기능 시퀀스:703/704/708/709/710/711. 모드 선택·실제2단계 캡처·확정·Undo/Redo·CtrlS. 시작·관찰·스크롤과 독립 시험 수를 구분한다. 제공자 AVFX2.5.26,4250.25K/tint17.125/exposure.25/gamma1.1은 API 시험 준비이고 UI 조작이라고 세지 않는다.
-247 MCP 실제 렌더 mcp-captured-color.png, 실제 저장 Compositing.blend, MCP RNA를 등록하지 않은 새 프로세스에서 raw/plan/색/packed/참조 재열기 통과.16px 고정프레임 교정이다.
-248 실제 설치본이247 UI 표본을 MCP 없이 읽는다. 실제 시퀀서 편집을 차단·보존하고, 강제 persist 실패와 변경된 색 미리보기 취소에서 raw·색·노드·전체 inventory를 정확히 복원한다. 준비 입력 색을 바꾼 표본은 검증된 linear plate 재사용 API fixture이며 새로운 UI 캡처가 아니다.
-248 별도 synthetic legacy 입력2 시험은 미기록 시퀀서 override의 덮어쓰기를 차단하고 원시 문서/노드/자원을 보존한다. 과거 파일의 실제 실행으로 부풀리지 않는다.

## 남은 범위

기존 관찰1/2 문서는 원래 등록 환경에서 검증한다. Source CurveMapping과 시퀀스는 미완료다. 등록된 사용자 건물 재질의 중첩 opaque 그룹은 현재 캡처에서 차단되므로 다음 필수 공존 경로로 진행한다. 필요한 투명/볼륨/가림·관련 배경 경로, Eevee 투과 오차, 애니메이션·전체F/W/M 및 A–D는 미완료다. 임의의 복잡한 다중 굴절 자동 분리는 원래 제외이며 미지원 전체를 새 요구로 늘리지 않는다. 성능 미통과와 다른7환경 비활성 조건은 유지한다.

## 설치·보존

실제 설치 C:\Users\pllop\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons\building_creator, 사용자 Blender26532의 __file__/전체 로드 모듈 출처와 소스/설치/ZIP446파일 일치.

소스 SHA256 ec7055935b12e7624ef98380fc97c5b890f6e205e6e684f73173815ff3041d6e
ZIP SHA256 31fadc9f86106639e3a7f1e7a5ffe33c16210a7bb169771bebc48a75ef2b364d

user-preservation-0248.json: 사용자 장면1/오브젝트0·선택/World/설정/미저장 상태 정확 유지, 사용자 파일 저장/재열기 없음, 시험ID0. 모든 private 프로세스 종료/임대 반납. quit.blend6199…555a 동일. 과거b696 손실은 미복구 상태로 보존한다.
