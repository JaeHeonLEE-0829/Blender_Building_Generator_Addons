# 해안 마을·혼합 환경 0.8.275

기존 Environment.coasts를 typed 마을 소유권/저장/독립 가져오기에 연결했다. coasts key·point_ids·선언된 owner/frame/ground/region만 매핑한다. 좌표·수위·단면·파도·미지 데이터는 유지하며 미지 데이터가 이전 ID를 참조하면 추측 매핑 없이 차단한다. GROUP은 기존 프레임/로컬 수치/ID를 유지한다. 기존 마을 프레임 이동과 생성 계획·ChangeSet·원자 트랜잭션·Blender Adapter를 재사용한다.

명시적인 새 쓰기 버전 Environment1.41은 해안1.39·경작1.40·기존 도로/교량 등의 서로 다른 지면·프레임을 함께 담는다. 구 버전을 읽기만 해 변경하지 않는다. 기존 리더가1.41을 읽기 전용으로 보존하는 시험도 포함한다. 기존1.39/1.40의 지원 범위를 소급 확대하지 않고1.41에만 필요한 guard를 추가했다. 일반 일곱 환경 gate는 유지하며 이번 검증은 명시적 private 개발 프로세스다.

근거 D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/compositing-bundle:

- candidate274 source4da1fd…28c5: non-sea 프레임 회귀1 통과. sea 시험 도구가 green 함수 모듈을 잘못 선택한 오류는 도구만 수정했다. 해당 순수4 중 legacy sea adoption/불투명 참조·잠금/겹침2 통과, 혼합2는 기존도로1.41 guard 누락으로 실패했다. 이 소스·ZIP·기록을 보존했다.
- 최종275 source17f3c9…301b: 누락된 기존 feature guard를1.41에 명시적으로 연결한 뒤 실패한 mixed2만 재개·통과. 독립 해안2·녹지·경작지 공존, owner/point ID 독립성·시드/원본 수치·다른 환경 유지, 프레임 이동의 terrain/scatter/shared-building 생성0과 ID 유지, 구 리더 읽기 전용 보존을 검사했다. 과거 통과3을 최종 소스에서 재실행했다고 주장하지 않는다.
- 최종 native2: 기존 녹지+공단/건물2·담장·마당·전력 표본에 해안 가져오기1 통과. BEFORE 실패, 실제 수면 생성 후 취소, PERSIST 실패에서 raw4문서·계획·snapshot signature·전체 Blender ID exact 복원. 성공 뒤 기존 모든 환경 메시/오브젝트 포인터·행렬 유지, 추가 해안의 native 파도1/120프레임을 같은8e-6m 검증으로 확인했다.
- 다른 native GROUP 항목의 처음 실패는 “모든 메시 포인터 유지” 가정이었다. GROUP은 coast_profile의 owner metadata가 바뀌어 수면 메시1을 교체한다. 객체·행렬/다른 메시 포인터와 실제 완전한 형상·UV·재질·노드·파도 facts exact를 검사하도록 해당 시험만 재개·통과했다. 이 메타데이터 전환 비용을 메시 재사용 통과로 바꾸지 않는다. 실제 수치/사용자 편집 탐지 검증을 생략하지 않았으며 프레임 이동과 구분한다.
- 최종 설치 실제 UI32 입력 요청(파일창 저장1 포함, 독립 시험 수 아님): 기존 sea265 파일에서 Sea A GROUP/UndoRedo/native 파일 저장, production 썸네일2의 실제 이미지 브라우저, 커서200.25/0/2.25, 녹지 미리보기/취소/재미리보기/확정/UndoRedo/CtrlS. API 준비는 기존 소유 sea 표본·순수 green JSON·카메라다. 브라우저 닫기 뒤 필터를 여는 클릭/닫기/정정 입력을 기록했으며 런타임·실행 driver는 수정하지 않았다.
- 실제 MCP Eevee512x320 전체/해안 근접2 렌더. 실제 해안 UV/노드/접합과 녹지 시설을 검사했다. UI 표본은 마을2·해안1·도로1·시설4/군락 식생을 담으며 완전한 F/W/M이 아니다. production 썸네일은 관리 저장소 payload/hash를 확인한 뒤 증거로 복사했다.
- 새 설치 프로세스 재열기에서 raw4문서·계획·재생성 componentID/hash·해안 원래 점/수위/미지 데이터·소유권 exact. 첫 도구는 선택적인 fences 빈 key가 항상 있다고 가정해 KeyError였다. 원본 문서에 빈 필드를 넣지 않고 도구의 조회만 수정해 그 재열기 부분을 재개·통과했다.

설치 C:/Users/pllop/AppData/Roaming/Blender Foundation/Blender/5.2/scripts/addons/building_creator 의 __file__/전체 모듈 출처·source/install/ZIP484파일 집합/바이트 일치.
Source17f3c99cdd7261d21be5f4cbabebe6beddcab40ea1269039962eb5a8f733301b
ZIP3189ad0642643c9e4fe5e15359203b1f0d18b3c2d22db0099cac8e85729ef1b8
표본 ui-coast-villages-275/Coastal-villages.blend SHA e17c8b754fa0e2e04aad9bd848f98fceebf2bb1eeb62cdff57e5725ee0fffbc5.

사용자26532 장면1/오브젝트0·모든 ID/World/설정/선택/미저장 exact. 저장·재열기/OS 입력/desktop 전환 없음. private process/thumbnail worker 종료·초안/핸들러/browser 잔존0. quit6199…555a 유지, 과거b696손실 미복구.

현재 해안 마을 삭제는 해안/구역/지면의 명시적 공동 제거 또는 보존 경로 전까지 차단한다. 곡선 해안·동일 지면의 보호 대상 공존/공동 편집·나머지 자원/환경별 규칙·표현·HDR·D120은 필수 후속이다. 해안의 기존 직선/로컬 격자 제한을 조용히 해제하지 않는다. A/B1/B2/C/D/전체/FWM 미완료·일반7환경 비활성·과거 성능 실패 유지. 다음 승인 구현으로 계속한다.
