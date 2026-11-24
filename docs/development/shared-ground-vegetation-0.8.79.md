# Shared-ground vegetation and copied-mesh realization — 0.8.79

The existing brush can now edit a copied mesh on a shared scene ground while
protecting other villages' roads, sites/access, fence/gate clearance, facilities,
paving, exclusion history and existing plant spacing. It uses the existing
Environment vegetation, site and Asset authority; no parallel object model is
introduced. Skips display the affected ID and reason.

Select the existing ground in **식생 편집 → 필지 건물**. The cursor preview can
inspect a stroke without publishing. **뷰포트 식생 브러시 시작** uses left-drag/
release for one transaction, Esc for the current gesture or tool exit, and the
ordinary scene Undo/Redo path. Existing scale/rotation/variation/density/height/
slope controls remain available. Other owners' authored points are not edited.

The source-qualified implementation and failed077/078 investigations are in
[the retained lineage](shared-ground-vegetation-0.8.78.md).077 omitted MESH points
from its plan;078 corrected that but failed on a missing reuse counter before
its intended cancellation. Neither failed run is an accepted checkpoint.079 also
checks that the exact injected cause and actual scatter-write cancellation were
exercised, rather than crediting any exception as success.

## Compatibility and validation

Environment1.29/City1.2 remain unchanged. Explicit copied-mesh edits use nested
vegetation-edit1.1. Older readers preserve it read-only. Legacy mesh1.0 output
does not change merely on read; an explicit transition checks retained points
and records their IDs. Unsafe hidden points must be explicitly removed/moved.
Locked-height or missing support cannot be accepted by dropping a point.

The existing generator emits occupied frozen-point cells and samples the actual
desired copied mesh. Publication checks complete document-to-plan identities,
kinds, scale, rotation, variants and tails, followed by exact native arrays,
attributes, resource nodes and reconciliation. Geometry/protection tolerances
were not relaxed. The cache-reuse metric correction changes no deterministic
output.

## Verified bounded flow

Evidence root:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\vegetation-shared-ground-079`.
`current-validation.json` links every raw run and its source.

- Final source: pure30 focused cases; installed native3 methods. Staged BEFORE/
  PRECOMMIT/persist failures, cancellation after an actual scatter write and an
  exact-reason generator-omission injection restore raw documents/plan and all
  tracked Blender resource inventories.
- Installed native UI: 11 feature input requests plus one layout request, not
  11 independent tests. A scene-root cursor preview excludes13 candidates on a
  LINK-owned road and displays its ID. Cancel leaves raw data unchanged.
- Actual viewport brush: preview12 full-scale grass points, Esc cancel, repeat
  with identical IDs, release/confirm, exit, scene Undo and Redo. Preview/result
  IDs and variations agree; Undo restores the exact original raw pair and plan.
- The copied occupied specimen preserves3 villages,6 buildings,3 design sources,
  777 original plants, the explicit road connector and4 wire curves. It adds12
  selected-root grass points, for789 total. Fixture loading, initial ground/
  settings/cursor and render-camera setup are API preparation, separate from
  native UI gestures. Inputs never use OS focus/mouse/keyboard control.
- Actual private MCP Eevee overview and grass-close renders were inspected.
  `ui-native/SharedGroundVegetation.blend` reopens with exact raw data, source
  Blueprints, ownership and regenerated plan. The0.8.77 reader preserves the new
  nested1.1 document as read-only. The original source-copy hash is unchanged.
- Source/install/ZIP373-file sets and bytes match. Actual installed module paths
  and0.8.79 load are verified. Original user scene1/object links3, empty filepath,
  clean flag, preferences, selection and native references remain exact. All
  private processes exited; drafts, brush/operator jobs and preview handlers are
  zero, and the resource lease was released.

Runtime SHA256:
`0c521a537a3ad5e0061a67f745b354e97342ba7f0ce3aa8d8b40cb397bf130ed`.
ZIP SHA256:
`6efa2604bcb5d59d6be15a6a5b655d02913305e725109191d4911d8c7194c6c2`.
Current recovery hash remains
`982217dff18181e0a67cb939a58b7cf5f4138606bcb9422ca7f7345dc69a27d7`.

## Open work

This is not a complete F/W/M scene, a B1/A gate or a visual/performance pass.
Broader native utility/user-resource clearance integration, the remaining
approved B1 flows and all B2/C/D acceptance remain open. Legacy water-distance
filters are not the connected water graph. Historical151.7ms cancellation,
original1s/.5s goals and400-building stress failures remain recorded. The missing
historical recovery file is still unrecovered. Seven other environments remain
disabled until B passes. Continue the existing full-Goal ledger; do not replay
this completed bounded test matrix without a new change or defect.
