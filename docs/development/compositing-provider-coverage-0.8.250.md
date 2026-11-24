# 기존 중첩 재질과 실제 볼륨 가림 연결 — 0.8.250

249에서 실제 AVFX2.5.26의 ShaderNodeGroup 가림 차단을 재현했다. 기존 사용자 건물 재질 자원 경로의 이 결함을250의 별도 준비 프로세스에서 해결한다. 외부 애드온 파일·사용자 프로세스·미리보기 플래그를 바꾸지 않는다.

## 지원 계약과 이번 묶음

승인 합성 조항의 환경→배경 보정→VFX 본체/투과/발광→전체 보정→출력과 실제 표면/반투명/볼륨/가림을 유지한다. 기존 Asset의 중첩 불투명 재질을 처리하는 데 필요한 경로만 확장한다. 임의 모든 재질·복잡한 다중굴절은 목표가 아니다.

실제 제공자는 foreign surface를 볼륨 패스에서 coverage만 남긴 holdout으로 바꾼다. BC는 원본 Surface를 실제 인스턴스 입력으로 검사하여 coverage=1, Volume 없음이 확정된 선택 배경에만 native opaque 입력을 제공한다. 실제 제공자가 그 입력의 holdout과 보조 Scene을 생성하고 렌더한다. 색을 계산하는 원본 Shader는 교체하지 않는다. 선택 볼륨 자체의 keep_volume 경로는 원래 구현으로 전달한다.

알 수 없는/미세하게1이 아닌 Alpha, transmission/refraction/holdout/volume은 proxy 할당 전에 차단한다. native provider 함수 계약을 확인하고 context 종료/실패에 원래 함수로 복원한다. Proxy는 실제 provider entry의 자원 목록에 등록하며, 실패 시 그 목록으로 정확히 정리한다. 사용자 프로세스에서는 실행을 차단한다.

완료 조건은 이 경로의 실제 UI 캡처·확정·Undo/Redo·저장/재열기, 원래 전체/보조 장면과 실제 렌더 대조 및 원본 재질 보존이다. 아래 근거로 이 묶음을 닫고 다음 필수 시퀀스/애니메이션 흐름으로 진행한다. 전체B2 완료가 아니다.

## 실행 근거

- 새 native4: 후보249 메타데이터 SHA2df7afa5d05aaa45765cb063e5a172fefc5394a60e0c793c890a8d0b58db389f. 실제 provider의 단순 원본과 group proxy의 가림 coverage1 일치, alpha/volume 할당 전 차단, 실제 볼륨 대상 무변환, 주입 실패 함수/자원 복원.3통과 후1 fixture의 native Value-link 가정만 고쳐 해당1통과. 설치250은 버전 메타데이터만 다르다.
- 설치250 실제 숨김 UI:1003/1004/1007/1008/1009/1010/1012 모드/캡처/확정/Undo/Redo/CtrlS/렌더. API로 시험 원본/재질을 준비한 작업, 시작·관찰·스크롤을 별도로 기록한다. OS 포커스·입력 없음.
- 실제 AVFX2.5.26 표면2종/연기와 nested 배경,96x96 고정20프레임. 캡처7장면+보조1+합성2. provider-preparation.json에 원본 재질 SHA와 coverage1·함수복원 증거를 기록한다. 원본 재질이 provider 초기화 후 기준과 정확히 같고, 실제 float32 Alpha 편집이 검출된다.
- UI 결과 PNG와 EXR 보존. 별도 callback-free 공장 프로세스에서 동일한 immutable 원본 전체 Scene과 실제 보조 Scene을 다시 렌더했다. 중립 결과와 RGB/Alpha 최대 차이 모두0. 현재 고정프레임 물리/연결 근거이며120프레임·전체F/W/M·정식 성능 근거가 아니다.
- 새 프로세스 재열기: raw/plan/packed/native 참조·색·모든 저작 노드/입력/링크/기타 사용자 데이터 동일. 실제 provider가 `_avfx_emission_signature`의 메모리 포인터 캐시만 새로 만들며, 실제 `_material_signature`와 정확히 일치한다. 전체 SDK바이트 동일로 주장하지 않는다. 제품 observer/SDK/검증을 바꾸지 않았다.
-249 실제 실패, 초기 fixture 기준 오류,250 재열기에서 캐시까지 바이트 동일이라고 가정한 실패와 진단을 보존한다. 이전248 실패/취소·246/247 제공자 UI 근거는 재사용하며 실행 소스를 합치지 않는다.

## 설치·보존·다음

448파일 소스/실제 설치/ZIP 동일. 사용자26532의 설치 __file__/전체 모듈·장면1/오브젝트0·World/설정/선택/미저장 상태 exact. 시험ID0, 모든 private 프로세스 종료/임대 반납. 사용자 저장/재열기 없음. quit.blend6199…555a 동일, 과거b696 손실 미복구.

설치 `C:\Users\pllop\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons\building_creator`

소스9e220c6f8580d81702ea67d431b793cf43067f3d7b09dbb5ad4d525da4eec3a6

ZIPc460b8d906346c4311baab543bb7913ba46b492108ea856e5068ea5f32d627f5

다음은 명시한 프레임 범위의 캡처·시퀀스/애니메이션 출력이다. HDR/배경EV 사례와 최종 전체Gate, 나머지A–D 요구는 그대로 미완료다. 임의 그래프 추가 일반화·관련 없는 성능 재측정으로 이 단위에 머무르지 않는다. 다른7환경은 기존 활성화 조건을 유지한다.
