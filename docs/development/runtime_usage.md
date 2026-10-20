# Building Creator 0.7 runtime

## Installation and normal workflow / 설치와 사용

Build the installable archive with `python tools/package_addon.py`. Install
`dist/building_creator-0.7.4.zip` through Blender's add-on installation dialog and
enable Building Creator. Blender 5.2.2 LTS is the verified runtime. Open the
**Building Creator** tab in the 3D View sidebar and choose 한국어 or English.

Create an Apartment, House, Factory, Traditional or Custom building. The main
controls are grouped by Building, Openings, Roof, Landscape, Surface and Finish.
Change controls, inspect the preview, then apply explicitly. Preview creates an isolated disposable scene;
the source scene remains available in Blender's scene selector. ESC cancels modal
generation and rolls back any applied batch. Save the `.blend` normally: tagged
Text blocks retain the Blueprint, logical plan and manifest.

건물을 만든 뒤 주제별 값을 조정하고 **미리보기 → 변경 적용** 순서로
작업합니다. 원본 형상을 직접 편집했다면 **편집 수락**, **생성 분리**, **복원**
중 의도에 맞는 동작을 선택합니다. 단계 잠금과 구성 요소 시드 잠금은 서로
독립적입니다. 잠금·분리·확정된 오버라이드는 자동 재생성이 삭제하지 않습니다.
기존 단계 선택기와 고급 기능은 접힌 **전문가 도구 / Expert tools**에 있습니다.

## Roof, landscape and design controls / 디자인 편집 (0.7.4)

New Apartments start with a residential flat roof and stylized urban planting.
Existing saved buildings without these parameters retain their earlier minimal
roof and classic vegetation. To opt in, select the building, choose the residential
or service roof preset under Roof and the street or garden preset under Landscape,
then preview and apply. Preset buttons stage controls; they do not change the scene
until Apply. Reset reloads the saved Blueprint controls.

- **옥상:** 출입실, 물탱크, 팬·루버가 있는 실외기, 설비 차폐판과 보행 타일을
  조합합니다. 주거형/설비형 프리셋을 제공하며 설비 수를 조절할 수 있습니다.
  경사·테이퍼·회전된 평옥상에 맞춰 지지대와 높이를 계산합니다.
  박공지붕에는 이 설비 세트를 배치하지 않습니다. 좁거나 오목한 옥상에서
  안전하게 들어가지 않는 모듈은 생략하며 생략 수가 표시됩니다.
- **조경:** 도시형은 여러 수관과 줄기 형태, 관목, 풀, 콘크리트 화단을
  조합합니다. 가로변/정원 배치, 수목 크기와 크기 변화, 도시·정원·가을 색감,
  표준/경량 메시를 선택할 수 있습니다. 개수는 목표값이며 실제 배치 수와
  목표 수가 함께 표시됩니다. 크기·간격·이격 거리에 따라 들어가는 수가 달라집니다.
  같은 형태의 메시를 공유하고 시드로 변형을 결정합니다.
- **창문:** 창 너비·높이는 미터 단위입니다. 가로 구획 수는 한 층의 창 개수,
  창 세로 분할 수는 창 내부 프레임 수를 조절합니다.
- **재질:** 벽·유리·창틀·지붕 색을 별도로 조절합니다. 거칠기가 낮을수록
  반사가 선명합니다. 벽 무늬는 매끈함/미장/벽돌이며 반복 수가 높을수록
  무늬 크기가 작아집니다. 절차적 벽 무늬와 범프를 게임 엔진에 가져가려면
  별도 텍스처 베이크가 필요합니다. 이 버전에는 베이크 기능이 없습니다.
- **도움말:** 한국어/영어 검색, 항목별 툴팁, 설명 표시, 대기 중인 변경 수,
  미리보기와 적용 버튼으로 결과를 확인하며 편집합니다.

