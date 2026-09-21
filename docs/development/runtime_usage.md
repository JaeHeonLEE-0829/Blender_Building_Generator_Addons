# Building Creator 0.7 runtime

## Installation and normal workflow / 설치와 사용

Build the installable archive with `python tools/package_addon.py`. Install
`dist/building_creator-0.7.0.zip` through Blender's add-on installation dialog and
enable Building Creator. Blender 5.2.2 LTS is the verified runtime. Open the
**Building Creator** tab in the 3D View sidebar and choose 한국어 or English.

Create an Apartment, House, Factory, Traditional or Custom building. The stage
selector is a guided view of the dependency DAG. Change controls, inspect the dry
preview, then apply explicitly. Preview Scene creates an isolated disposable scene;
the source scene remains available in Blender's scene selector. ESC cancels modal
generation and rolls back any applied batch. Save the `.blend` normally: tagged
Text blocks retain the Blueprint, logical plan and manifest.

건물을 만든 뒤 단계별 값을 조정하고 **변경 미리보기 → 변경 적용** 순서로
작업합니다. 원본 형상을 직접 편집했다면 **편집 수락**, **생성 분리**, **복원**
중 의도에 맞는 동작을 선택합니다. 단계 잠금과 구성 요소 시드 잠금은 서로
독립적입니다. 잠금·분리·확정된 오버라이드는 자동 재생성이 삭제하지 않습니다.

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
