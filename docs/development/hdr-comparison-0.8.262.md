# 보존 HDR 표본의 현재 소스 대조

실행 소스0.8.262 `e7298b61de9b9fc6814a96855f1c12b59e3fe37cbfb5729e2615c4204c068ea8`.
동일한 원본 스냅샷 `69ad13386ee845965ccc27a7a222f9e80e8e1906ed18aebd48917f985d10ea12`를 사용했다. 원본48×48/64samples를 유지했다.

증거 루트는 `D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/compositing-bundle`.

- `hdr-current-262/result.json`: 현재 worker의7회 scene/2회 compositor 캡처. 방출을 끈 white-black의 실제T는 엄격한[0,1], 방출[0,3]. 원본 관찰 서명/raw와 부모 전체ID 복원이 정확하다. 이후 대조 드라이버의 재질 슬롯 link 변경 순서 오류로 최상위 결과는 실패이며, 이 기록을 덮어쓰지 않았다.
- `hdr-reference-resume-262/result.json`: 실패한 도구 지점만 수정했다. 기존 neutral 렌더는 해시 검증 후 재사용하고 EV1의 실제 원본 렌더만1회 실행했다. VFX 재질과 품질은 그대로다.
- `hdr-analysis-262/result.json`: 추가3D렌더 없이 원시 EXR 대조. 중립RGB/alpha 최대오차0. 배경EV1 RGB 최대0.00772833824/평균0.000102039845, alpha0. 6,912 RGB값 중121개가0.001을 넘었다. 이는 새로운 통과 허용오차가 아니라 분포 기록이다.
- `hdr-pass-inspection-262/result.json`: 기존5개 multilayer Combined를 compositor-only로 해독했다. 최악(14,29) red는 FULL2.376953125/T0.2242431640625/배경0.199951171875, 합성2.42179083824, 독립 원본EV1렌더2.4140625다. 이 관찰만으로 native 누적·양자화·표본평가 중 단일 원인을 확정하지 않는다.

현재 표본의 과거 T 초과는 재현되지 않았고 중립 합성은 정확하다. **EV1 독립 렌더 일치는 미통과로 유지**한다. 과거1.00195/1.00183 및0.00820 실패는 당시 소스 결과로 보존한다. clamp/허용오차 확대/품질 감소는 하지 않았다. 같은 진단 반복 없이 실제 합성 공존의 남은 요구와 후속 통합 게이트에서 이 차이를 추적한다. C의 비활성 개발 착수는 별도로 승인된 순서이며 B나 일반 환경 활성화 통과를 뜻하지 않는다.
