# 중첩 불투명 재질과 분리 합성 — 0.8.249

실제 Surface에 도달하는 경로만 검사한다. 그룹의 표시 이름 대신 실제 소켓 identifier와 그룹 인스턴스 입력을 따라간다. 같은 공유 그룹을 Alpha1과0.5로 사용한 경우를 구분하고, 정확히0/1인 Mix 분기와 native mute 우회를 처리한다. 색·노멀 입력을 Surface closure로 오인하지 않는다. Alpha/Transmission의 미세 편집과 판단 불가능한 입력, 투명/굴절/holdout/볼륨 배경은 차단한다.

Blender5.2의 내부 Weight 소켓은 unavailable/disabled, default0이다. 사용자 불투명도 입력이 아니므로 그 값을 Alpha0으로 취급하지 않는다. 사용 불가 Weight에 직접 연결한 경우는 차단한다. 최초 후보8개 실패와 실제 소켓 진단을 보존한다. 허용오차 완화 없음.

Core/Generator·문서/계획·ID/시드/ChangeSet 형식은 바꾸지 않았다. 검사는 원본 재질과 그룹을 쓰지 않으며, probe는 별도 Material만 복사한다. 기존 material_resources capture/realize를 재사용한다.

## 실제 근거와 한계

- 집중 native8: 248 메타데이터 후보 SHA c980b443189238e2b921dd5003e0f76b693b20c0f3834f1a535ecb64917f7b9e. 설치249는 __init__ 버전만 변경. 중첩/인스턴스·float32·mix/mute·색 그래프·자원왕복·원본 및 실패 할당 보존 검사.
- 설치249 실제 UI: 별도 숨김 Blender의 native event_simulate, OS 입력/포커스 조작 없음. 정적 opaque/transparent/volume VFX와 자원왕복한 중첩 배경을 API로 준비.903/904/907/908/909/910/914에서 모드/캡처/확정/Undo/Redo/CtrlS/렌더. 시작·관찰·스크롤·오클릭911/취소912를 독립 시험 수로 세지 않는다.
- 실제 캡처7scene+2compositor,96x96. 원래 FULL과 중립 결과의 RGB/Alpha 최대 차이 모두0. 원본 material record와 raw/plan/ID 정확 유지. 미리보기 중 nested Alpha .99999994 편집 검출. actual PNG와 EXR·Compositing.blend 보존.
- 새 프로세스: MCP/AVFX 미등록 상태에서 문서·계획·packed/native 참조·색·중첩 재질 정확 재열기. 이전248 실패/취소와246/247 actual-provider 증거는 출처를 구분해 재사용.
- **미통과:** 실제 AVFX2.5.26은 volume occluder `_EmissionGraph.closure`에서 ShaderNodeGroup을 거부한다. ui-materials-249의 실제 실패·진단을 보존한다. 초기화 전 material fixture와 초기화 후 source를 비교한 보존 주장도 통과로 쓰지 않는다. 외부 애드온 파일/플래그나 볼륨을 생략하지 않았다. 해당 조합의 안전한 coverage 연결이 다음 의존성이다.
- 렌더 도구의 첫 EXR 내보내기는 Render Result를 소유하지 않는 새 Scene을 지정해 실패했다. 이미 완료한 UI 렌더를 원래 소유 Scene으로 내보내고 설정을 정확 복원했다. UI/전체캡처를 다시 실행한 결과로 바꾸지 않는다.
- **기록 정정:**247 실제 UI fixture/plate 참조도96x96이다. 이전248 설명의16px는 별도 작은 진단과 혼동한 기록 오류다. 과거 실행 출처나 실패는 바꾸지 않는다.

## 설치·보존

447파일 소스/설치/ZIP 동일, 실제 사용자26532 설치 __file__/전체 로드 모듈 검증. 설치 경로 `C:\Users\pllop\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons\building_creator`.

소스86b438bc5fcc0debd2d5e1dd208d195d6b9958b054bbe357e7f564bbf8f27a01

ZIP5a004eee3ef23eb7b4c38e37fce7173f62636748238928388c86717eb8c7249a

user-preservation-0249.json: 사용자 장면1/오브젝트0·World/설정/선택/미저장 상태 정확 유지, 시험ID0. 사용자 파일 저장/재열기 없음. 모든 private 프로세스 종료·임대 반납. quit.blend6199…555a 동일, 과거b696 손실 미복구.

A–D/전체B2/F/W/M 미완료. HDR 투과·배경EV 오차, 시퀀스/CurveMapping, 나머지 승인 요구와 과거 성능 실패를 유지하며 계속한다. 다른7환경은 비활성이다.
