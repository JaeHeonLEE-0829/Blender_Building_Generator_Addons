# Actual provider isolated compositor — 0.8.246

실제 AVFX2.5.26의 표면·연기와 기존 후속 합성을 고정 프레임으로 캡처하고, 배경 보정을 독립 결과 Scene에서 미리보기·확정·렌더·Undo/Redo·저장할 수 있다. 실제 UI와 새 프로세스 재열기는 동일한 등록 RNA 설정 환경에서 검증했다. 전체 B2 또는 A–D 완료가 아니다.

## 구현

- 제공자의 실제 준비를 별도 직계 자식에서 수행한 뒤 불변 스냅샷을 기록한다. callback 없는 두 번째 자식이 주7패스·보조1패스·합성2패스를 실현한다. 사용자 프로세스의 제공자 callback을 해제하거나 preview/task 플래그를 오용하지 않는다.
- 최종 꼬리와 packed 이미지, 실제 기본 Shader 커브 참조를 내용·경로·NativeID 검증 후 전달한다. SceneLook1.5/합성1.3/준비 입력2. 이전 문서는 읽기 중 수정하지 않으며239 리더는 새 문서를 read-only로 보존한다.
- 제공자의 출력 기본값은 원본 스냅샷을 쓴 뒤 private 새 Scene에서 완성한다. RNA 목록·하위 그룹·null ID 포인터를 정확한 native 자료형으로 복원하고, setter callback이 사용자 원본을 바꾸지 않게 한다.
- 원본 Scene 대신 카메라/World/3D 오브젝트 없는 소유 결과 Scene을 기존 Transaction에서 관리한다. PRE→기존 꼬리→GLOBAL 순서를 유지하며, 곡선·설정·미지 속성·실제 참조의 변경 검사와 렌더 전 검사를 유지한다.
- 제공자 미리보기의 음소거 보조 노드는 원래 상태 전체를 계속 관찰한다. 최종 렌더용 layer/mute/frame/camera 검증은 private 제공자 준비 후 엄격하게 실행한다. 정적 경로의 검증은 바뀌지 않았다.
- 취소/실패/교체 시 결과 Scene과 기본 커브의 참조를 함께 정리한다. 원본 그룹과 사용 중인 자원을 전체 목록 차이로 소유하지 않는다.

## 검증 출처

-240 구현 후보 순수16 통과; 버전 올리기 전 전체 후보 해시는 미측정. core 두 파일은246과 바이트가 같다. 실제239 이전 리더 read-only·알 수 없는 데이터 보존·준비된 합성 참조/실제 단계 순서 검사 포함.
-244 native 기본값 library 전달·저장/재열기, 실제 중립 RGB/알파 오차0, 강제 persist 실패의 raw/자원 원복, 변경 미리보기 취소·설정 직접 수정 탐지·새 프로세스 재열기.238의 실제 캡처 EXR을 재사용했다.
-246 실제 UI: isolated 선택, 실제 캡처2회(한 번 취소/한 번 확정), BG EV 편집/미리보기, 실제 UI 렌더, Esc, 확정, native Undo/Redo, CtrlS.11개 기능 시퀀스와 시작·관찰·스크롤·잘못 누른 입력을 구분한다. 입력 횟수는 독립 시험 수가 아니다.
-246 UI 표본의 원시 문서/계획/ID·packed/준비된 그래프·실제 Source/Result 참조·재열기 UI 입력 복원. 동일 MCP RNA 등록으로 fresh 재열기 통과. API 배경EV1의 실패/취소/렌더/재열기도246에서 집중 실행했으며238 EXR을 재사용했다.

## 실패·제한

초기 fresh UI 시험에는 MCP RNA 등록이 없어21개 기본 설정이 관찰에서 빠졌다. 제품·허용오차를 바꾸지 않고 같은 등록 환경으로 보완한 시험은 통과했다. 출력 관찰2가 선택적 도구의 미지정 기본 설정에 묶이는 제약은 남아 있으며 다음 보완 범위이다. 화이트밸런스 temperature/tint/whitepoint를 모두 setter로 복사하면 별도 수치 drift가 생긴다. 이는 진단 복제 차이이며 초기 UI 재열기의 직접 원인은 아니다. 다음에는 권위 파라미터를 한 번만 복사한다.

UI 시작 목록 뒤에 생성된 제공자 원본 selective 그룹1은 첫 immutable source snapshot에도 들어 있고 원래 compositor가 사용한다. 삭제하거나 BC 소유로 채택하지 않았다. 초기 전체 inventory 단언은 통과가 아니다. 취소/Undo 후 BC 소유 결과 Scene·그룹 없음은 별도 확인했다. Native pointer hash의 Undo/Redo 전후 차이를 의미상 동일성 근거로 사용하지 않는다.

16px 실제 제공자 교정이다. F/W/M·전체 비탈진 거주지·굴절/배경 볼륨·시퀀스·전체 합성/표현·성능 기준은 미완료이다. 다른7환경 비활성, 과거151.7ms·원래1초/0.5초·400채 실패를 유지한다.

## 설치·복원

실제 설치: C:\Users\pllop\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons\building_creator . 사용자 PID26532의 __file__과 전체 로드 모듈 경로 검증. 소스/설치/ZIP446파일 집합·바이트 일치.

소스 SHA256 d7a07212107f409712f035846bfd3bc1835cf84ebdb81c398f9908bf0847d40f
ZIP SHA256 ab1dba642f1bdce1ca6fc1cd2b98eac99402b90bde8eafd4470731cca6507ab1

사용자 장면1/오브젝트0/World·설정·변환·선택·미저장 상태 정확 보존, 사용자 파일 저장/재열기 없음. 사용자 프로세스 시험ID0. 모든 private 프로세스 종료/임대 반납. quit.blend6199…555a 동일. 원시 기록과 표본/렌더는 compositing-bundle/current-validation.json. 과거 실패와 중간 실행 소스를 보존한다.
