# Shared-ground vegetation correction — 0.8.78

Status: the0.8.78 installed native run failed on a missing cache-reuse counter
before its intended cancellation point. The correction and final source-qualified
native/UI/recovery verification continue in0.8.79. This page is retained as the
implementation lineage, not an accepted checkpoint.

The existing vegetation brush now projects protected areas through their explicit
frames and physical ground roots. A selected scene ground or LINK cannot hide
another village's road, site/access, fence/gate clearance, living-facility use
space, paving or removal exclusions. Known Asset/fence/access geometry is reused.
Existing scatter on the same physical ground participates in ADD spacing checks.
Other owners' points, locks, manual edits, unknown fields and exclusion records
are never edited by the selected brush. Skipped candidates retain IDs/reasons.

The initial0.8.76 reproduction had two failures: a scene-root brush could paint
over a LINK-owned road, and it ignored a locked neighbor's spacing. Existing
altitude, slope, variation, density and water-distance controls already existed;
they were reused, not reintroduced as new features. Water-distance tests are
legacy filter checks and do not implement the B2 water graph.

Installed0.8.77 native testing then exposed a separate silent omission: the MESH
generator ignored authored frozen points. The cancel injection never encountered
a scatter change. That failed run is preserved; its one passing method lacked
authority-to-plan coverage and is not valid proof of mesh realization.

## Explicit mesh realization and compatibility

On an explicit edit, copied-mesh vegetation uses nested
`org.buildingcreator.vegetation_edit.version: 1.1.0`. Environment1.29/City1.2 are
retained. Previous readers reject the unknown nested version as read-only rather
than silently regenerating an empty population. Existing1.0 mesh populations keep
their old output on read; enabling retained points is an explicit edit, checks
every retained point and reports its IDs. Unsafe hidden legacy points can be
explicitly removed/moved; they are not silently made visible or discarded.

The generator uses existing frozen-point indexing in occupied16m cells and the
actual desired mesh's finite triangles. It preserves identity, kinds, variants,
scale, yaw and unknown point tails. Missing/downward support and locked-height
changes block. Ordinary terrain and existing LINK/TERRAIN plans retain their
existing paths. Linking an explicitly realized MESH population reuses its points.

After publication, the brush compares the selected document population to the
plan's complete point identity/variation set, then checks actual native vertex
arrays, scatter attributes, transforms, resource nodes and reconciliation. This
detects a generator omission that reconciliation of a self-consistent empty plan
alone cannot discover. No validation tolerance is relaxed.

## Evidence and remaining gates

Current evidence:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\vegetation-shared-ground-078`.
Initial failures and earlier source records remain in the sibling077 folder.
Focused pure30 cases passed on the078 candidate. Installed native validation
exposed `KeyError: scatter_reused` on a repeated prepare. Its nonspecific omission
exception assertion is not credited. The079 counter fix has a repeated-generation
regression, and native checks require the exact injected failure/omission cause
and a cancellation flag set after an actual scatter write. Actual UI/render/
reopen evidence belongs to the subsequent079 record.

This corrects an approved B1 integration path. It is not full F/W/M, B1, A or D
acceptance. Broader water/utility-clearance integration, full visual asset gates,
formal performance and the other approved requirements remain open. Historical
151.7ms/original1s/.5s/400-stress failures and the unrecovered historical recovery
file remain recorded. Seven other environment generators stay disabled.
