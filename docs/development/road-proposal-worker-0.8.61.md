# 0.8.61 — cancellable road and junction preparation

Road and junction UI previews now use the existing monitored modal flow. The existing pure commands and environment planner run on workers; an exact prepared-environment receipt is carried into the existing combined transaction. The confirmed path reuses that plan instead of generating it again. Original Environment roads/junctions, sites, parcels and BuildingBlueprint authority are unchanged; there is no public-format migration.

Projected coverage and contact enumeration are extracted from the existing native surface sampler into a bpy-free GroundProjection. The same finite triangle subtraction, spatial partition/order, 1e-8 missing-area threshold, surface-normal rule, contact points and support triangles remain. Actual BVH height queries stay on the owning Blender thread and return ordered copied values through the existing MainThreadQueries bridge. The worker receives no Blender references. There is no coarser geometry, larger tolerance or omitted validation.

Raw authority strings/settings are checked during every wait and before publication. Native observations before/after the coverage worker and at Apply detect intervening real edits, locks, missing objects and user attributes. The transaction adapter supports an optional yielding post-apply validator; it retains synchronous fallback for existing users. Road postvalidation verifies actual geometry/transform first, checks support on a copied projection with native heights, then compares fresh actual native facts again before publication. A failure or cancellation remains inside the same rollback transaction.

## Current focused evidence

Source `cfd841b9c64f6605cb813071ce04504dac93528324d60d8a02e9c61a461451bb`, ZIP `aba101e69cc80faabc9fe9fcae1c10c6ce678bd90f9bf0c749aeeb864df971d2`: actual installed 0.8.61, 370 matching runtime files.

- Pure11: new worker/extraction/missing-height/tiny-hole cases plus affected ground-coverage and query-bridge regression. Existing IDs/raw documents/reports match the original command under the same allocated IDs.
- Native7: exact comparison with the actual archived 0.8.60 native surface function, pure-worker/native-height thread ownership, one plan preparation, worker cancellation/stale input/raw/native lock refusal, actual edit during coverage, Apply fault/cancel/postworker-corruption rollback, existing fractional height/add/move/delete and small-hole preservation.
- Native3: existing T/CROSS grade/width/identity, silent junction corruption rollback and whole-network phase fault/cancel recovery.

These are distinct named executions. Initial raw logs and actual installed module origins are retained under `.local/environment-v1/full-goal-20261025/road-worker-061-native` and `road-worker-061-junction-native`.

Actual private installed UI made 25 input requests, not 25 independent tests: curve handles, cancellation during command/planning, preview/confirmation, native Undo/Redo, width/sidewalk changes affecting three roads and two junctions, and explicit 10% grade rejection. A repeated blocked preview captured the same case after layout redraw. Exact preview IDs survived confirmation and no full plan was regenerated. All nine Asset Text revisions were compared by ID/version/raw hash/multiplicity. MCP Eevee overview, junction near, curve near and entire prior integration extent were rendered; the last is coexistence framing only. Saved `ui-road-worker-061/RoadWorker.blend` SHA256 `205d7b8ed58cfda720d00ab29e3d6b6de5eff7dcbcea7028307e9ab50ed89f91` reopened with exact raw documents, plan, native signatures, Blueprint and Asset revisions and fresh reconciliation. The specimen retains 18 buildings and 689 plants; it is not F/W/M.

Private3464 closed without writing quit.blend. Actual primary1560 installed module paths and source/install/ZIP370 match; the fresh resumed user baseline remains exact, one scene/three object links, with no user file saved/opened. Current recovery SHA9b66 is unchanged. Full evidence and PNG hashes: `.local/environment-v1/full-goal-20261025/road-worker-record.json`.

## Limits and remaining gates

This is not a formal 150ms/2s/local-edit pass. Initial transport reads, native object observations, source/postchecks and some other geometry validators still have synchronous work. Worker movement alone is not a claim that all total work is reduced: the concrete reduction verified here is avoiding repeated full environment-plan preparation. Whole event-loop/native Undo performance requires separate contract-sized cold/warm20 evidence later. Historical failures remain, including source-specific multi-minute road waits and cancellation151.7ms.

Responsiveness remains FAILED/unfinished: observed Task elapsed curve preview40.631s/Apply49.632s, junction preview51.257s/Apply42.383s. Task elapsed omits some operator entry; observed gap5.0968s includes scheduling/redraw/evidence I/O. Neither is formal operator p95, and whole-stage totals do not identify an individual call's cause. This functional milestone does not resolve those failures. Next work reduces repeated exact support work while preserving tiny-hole checks and every native contact, rather than merely adding timer boundaries.

The full A–D Goal remains active. Seven other environment generators stay disabled. Original b696 recovery-file loss remains FAILED; later c48/9b66 observations and preserved copies are separate. No commit/push/reset/clean, user-file save/open or OS computer use.
