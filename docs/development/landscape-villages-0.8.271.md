# 陸상 개발 환경의 마을 저장·추가 0.8.271

비활성 C 녹지·시골·상업지·공단의 기존 단일 프레임을 기존 마을 GROUP 경로로 채택한다. 로컬 좌표·종단 높이·도로/필지/식생 점·메시 ID와 메시 포인터는 유지하고 선언된 owner만 바꾼다. 기존 residential 경로를 대체하지 않는다. BuildingBlueprint·site·City·Environment와 기존 트랜잭션/마을 포맷을 재사용한다. 해안은 typed 소유권/참조 remap과 혼합 스키마가 준비되기 전 명시적으로 차단한다.

미리보기 썸네일은 부모 프로세스의 명시적 개발 allowlist를 immutable 작업에 담아 격리된 production worker로 전달한다. worker는 알려진 종류만 허용하고 finally에서 복원한다. 일반 등록/리로드/일반 생성의 일곱 환경 gate를 활성화하지 않는다.

근거 루트는 D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/compositing-bundle 이다.

- 순수3 시험 source237141ac…a82e: 소수 XYZ/회전 프레임·안정적 ID/좌표/잠금·각 소유권, 녹지/시골 두 독립 가져오기·이동 시 형상/변형 재사용, 공단 건물/담장/마당/전력 참조. 이후 frame 보호·UI 문구 수정과 버전 메타가 있다.
- native source7edf43…eef: 공단1 통과. 다른2 도구 오류(혼합형 IDProperty 배열, 같은 이름의 시험 모듈)를 보존하고 해당2만 재개하여 통과했다. 실제 녹지270/시골269 파일의 GROUP에서 환경 오브젝트/메시 포인터/행렬 유지, 시골 PERSIST 실패의 raw4문서·계획·signature·전체 ID 복원과 legacy grouping을 검사했다.
- source069273…f96e 썸네일 native2 통과. production worker의 실제 장면 조립과 범위 복원은 검사했으나 그 시험 렌더 callback은 mock이다. 이후 최종 설치 UI에서 production 썸네일 두 개를 실제 렌더하고 관리 저장소 payload를 검증했다.
- 최종 설치 UI30 입력 요청(그중 native 파일 저장창1; 독립 시험 수 아님): 녹지 마을 이름/GROUP/UndoRedo/저장, 이미지 브라우저 실제 썸네일, 커서250.25/0/2.25, 공단 미리보기/취소/재미리보기/확정/UndoRedo/CtrlS. API 준비는 기존 소유 시험 녹지270 파일·순수 공단 library fixture·카메라뿐이다. UI로 작성한 범위와 준비 작업을 구분한다.
- 최종 설치 MCP Eevee512x320 전체·공단 진입 근접·벤치 진단3 렌더. 녹지+공단 두 마을, 건물2/설계2·필지2·site2·도로2·담장2·시설8·전선3을 실제로 확인했다. native 시설/담장/마당/전선 접합과 Blueprint/원본 장면/root/site 참조를 검사했다.
- 새 설치 프로세스 재열기에서 raw4문서·계획·재생성 component ID/hash·참조·기존 녹지 변형/제외 기록을 확인했다. 첫 도구가 GROUP에서 명시적으로 변경되는 owner_id까지 원본과 같다고 잘못 가정한 오류는 보존했다. 실제 diff는 owner 하나뿐이었다. 그 assertion만 고쳐 재열기 부분을 재개했고 런타임/전체 UI/렌더를 반복하지 않았다.

유효 표본 ui-landscape-villages-271/Landscapes.blend SHA af6fb36b05b96567fcf77e81dfde1072790386df2103f330529d4f83357ac4bc.
Source2b9f69ddf97af99aab5f582655da6b4a14da85b4c669da697a3ac33621866909 / ZIP1975c925b229c4e084512223a1c4e37cb3dcf12090b6b4cfd4ab0b2ce9e048e6.
실제 설치 C:/Users/pllop/AppData/Roaming/Blender Foundation/Blender/5.2/scripts/addons/building_creator 의 __file__/모든 로드 모듈·source/install/ZIP483파일 집합/바이트 일치.

추가 blender-asset-qa v1.2.0 검사는 기존 BENCH 1.0.0 좌판 두 부품을 floating으로 판정했다. native 실제 렌더와 원래 순수 형상에서 아래 가로 지지대 z.36/반경.025가 중앙 좌판 하단 z.42에 닿지 않음을 확인했다. 이 자산 품질 항목은 실패이며 다음 수정 대상으로 유지한다. qa-bench-solid/wire 스크린샷은 viewport가 변경 카메라를 따라가지 않아 자산 근접 증거로 제외한다. bench-qa.png가 실제 근접 렌더다. noUV·back-to-back 등의 경고도 별도 기록이며 전체 자산/게임 export QA 통과가 아니다.

사용자26532 장면1/오브젝트0·모든 ID/World/선택/설정/미저장 exact. 사용자 파일 저장·재열기/OS 입력/desktop 전환 없음. 격리 process 정상 종료·초안/핸들러/browser 잔존0. quit6199…555a 동일, 과거 b696 손실 미복구.

해안 마을·혼합 환경 공개 버전, 남은 환경별 편집/자원/규칙·표현 품질·HDR 문제·D120은 필수 후속이다. A/B1/B2/C/D/전체/FWM 미완료. 과거151.7ms·원래1초/.5초·400 스트레스 실패 유지, 이번 단회 시간은 정식 성능 근거가 아니다. 기존 Goal을 active로 유지하고 다음 승인 구현을 계속한다.
