# 독립 담장의 기둥 일체형 패널

필지 담장 패널에서 새 독립 담장의 전체 경계 또는 기존 담장의 선택 구간에 기둥 일체형 이음을 적용할 수 있다. 콘크리트·금속·목재 키트에서 중간 기둥과 기초가 패널 한 부품을 이루며, 코너·마감·대문은 각각의 ID와 기능을 유지한다. 기본 설정은 기존 구간별 이음을 보존한다. 형상을 바꾸면 연결이 끊어지는 사용자 자산·보관 이력·분할 대응 부품은 편집을 차단한다. 공유 담장과 절단 접합의 공동 편집은 기존 경로를 사용한다.

## 0.8.315 설치본 검증

- **고정 규모의 구성 요건을 확인한 단일 필지.** 15.2×13m 필지와 보호 대지 14×12m, 기존 123부품 설계, 폭 4m 미닫이 대문을 준비했다. 세 경계를 순서대로 변경해 선형 부품 43개를 패널 23개·기둥 3개·마감 2개로 구성했다. 코너 4개와 대문 1개는 별도다. 기존 패널 ID 전부를 유지했고, 일체형 패널 15개의 실제 메시·접지·접합을 확인했다. 미리보기 취소와 저장 직후 실패 주입에서 원래 문서·계획과 Blender 자원을 대조했다. 저장 후 다시 연 표본에서도 보호 대상과 참조가 일치했다. [설치본 네이티브 결과](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/integral-native-315/20261119T072956Z-47a28e/result.json)
- **기존 F3에서 실제 UI 편집.** 0.8.313의 조명 UI에서 저장한 F3를 복사한 뒤 시험 준비 코드에서 금속 담장과 구간 1을 지정했다. 사용자가 보는 패널에서 이음 선택·미리보기·확정·Ctrl+Z·Ctrl+Shift+Z·Ctrl+S를 수행했다. Undo/Redo에서 환경 문서·계획·도시 문서의 원시 해시가 각각 정확히 복원됐다. 독립 프로세스에서 다시 연 결과 일체형 패널 12개의 ID와 저장 해시가 일치했고, 로드된 애드온 모듈 262개의 경로가 설치 폴더에 속했다. [UI 입력](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/integral-ui/native-history.json) · [재열기](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/integral-ui/reopen-proof.json)
- **근접 렌더와 원본 보호.** 비공개 Blender MCP에서 금속 패널과 기둥 접합부를 Workbench 768×480으로 렌더했다. F3 원본과 전역 복구 파일의 해시를 보존했다. 사용자의 입력 데스크톱은 작업 전후 Default였고 시험 프로세스가 종료됐다. [접합부 렌더](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/integral-ui/post-detail.png) · [편집 표본](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/integral-ui/Fence-edit.blend)

## 소스별 기록과 남은 게이트

0.8.314 작업 소스의 첫 집중 시험은 57개 중 56개가 통과했다. 점유 필지 분할에서 기대한 Environment 1.26 대신 1.27이 기록됐다. 수정 소스에서는 이 사례와 형상·해안 호환 경로 10개를 실행해 모두 통과했다. 이후 0.8.314 설치본은 폭 4m 미닫이 대문의 자산 최대 치수 검사에서 차단됐다. 0.8.315에서 선택한 설계 폭과 실제 좌표 간의 부동소수점 반올림을 처리했고, 같은 규격의 대문으로 위 단일 필지 검증을 마쳤다. 각 원시 로그·소스 해시·설치 및 렌더 증거는 한 파일에서 연결한다. [체크포인트](D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/fixed-scale-network-0313/checkpoint-0315.json)

F25/F100/F400 전체 장면은 123·112·185부품 설계, 해당 규모의 기반 시설과 식생을 모두 실현한 뒤 판정한다. W/M과 전체 A–D 게이트는 진행 중이다. 이번 단위의 정식 성능 측정은 없으며 이전 미통과 기록과 환경 활성화 조건을 유지한다.