The urban meshes are original stylized assets, not assets extracted from a game.
The LOW setting reduces mesh complexity; it is not an automatic engine LOD chain.
Smooth leaf shading participates in reconciliation and explicit edit acceptance.
New data is additive: `roof.design.*` slots, versioned roof layout metadata, and
versioned urban mesh evidence preserve the existing Blueprint schema and IDs.
New built-in profiles use version 1.1.0; embedded 1.0.0 profiles remain readable
and are not replaced when reopening a saved building.

AUTO rebuilds semantic slots from controls. EXACT preserves the current slot
population. MANUAL also preserves population and exposes selected-component JSON
parameter/semantic editing with explicit override state. Asset EXACT is separate:
it pins an asset ID, version and hash. Inspectors create tagged reports in Blender's
Text Editor; these reports are observations, never generation inputs.

Finish offers measurable plan/performance review, an editable snapshot, explicit
finalization and BLEND/FBX/GLB derivatives. Finalization does not destroy editability.
Health Check detects missing/duplicate/orphan/stale bindings and external edits.
Capture Problem Now, incident inspection, Copy Report and diagnostic ZIP export
retain causal evidence without exporting the project or source assets.

## Advanced controls

The advanced JSON editor updates the Blueprint parameter map. The following keys
have runtime behavior; bad geometry/configuration fails before canonical commit.

- Site: `site.polygon`, `site.setback`, `site.orientation`, `building.archetype`
  (`RECTANGLE`, `L`, `U`, `T`). Site import accepts one horizontal mesh boundary or
  closed Poly/Bezier curve. It records source elevation and projects XY onto the
  building ground. Holes, disconnected boundaries and NURBS are rejected.
- Massing: `massing.taper`, `massing.offset`; `massing.podium`,
  `massing.mechanical`, `massing.penthouse` as boolean or configuration object.
  `massing.wings` and `massing.split_masses` accept lists with stable `id` and
  explicit `polygon`. Optional `floor_count`, `floor_height_m`, `base_height_m`,
  `enclosed` configure structural/envelope volumes. These are not full interiors.
- Facades: `facade.linked=false` activates `facade.regions.front` etc. Overrides
  include `bays`, `window_width`, `window_height`, `frame`, `mullions`.
  `facade.cells` maps `front.2.1` to `WINDOW`, `BLIND`, `SERVICE`, `RESERVED`,
  `EXCLUSION`, `VENT`, `LOUVER`, `DOOR_MAIN`, `DOOR_SERVICE`, `DOOR_EMERGENCY`,
  `GARAGE` or `CUSTOM`. `facade.reserved_regions` supplies inclusive floor/bay
  masks; exclusion wins over window population. See `profiles/facade.py` for exact
  field bounds. `entrance.canopy` adds a hosted canopy with configurable width,
  depth and height.
- Fixtures: `fixture.type` is `AC`, `METER`, `CCTV`, `VENT` or `ANTENNA`.
  Their ports drive route generation. Rules/distributions can drive
  `fixture.scale`, `fixture.density`, `window.probability`, `window.width` and
  `roof.detail_density`. Geometry and population respond deterministically.
- MEP: `mep.pins` supplies route waypoints. `mep.junctions` contains objects
  with stable `id` and `position`; `mep.branches` contains `id`, `junction_id`
  and either `end` or a compatible `target_port`, with optional `pins`.
  The resulting graph splits intersections, deduplicates shared trunk edges and
  identifies actual junctions by connectivity. Ordinary bends are not junctions.
  Routes and supports respect geometry/clearances; impossible routes fail before
  commit. Coordinates are in the building's local space.
- Materials: `material.mode` or `material.style` is `NPR`, `HYBRID` or `PBR`.
  `material.mapping` is `UV`, `OBJECT`, `GENERATED` or `TRIPLANAR` (seam-free
  volumetric coordinates for procedural masks). Generated face UVs use meters.
  `aging.kind` is `DIRT`, `RUST`, `LEAK`, `STAIN`, `PAINT_WEAR` or `CRACK`;
  `aging.strength` controls the mask. `lighting.window_glow` controls proxy glow.
