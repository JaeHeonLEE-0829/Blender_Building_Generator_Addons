# Explicit scene-owned inter-village roads — 0.8.76

Two explicitly selected village-road endpoints can be joined through a selected
scene-owned region on their existing shared physical ground. The connector is an
ordinary `Environment.roads` record. `Environment.connections` owns only its
endpoint references and captured binding; it is not another road authority.

In **도로 작성 · 점·폭·종단 높이**, choose **마을 간 끝점 연결**, the scene
region, both existing roads and both endpoint IDs. Preview shows the new road,
point, segment and connection IDs, the two village IDs, and any shared-ground
evidence updates. Confirmation retains those IDs. **장면 연결 도로 해제** removes
only the explicitly selected connector and restores the existing endpoint caps.
Retired road/connection data, including unknown fields, is archived rather than
silently discarded.

## Supported scope and preservation

- Different actual village owners, existing frames, and the same physical ground
  root. The connector's region, frame and ground are scene-owned.
- Straight, collinear, outward-facing source endpoints; length at least 1m and
  longitudinal grade at most 10%. Curved endpoint segments are blocked.
- Matching road width (0.5–30m), sidewalk width (0–5m), traffic and actual lane
  marking offsets. Reversed frames and asymmetric lane direction are checked.
- Only selected end-cap faces change on the original roads. Their authoritative
  coordinates, IDs, widths and markings are retained. The connector does not
  deform the shared ground or relocate plants, plots, buildings or attachments.
- Exact native topology, vertex coordinates, transforms and end-section contacts
  are verified. Both seams must have no closing cap face and at most 1mm gap.
- Existing locked, detached, directly edited or attached sources are blocked.
  Removal also checks authored references and native inverse users, collection
  links and custom properties. No nearest-road guessing or silent retargeting.
- Existing inter-village wire spans remain independent. Moving/deleting/capturing
  a connected village still reports the affected connection IDs and blocks unsafe
  lifecycle changes. Existing LINK-ground and applied-terrain limits are retained.
- Ground geometry is unchanged; refreshing a LINK evidence record for its root's
  changed road definition does not select a new target or import another ground.

## Data and transaction path

The public Environment version is **1.29.0**. Typed road connections use
`road_connection_version: 1.0.0`. Previous documents retain their version when
merely read. A previous reader must retain a 1.29 document as read-only.

`core/road_connections.py` validates references and derives open end caps.
`application/commands/road_connections.py` creates value proposals. The existing
road worker, plan generation, PlanDiff/ChangeSet and combined Environment/City
transaction publish through the existing Blender adapter. No Core or Generator
code imports `bpy`.

Freshly verified road meshes may be used for support validation before their
final realized signature is published. This uses the same exact native
coordinate/topology/matrix proof; it does not trust an unverified receipt or
skip final reconciliation.

## Source-qualified evidence

Evidence root:
`D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\intervillage-roads-076`.

Final candidate/runtime SHA256:
`36c5183fcac4f6414d1658b8565b5ed0e1714eab5e1223e2dd55a3417c82b507`.
It contains 373 runtime files. The earlier `2f67fa7a…` value used a different
sorting order for exactly the same files and bytes; it is not the canonical
runtime hash or a separate implementation source.

- `pure-final-candidate.log`: 12 focused cases (8 connection methods and 4 road
  worker methods), final runtime.
- `native-coexistence/result.json`: 3 methods, 2 passed and one stale-depsgraph
  test-fixture failure. The removed test cube still appeared in evaluated data.
- `native-blocks-corrected/result.json`: that method passed after a test-only
  view-layer update. Thus 3 unique native methods passed across the two runs;
  the initial suite failure remains recorded.
- Native coverage includes 6 buildings/3 designs/777 plants/4 existing wires,
  join/removal, exact unchanged source geometry, stage failures, cancellation,
  raw-document/plan/resource restoration and real edit/reference blocks.
- `user-reload-076.json` and `user-after-lifecycle-076.json`: actual installed
  module origin, loaded version and exact original user scene/preferences/dirty
  state preservation. Source/install/ZIP file sets and bytes match.
- `ui-deferred/UI-proof.json`: 19 native input requests plus 2 layout requests,
  not independent tests. The panel demonstrates an invalid-endpoint block,
  cancellation, valid join, native Undo/Redo, explicit disconnect, cancellation
  and disconnect Undo/Redo. Exact raw Environment/City/plan restoration and
  preview/confirmation ID continuity pass.
- `ui-deferred/render-result.json`: actual private MCP Eevee whole-scene and
  seam-close renders, both visually inspected. Native seam gap is 0m at both
  joins; both source/connector sections have zero closing cap faces. Render setup
  and private sample saving are API operations, separate from the UI gestures.
- `reopen/result.json`: installed-runtime reopen preserves both raw documents,
  plan, six placements, three design sources, the road connection and four wires.
  A fresh plan matches exactly. The0.8.75 reader keeps1.29 read-only with identical
  serialized content. The old source-copy file hash is unchanged.
- `ui-native/startup-native-crash.txt`: failed private driver attempt. Setting
  sidebar visibility during command-line file-load initialization caused an
  access violation before feature input. The preserved replacement driver defers
  workspace layout to a context-bound event-loop timer. Product bytes did not
  change for this driver correction.
- `render-save-mcp-076.json`: an initial render-only helper tried to hide a camera
  outside the current view layer and failed before rendering. Removing that
  unnecessary helper operation fixed it; no UI/test suite or product change was
  repeated. The successful two renders are in the separate corrected record.

`final-source.json` records source SHA256 above, ZIP SHA256
`a300802dd2553fb75d94070c67030aaee407c1f109eed0a159e397fdec6b2146`,
373 matching runtime files, installed module origin, one original user scene with
three object links and unchanged empty filepath/clean flag. Private processes
have exited, drafts/previews/draw handlers are zero, and the resource lease was
released. The current `quit.blend` remains
`982217dff18181e0a67cb939a58b7cf5f4138606bcb9422ca7f7345dc69a27d7`.

The occupied specimen is copied from the verified 0.8.73 file; loading it, adding
an explicit scene region and initial selections are API fixture preparation.
Subsequent native panel events are recorded separately. It is not a full M/F
scene or a new performance measurement.

## Open gates

Inter-village water, broader road shapes, connected-village lifecycle editing,
full M and the remaining A–D requirements remain open. No new formal performance
claim is made. Historical 151.7ms cancellation, original movement/material goals
and 400-building stress failures remain recorded. Seven other environments stay
disabled until B passes. The historical missing recovery file remains
unrecovered; preserving the current recovery file does not repair that failure.
