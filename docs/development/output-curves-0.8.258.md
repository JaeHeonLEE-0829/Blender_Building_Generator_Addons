# 출력 커브 사용자 흐름 검증

 native 출력 커브의 점/핸들/clip/톤/black-white 및 비활성 데이터 독립 복사와 관찰, native 원본 UI 위젯, 기존 독립 결과의 재캡처, 복사 후 변경(COW)·실패/취소·사용자 편집 보존. CurveMapping pointer는 readonly이고 초기 할당을None으로 되돌릴 수 없어 기존결과Scene을보존하고복사본을쓴다. 모든 기존독립결과 편집도COW로보호하며 보존된oldScene은cancel에서쓰지않는다. Source1.7 캡처 후 조명변경 차단 유지.

255 설치 native4와 fresh reopen에서 실제opaque/transparent/volume 원본커브PNG 대 분리PNG 오차0, 미세float32 Source커브수정 탐지, 원래Scene·전체ID/raw 실패/취소 복원을 검증했다. 256 UI로 커브를활성화하고통합점Y를0.75로편집한근거를재사용한다. 258 실제UI 기존1–3범위 재캡처/확정/Save/Undo/Redo/frame3미리보기·native렌더·Esc취소/명시폴더PNG16RGBA출력/Save 통과. MCP frame3 source1/result3/커브 exact. 새 프로세스에서 native source/output커브 독립/18개packed입력/raw/plan/프레임2·3preview/cancel 전체ID exact 통과. ui-output-curves-258/Compositing.blend와mcp-frame-3.png,sequence-output/BC-sequence-3ab49a974e3c400dbb646a190a0034d0. 실제UI와API준비를구분하며시험전체를최종소스일괄실행으로표시하지않는다.

실패/출처: 첫EnumProperty.is_array 오류보존.256 기존결과재캡처는원본검증에파생graph/flags를잘못대입해차단,actualSourceHash unchanged이고derivedSubstitutionHash 다름을보존했다.257에서Source직접관찰/oldOutputScene 편집보호수정(native3).257 UI 확정/Undo 후Redo는Scene.copy의use_extra_user False가nativeTrue로바뀐한비트가원인; 해당비트만False대입한해시가expected와정확히일치.258은필드검사를제외하지않고생성시Native상태True로설정후stamp(native4, finalUI/reopen통과). ui-output-curves-257/AfterRedo.blend는실패진단용이며정상표본아님. 상세 current-validation.json / curve-work-in-progress.json.254이전실패/표본제외는 validation-checkpoint-0254.json 보존.



설치/source/ZIP: e6b5d5f6dc66104a334f296fd0c291f3dcd952c6eab67a67709e2235c4ba16a2 / 569241608e97f572153220d6bfb7c2789703022cfe75866518558bc75d215a59 / runtime456.
원시 D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\current-validation.json
전체 Goal과 다음 의존성은 goal-current.md 참조.
