# 공단 진입·회차·하역 연결 — 0.8.305

기존 마당 패널에서 명시적인 진입/하역 좌우 회전·연결 반경·포장 가장자리를 선택해 기존 site→gate→yard를 연결·편집·해제한다. Environment1.46이며 기존 industrial_clearance1.0 안의 service_connection1.0 확장이다. 병렬 경로/대지 권위를 만들지 않았고 고정 차량 Asset1.0과 기존 진입/회차/하역 좌표를 유지했다. 닫힌 대문은 자동으로 열지 않고 대상 ID와 함께 차단한다. 알려진 참조가 바뀌면 명시적으로 연결 해제/재작성해야 한다. 구300리더는 원시 문서를 읽기 전용으로 보존한다.

연속 BOX 코너의 접선 외접과 명시 공통 접선을 사용한다. 실제 float32 포장 전체와 지면 삼각형의 접지·범위·8% 경사·상부4m를 검사하고 실제 장애물/시설/전선·건물 부품/식생 보호를 유지한다. 원래 site/yard 경계를 고정한 보간과 외곽 합집합 삼각화로 초기301/302의 native 결함을 수정했다. 허용오차·품질·표본을 낮추지 않았다. 점접촉 face fan을 분리하고 같은 native 삼각형을 반전해 바닥을 만들며, 기존 일반 접합 경로의 구300 바이트는 그대로다.

UI300 Entry.blend를 무편집 준비한 뒤 실제305 UI39요청(34입력/5관찰, 초기설정2입력 포함)으로 LEFT8 미리보기/취소, RIGHT 분기 차단 이유·site/yard ID, LEFT8 확정/UndoRedo, 반경8.2 편집, CLEAR/UndoRedo/복원, CtrlS를 수행했다. 원시 문서/계획4개·미리보기/확정 ID·자원 수가 정확하며 CLEAR는 원래 모든 구성 해시를 복원했다. 선택 site 구성 하나만 변했고 다른 실제 환경 오브젝트/메시 포인터를 재사용했다. City·기존 대문/담장/마당 캡처·진입 점·알 수 없는 데이터는 유지했다. UI1018 관찰 timeout은 원래 상태가 나중에 도착한 것으로 기록하며 입력을 반복하지 않았다.

순수16unique(계산5/면4/문서7)는 서로 다른 실행 소스다. native304의 보호/PERSIST2는294.073s에 통과했고 실제 저장 단계 이후 취소/실패의 raw4·모든 Blender ID/실현 상태 원복을 확인했다. native303 첫 성공 경로의 전체 case는 후속 model-only import stamp에서 ERROR이므로 통과1로 세지 않는다. 최종 fence.sample ID 대응 뒤 stamp를 갱신하도록304에서 순서를 수정하고 실제Blueprint Text를 사용한 pure GROUP/import1을 집중 재검증했다. UI/MCP/재열기는 최종305이며 모든 시험을 최종 소스에서 실행했다고 주장하지 않는다.

MCP Eevee 전체/근접은 ui-industrial-service-305/mcp-whole.png와 mcp-near.png다. 실제6구간 BOX/G1 지지와 최대 경사0.040748345582676725를 확인했다. 별도 새 프로세스 재열기에서 raw4·구성ID/재생성hash·실제 접지·Blueprint Text/원본/site 참조와 파일 바이트를 검증했다. Service.blend SHA256 ae9aa075055f52da71045785886cfe9761c059e9a3c02ec5e2f269e80f982011.

설치0.8.305/502개 파일 source 69bfd6ed9a7328fe3d3c662e9406d313c56b6d910e687abe0b724952896f7c77, ZIP 8d5b7b88c852272d0cb923cf2be72421e75857f869f54702684780e045f4d54c. 실제 전체 로드 모듈 경로는 C:\Users\pllop\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons\building_creator이며 소스/설치본/ZIP 집합·바이트가 일치한다. 사용자5.2.3/별도시험5.2.4 출처를 구분한다. 사용자 장면1/오브젝트0·전체 자원/설정/미저장 상태 exact, 사용자 저장·재열기/OS입력/desktop전환 없음, private 종료0/초안·핸들러0, quit6199…555a 동일이다. 과거 b696 복구 파일 손실은 미복구로 남긴다.

이 단위는 강체 BOX의 기하 연결·지지·여유이며 차량 동역학/바퀴 관절/실제 하역 도크를 입증하지 않는다. 표본은 식생이 없어 새 native식생 공존을 주장하지 않는다. UI 지연은 응답성 제한으로 남기며 단회 시간을 p95/150ms 통과로 바꾸지 않는다. 실제 도크/운용·나머지 C/HDR/D·전체 A–D/FWM/D120/성능 게이트는 미완료이고 정상 일곱 환경 gate는 유지한다. Goal은 active이며 다음 필수 구현으로 계속한다.

상세 근거: D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\validation-checkpoint-0305.json
