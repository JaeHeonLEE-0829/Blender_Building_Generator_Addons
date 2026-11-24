# 0.8.267 — 기존 필지·농가 권위를 사용하는 비활성 시골 초안

경작 용도는 기존 Environment.parcels의 versioned `org.buildingcreator.cultivation` 확장이다. 필지 경계·점 ID·지면·구역·소유자·프레임을 중복 저장하지 않는다. Environment1.40을 명시하며 구 리더266은 새 문서를 정확히 읽기 전용으로 유지한다. 지원하지 않는 경작 확장 버전도 읽기 전용이다.

실제 농로는 기존 도로의 한 차로 모델, 배수로는 기존 water_nodes/water_edges, 수목 띠는 기존 변형을 가진 frozen vegetation을 사용한다. 둑·흙·작물 열/잎은 필지 경계와 경작 설정에서 결정적으로 생성한다. ANIME 넓은3잎과 REALISTIC 가는5잎 형상은 합성을 꺼도 다르다. 새 UUID나 사전 처리 순서로 작물 배치가 바뀌지 않는다. 농가는 기존 한국 저층 HOUSE Blueprint를 컴파일하고 기존 City placement→site→parcel을 사용한다.

현재 개발 범위는 평탄한 로컬 축 사각 경작지다. 지정 평면의 지지를 깨는 지면/도로/대지, 기존 마당/담장, 배수 하상·강변 충돌을 차단한다. 경작 필지를 새 건물로 덮어쓰거나 식생 브러시로 침범하지 않는다. 잠금·분리·직접 수정과 미지 데이터를 보존한다. 작물 메시의 좌표·면·재질·변환은 기존 전체 native facts와 사후 검증을 사용한다. 새 자원은 기존 자원 소유권·트랜잭션 복원에 포함한다.

증거 루트: `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle`.

- `countryside-pure-267/result.json`: source f2dd98d0a6d60bdd5144fe7215d6a59cac6f076045a278182ce58294b9612c0b의 집중3시험. 실제 필지/농가/참조/형상, 새ID와 무관한 결정성, 지지·잠금·식생/건물 침범 차단, 구 리더 보호.
- `countryside-candidate-267/result.json`: 같은 실질 source의 native2시험. 기존 생성 오퍼레이터 미리보기/확정, 실제 작물/농가·site 참조와 작은 메시 직접 수정 탐지. 농가 원본을 컴파일한 후 PERSIST 오류를 주입해 정확한 raw 문서·계획·전체 Blender ID와 작업 잠금 복원.
- 최종267은 버전 메타데이터만 변경했다. source f8549057c9fdbf0a2c32056a52a9b3944f4abbd119d3146cacb5277f75e9436c, ZIP5a00ec327f99579e1fe7932e00cc9bc9aa3c753178717fa527e05489e7a9b2c7. 설치본·소스·ZIP474파일 집합/바이트와 전체 로드 모듈의 실제 설치 폴더 출처를 확인했다.
- `ui-countryside-267`: 별도 비입력 Win32 desktop에서 API로 빈 장면·카메라·World/조명만 준비했다. 실제 UI 선택→128m→미리보기→취소→다시 미리보기→확정→Undo/Redo→CtrlS. 16개 입력 요청은 독립16시험이 아니다. 취소 전체ID exact, 미리보기/확정 권위 문서·ID exact, Undo 빈 문서, Redo raw 문서/계획 exact를 대조했다. 일반7환경 gate는 유지한다.
- MCP Eevee512×320 전체/근접: `ui-countryside-267/mcp-whole.png`, `mcp-near.png`. 실제 경작 메시4개, 작물1,680개/정점20,960개/면5,640개, 지형64타일, 수목18개와 농가. 정식 성능·전체D품질/120프레임 통과가 아니다.
- `countryside-reopen-267/result.json`: 실제 UI 저장한 Countryside.blend를 새 설치본 프로세스에서 재열었다. Blueprint Text·설계 계획·원본 장면과 실제 배치, parcel/site 참조 및 네 raw 문서/계획 값을 보존했다. 실제 작물 메시 변경 뒤 취소와 최종PERSIST 실패에서 raw/plan/signature/전체ID exact 복원을 확인했다. 기존 농로 폭 편집도 적용했다. 저장 표본은 재저장하지 않았다.

사용자26532의 장면1/오브젝트0/World·선택·설정·미저장·자원을 그대로 유지했으며 사용자 파일 저장·재열기나 OS입력/focus 변경은 없다. `user-preservation-0267.json`, 시험 desktop 종료0·핸들 해제·임대 해제·미리보기 잔존0을 기록했다. quit6199…555a 동일, 과거b696손실은 미복구다.

경사지·임의 다각형 경작지, 명시적 용도 전환과 작물/둑 설정 편집, 필지와 배수의 세부 연결, 복수환경/마을·자원묶음·최종 표현/회귀 통합은 계속 필수 미완료다. 이 초안을 시골 전체 완료 또는 F/W/M·A–D 전체 게이트로 표시하지 않는다. 다음 승인 순서의 상업지·공단·녹지를 기존 기반에서 이어간다. 기존 HDR·성능·화면표시 미통과도 유지한다.
