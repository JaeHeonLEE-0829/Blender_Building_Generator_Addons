# User asset spatial inspection — 0.8.60

The existing asset registry now has a visual inspection panel. Choose an actual source mesh and a purpose, explicitly request starter metadata, inspect the captured asset's axes, dimensions, anchors, ports and clearance overlay, acknowledge the result, then register that exact copied asset. Source geometry, rotation/scale, materials, UVs and custom data remain unchanged. A separate explicit copy transform can adjust the registered copy. Changing inputs or the actual source after preview requires inspection again.

This uses the existing Asset anchors/ports/clearance/size_range and BuildingService projection. An optional versioned `org.buildingcreator.asset_spatial` extension records the chosen generic or semantic profile without introducing parallel coordinates or changing old records on read. Required failures exclude an asset from resolver candidates with reasons. Unknown profile versions fail closed while retaining the original payload. Suggested metadata is a starting point for user inspection, not inferred certification of arbitrary physical connectors.

The copied local mesh receives its declared adapter once in thumbnails. The prior double application of rotated/scaled source frames was reproduced and corrected. Captured-geometry thumbnails use renderer version 2 to avoid earlier derived images; original images and user files are not removed. Legacy external/OBJECT thumbnail frame behavior remains unchanged.

## Execution qualification

The raw evidence is under `.local/environment-v1/full-goal-20261025/asset-spatial-record.json` after final acceptance. Development stages must remain separate:

- `d5298bb37307`: five new pure cases; existing tests included a stale registry revision-count assertion, corrected only in the affected test. Native comparison initially held RNA arrays rather than copied values; that evidence tool was corrected and the affected cases rerun on the same runtime.
- `a29e36f6d9e7`: shared realization projection and explicit copy-transform cases, plus actual UI17/cancel/invalid-origin/registration/Undo/Redo and provisional save/reopen.
- `632d07cc4710`: persisted generic profile cases and actual UI17 for generic/GATE registration/Undo/Redo/save/reopen. No final-thumbnail claim.
- `32a5cec122af`: actual thumbnail matrix regression for captured/source adapter, explicit identity copy and unchanged legacy OBJECT behavior; focused final UI8 for a rotated/scaled source, actual thumbnail and Undo/Redo. Final renders and preservation proofs are recorded separately.

UI input request counts are not independent test counts. Intermediate failures are preserved. No formal performance or full F/W/M claim follows from these focused checks.

## Test-driver crash

The user-supplied crash log is byte-identical to the private test-process crash at `asset_spatial_profile_ui.py:47`. Startup called a sidebar visibility setter after opening the test file before a native window context was ready. Its RNA callback failed in `WM_window_get_active_workspace`. No production UI input had been sent. Context-dependent presentation and initial Undo were moved into the event loop with explicit window/workspace/area/region checks. Corrected private UI and reopen ran successfully; user process 20056 and its new restart baseline were checked separately. The first safe Python poll failure during driver correction is retained rather than reported as another native crash.

Crash evidence: `.local/environment-v1/full-goal-20261025/crash-060-profile-ui-20261027/`. This does not establish a GPU, MCP protocol or add-on-runtime cause. Historical loss of the original `b696…` recovery file remains failed; later recovery snapshots are separate preserved observations.

## Remaining scope

The full A–D Goal remains active. This panel and candidate validation do not establish completion of all asset replacement flows, architectural combinations, road responsiveness, B1/B2/final gates or complete F/W/M fixtures. The other seven generators remain disabled until the whole B gate. Existing performance failures and source-separated earlier results remain unchanged.
