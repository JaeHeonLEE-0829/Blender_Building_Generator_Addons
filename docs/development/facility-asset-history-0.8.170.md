# 시설의 이전 사용자 자산 선택 — 0.8.170

기존 시설의 자산 교체에서 등록 자산 또는 해당 시설에 보존된 이전 복사 자산을 명시적으로 고른다. 기존 자산 교체 계획·충돌 검사·트랜잭션을 재사용하고 현재 자산도 이력에 보존한다. 다른 시설의 이력이나 불명확한 ID를 추측해 선택하지 않는다.

순수 집중 시험에서 이전 복사 자산 선택·교체와 기존 자산 이력 보존, 잘못된 ID 차단을 확인했다. 시험은 버전 메타데이터 변경 전 작업 소스에서 실행했다. 실제 Blender UI 입력·충돌·취소·Undo/Redo·렌더·저장/재열기는 미검증이다.

설치 폴더의 0.8.170 리로드, 소스·설치·ZIP 399개 파일 일치와 사용자 장면·자원 전후 보존을 확인했다. 증거: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\facility-history-0170`.

별도 백그라운드 Blender에서 실제 설치본 오퍼레이터의 이력 선택·미리보기·취소·적용과 자산 이력·문서·자원 보존을 검증했다. 첫 실행은 시험 모듈 탐색 순서 오류로 시작하지 못했고, 드라이버 경로 순서만 수정한 재실행이 통과했다. 실제 화면 입력·Undo/Redo·렌더·저장/재열기는 여전히 미검증이다. 결과: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\facility-history-0170\native-corrected-import\result.json`.

시설 이력 교체의 Environment persist 직후 실패를 별도로 주입해 정확한 raw 문서·계획과 Blender 자원 목록·실제 오브젝트 스냅샷 복원을 확인했다. 설치된 0.8.170, 별도 백그라운드 Blender 결과: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\facility-history-0170\native-rollback\result.json`.