- Vegetation: `vegetation.count`, `spacing`, `setback`, `band_width`, `budget` use
  the `vegetation.` prefix. Optional `vegetation.surfaces` contains semantic
  polygons. Clearance filtering, candidate budgets and instance budgets are
  deterministic. Identical source meshes are shared; identity maps remain per
  object. Editing shared mesh data is detected on every affected instance.
- Destruction: enable `destruction.enabled`, select `destruction.state` from
  `SURFACE`, `CRACK`, `SPALL`, `BREACH`, `COLLAPSE`; severity and local facade
  width/height/u/v are editable. Breach/collapse authoring cuts the host facade.
  Heavy fracture/rigid bodies are built only by the explicit simulation action.
  The fracture kernel accepts convex islands and rejects concave islands.

## Assets, packs and plugins

Register a source mesh without modifying it, enter semantic/anchors/ports,
clearance, compatibility and LOD metadata, and render its cached thumbnail.
Assign a registered version to the selected component through the asset selector.
Existing IDs require a newer immutable version when updating. Compatibility is a
hard constraint, including host/render/profile dimensions; unavailable exact
bindings preserve current content by refusing regeneration.

Native asset sources support OBJECT, COLLECTION, evaluated GEOMETRY_NODES,
EXTERNAL_BLEND and MATERIAL. Geometry is copied on the main thread before pure
planning; original objects are not edited. External pack files must stay within
the pack root and name an explicit datablock. Scripted drivers are rejected.
Materials support constant Principled/non-node values; linked texture graphs and
custom shader graphs fail validation rather than silently losing their meaning.
Imported mesh geometry uses the building's semantic material assignment.

Load a Data Pack directory containing `bc_pack.json` from the sidebar. JSON-only
profiles/rules/distributions/assets/help/localization enter the normal pipeline.
Apply a loaded profile by its ID. Unloading a pack does not delete existing scene
content; missing exact assets/providers must be restored before regeneration.
Reopen Blender and explicitly reload the pack directory when needed. Embedded
profile/rule definitions and unknown extension payloads remain in the Blueprint.

Trusted code plugins explicitly register with `building_creator.sdk.runtime_registry`.
No manifest entrypoint is executed automatically. See `extensions.md` for lifecycle
contracts. Generator inputs are copied values; plugins must keep planning pure.
Export adapters operate on isolated evaluated derivatives. Diagnostics persistence
is outside Git, bounded and fail-safe.

## Verification

`tools/verify_runtime.py --blender <existing executable> --report <outside-repo JSON>`
runs each Blender test in a separate factory-startup process. Pure stress scenarios
run with `tools/stress_runtime.py --scenario all`. Stress output explicitly marks
unmeasured Blender timings as null. Interactive viewport/thumbnail/modal behavior
needs separate UI QA; headless checks do not prove every interactive context.

## Task monitor / 작업 모니터 (0.7.3)

The common sidebar header shows the current job, phase, elapsed time, phase time,
and measured work count where available. There is no estimated global percentage
for unknown planning work. Create/update jobs defer preparation until after the
modal UI starts, compute plans from copied values in a worker, and yield between
time-bounded apply/verification batches. Single Blender calls remain indivisible.
Calls longer than 100 ms are included in the task summary.

Cancel or Esc requests cancellation. The monitor distinguishes cancellation
requests, rollback, completion, and failure. Success is displayed only after
reconciliation, persistence, and commit. Loading, undo/redo, or unregistering drains a
pending scene rollback; a pure calculation that has started stops at its next
cancellation boundary without touching Blender.

Task History opens current-run jobs, with warnings/errors first when present.
Copy This Run includes current task timings and the diagnostic report. Open Saved
History reads retained task summaries in a worker and opens a Blender Text report.
History uses the existing bounded diagnostic storage outside the project; no
monitor state enters the Blueprint. Older diagnostic bundles without task summaries
remain available through the diagnostic report/export controls.

Large JSON Text blocks now use whitespace-separated lines with the same JSON
structure. Existing saved buildings and plans remain readable, and canonical hashes
are unchanged by storage formatting. Sloped/concave roofs and fixtures participate
in MEP collision checks; default rooftop equipment is mounted above its roof surface.
