# 벤치 좌판 지지·명시적 버전 교체 0.8.273

blender-asset-qa에서 발견한 BENCH1.0.0의 중앙 좌판 두 개 지지 결함을 새 불변 자산1.0.1에서 수정했다. 가로 지지대를 좌판 하단에 닿는 높이와 전체 깊이로 변경했다. 치수·원점·anchors/ports/clearance/size_range·시설 ID는 같다. 기존1.0.0 내용 해시와 형상 해시는 그대로다. 이미 배치한 벤치는 자동 교체하지 않는다. 기존 시설 MOVE/미리보기/트랜잭션의 명시적 업그레이드 checkbox를 BENCH에도 연결했다. 독립 권위·새 스키마·품질 허용오차 변경은 없다. 과거 리더는 알려지지 않은 자산 버전을 읽기 전용으로 보존한다.

증거 루트 D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/compositing-bundle:

- candidate272 source884547…0592: 순수7 중6 통과/1 오류. core.facilities의 알려진 버전 목록에 BENCH1.0.1을 빠뜨려 새 시설이 읽기 전용이 되는 실제 결함이었다. 이 실패/ZIP/설치 스냅샷은 보존했다. 최종273에서 BENCH만 명시적으로 추가하고 실패한 순수1을 재개해 통과했다. 나머지6을 최종 소스에서 재실행했다고 주장하지 않는다.
- 최종273 native2: 직접 메시 편집 차단1 통과. 다른1은 기존 취소 예외 포장을 시험 도구가 잘못 가정한 오류를 보존했다. TransactionFailure의 원인이 정확히 Cancelled인지 검사하도록 고쳐 해당1만 재개·통과했다. 실제 데이터 교체 후 취소와 PERSIST 후 실패에서 raw4문서·계획·전체 Blender ID·snapshot signature가 정확히 복원됐다. 기존 다른 시설/지형/식생/site/담장/도로는 보존됐다.
- 같은 native 시험의 실제 시설 메시 QA에서 기존 좌판 floating2→새 버전0, 오류0이었다. noUV·중복 정점4·back-to-back76·받침의 최저z=-.01 경고는 기록 그대로다. 개별 render-profile 오류 해소이며 전체 게임 자산/export 최적화 통과가 아니다. 원본/사용자 자산을 정리하거나 경고 기준을 바꾸지 않았다.
- 설치273 실제 UI19 입력 요청(독립 시험 수 아님): 기존 MOVE/대상 벤치 선택/값 읽기, checkbox 미선택 미리보기는1.0.0 유지, 취소, 명시적1.0.1 선택/미리보기/취소/재미리보기/확정/native UndoRedo/CtrlS. 실제 UI 전 준비는 소유 녹지270 파일 재열기·복사 저장·시설 패널 표시뿐이다. 다른 벤치는1.0.0으로 남았다. UI 취소/UndoRedo의 raw4문서·계획·취소 자원 목록 exact.
- MCP Eevee512x320 전체·벤치 근접·좌판 하부3 렌더. 하부 진단 뷰는 foreground 지형 일부가 다리를 가리므로 받침 전체의 시각적 증거로 확대하지 않는다. 실제 메시 접촉 QA와 근접 뷰를 함께 사용한다.
- 새 설치 프로세스에서 UI 저장 표본 재열기: raw4문서·계획·재생성 ID/hash exact, 두 자산 버전·소유권·native 시설 지지/편집 기록 유지. 일반 C gate는 계속 차단된다.

설치 __file__/모든 로드 모듈이 C:/Users/pllop/AppData/Roaming/Blender Foundation/Blender/5.2/scripts/addons/building_creator 에 있고 source/install/ZIP483파일 집합/바이트 일치.
Source b5d24b6327662f4da84a7507ad0a26b5e3ff017901534cc13fee1dc8cad5d4e2
ZIP f6de7db1dcb4faf7b1ae953e549023c034d7c42e0e7f1114f96def7415a4d099
UI 표본 ui-bench-support-273/Bench.blend SHA c8c4f4381e672ee6705a3ae902a951e5b9ea10196c014d3019b34c9f87c52be1.

사용자26532 장면1/오브젝트0·모든 ID/World/설정/선택/미저장 exact. 사용자 파일 저장·재열기/OS 입력/desktop 전환 없음. 격리 process 종료·초안/핸들러/browser/작업 잔존0. quit6199…555a 유지, 과거b696손실 미복구.

해안의 typed 마을 소유권/remap과 혼합 Environment 버전, 나머지 C환경 편집/규칙·자원/최종 품질·HDR·D120은 다음 필수 작업이다. A/B1/B2/C/D/전체/FWM 미완료·일반7환경 비활성·과거 성능 실패 유지. 중간 자산 수정이 전체 Goal 완료가 아니며 다음 승인 구현을 이어간다.
