# 실제 VFX의 분리 결과 장면 — 다음 구현 검토안

이 파일은 다음 구현의 설계 기록이며 구현·공개 형식·통과 선언이 아니다. 현재 설치는232이고 live AVFX same-scene 경로는 안전 차단한다. 승인 범위는 기존 B2 합성 공존 그대로다.

확인된 원인과 선행 근거:

- 실제 AVFX2.5.26은 render_pre/depsgraph에서 live scene의 wrapper와 volume source 참조를 다시 연결한다.231 same-scene API 진단에서 복제 꼬리가 변경되고 중립 RGB 최대12.302593 및 사후 검증 실패를 기록했다.
- 외부 제공자의 기존 콜백을 사용자 프로세스에서 해제하거나 preview/task 내부 플래그로 억제하지 않는다. 원래 제공자와 사용자 후속 편집을 보존한다.
- 실제 제공자의 최종 render_pre 상태를 private process에서 준비하고 복제한 꼬리를 빈 결과 Scene에서 렌더한 실험은 RGB/알파 오차0·양쪽 꼬리 보존을 통과했다. NodeGroup 전송 closure의 실제 ID 참조7개는 compositor tree와 packed image뿐이며 Scene/Object는 없다. 카메라·3D 오브젝트0인 결과 장면에서도 합성 렌더가 동작했다.
- 최초 Scene libraries.write 실험은 BKE_view_layer_copy_data에서 크래시했다. 로그는 보존하며 원인을 단일 변수로 확정하지 않았다. 이후 view-layer 갱신과 그룹만 전송하는 방식은 통과했다.3D Scene을 결과 꼬리 전송에 포함할 필요가 없다.

다음 구현 순서:

1. 기존 Capture에 명시적 isolated output 선택을 추가한다. 준비 프로세스와 callback 없는 factory 렌더 프로세스는 차례로 직접 자식 하나씩 실행한다. 중첩 손자 프로세스로 취소 시 고아를 만들지 않는다. 단계 사이 원본 source_facts, 작업 JSON·스냅샷·제공자 코드 바이트를 검증한다. 프로필·DATAFILES·TEMP는 모두 private D 경로다.
2. 준비 프로세스만 실제 설치된 제공자를 활성화하고 최종 렌더 상태와 보조 장면을 준비한다. 그 상태를 불변 스냅샷으로 기록한다. factory 렌더 단계에서는 제공자의 동적 콜백을 로드하지 않아 방출/white/black probe가 다시 덮어써지지 않게 한다. 이는 사용자 콜백 억제와 구분한다.
3. 기존 read_completed와 EXR 검증을 재사용한다. 원본 주/보조 Render Layers의 모든 연결을 명시적 packed input으로 바꾼 준비 꼬리를 NodeGroup만 전송한다. 네이티브 ID 참조와 unknown data를 검사하며 대응 없는3D/다른 자원 참조는 생략하지 않고 차단한다. 주 Image 입력만 기존 BC graph 출력으로 연결하고 AOV 등 나머지는 정확한 원래 패스를 유지한다.
4. 기존 SceneLook/LOOK_COMPOSITOR/PlanDiff/Transaction 권위를 확장하여 결과 Scene을 파생 자원으로 소유한다. 원래 Scene의 World·노드·flags는 그대로 둔다. 필요 공개 형식은 이전 리더 read-only와 기존 문서 읽기 바이트/계획 보존을 먼저 처리한다. 별도의 권위 모델을 만들지 않는다.
5. 결과 Scene의 native ID·root·flags·frame·domain·packed bytes를 actual/reconciliation에 포함한다. 취소·실패·삭제·재생성·Undo/Redo·저장·재열기에서 Scene/그룹/이미지와 정확한 raw 문서를 함께 복원한다. 원본·직접 수정·unknown data는 보존한다. 원래 Tree의 fake user를 복사한 파생 자원의 수명도 확인해야 한다.
6. 실제 UI에 명시 선택·추가 렌더/메모리 비용·결과 렌더 대상을 표시한다. 실제 AVFX 표면·볼륨·가림과 기존 발광을 사용해 중립/배경 변경/발광 중복/취소/Undo/저장 재열기를 검증한다. API 실험을 UI 통과로 대신하지 않는다.

기존 opaque/nonrefractive 고정 프레임 제한, 배경 볼륨·굴절·120프레임 애니메이션과 여타 필수 요구는 그대로 남는다. 정식 p95나 전체 B2/F/W/M 통과를 선언하지 않는다. 완성한 정적230/231 UI·소스229 관찰·232 차단/호환 증거를 반복하지 말고 실제 변경 부분을 구현한다.
