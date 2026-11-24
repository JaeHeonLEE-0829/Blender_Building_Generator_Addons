# Exact selected-plant UI roundtrip — 0.8.82 and083 follow-up

Installed081 compatibility testing found that selecting an existing plant and
applying unchanged controls rounded stored XY/yaw through Blender's UI float
properties. This was a real preservation failure, not an acceptable tolerance
or a test-only difference. The original native failure and values remain in
`vegetation-foliage-081/native/result.json`.

The fix records a UI selection receipt: point/ground identity, a digest of the
current authoritative row/frame, and exactly displayed control values. It does
not store another authoritative position. Unchanged displayed scale/yaw use
the authoritative doubles; unchanged displayed position does not make a move.
Every actual float32-step change remains an edit. Stale point/frame/tail receipts
require explicit reselection. Actual edit detection and reconciliation remain
unchanged. Successful UI EDIT refreshes its display receipt for another edit.

Pure5 focused checks and installed082 native2 methods passed: the published
resource5 file reopens without visual migration; unchanged EDIT retains rows
and actual prototypes; a single float32 yaw step is respected; cancellation
after actual scatter writes and PRECOMMIT failures restore raw documents/plan,
all resource IDs and native data references/values.

A separate082 probe then reproduced a legacy procedural-population limitation:
PICK projected stable IDs correctly, but the new receipt lookup only searched
already authored rows and incorrectly reported the chosen ID missing. Raw
documents and resource IDs stayed exact. It is retained as a failed case, not a
pass.083 reuses the same existing deterministic `prepare` projection for that
lookup and retains stored height when position was not edited. Existing support
validation still rejects changed or missing ground; no tolerance is relaxed.

Evidence roots are `vegetation-precision-082` and `vegetation-legacy-pick-083`
under `D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence`.
Each records executed source separately. Resource6/Asset1.1 foliage geometry is
unchanged across081/082/083. Corrected foliage renders and actual UI evidence
are still pending; do not credit the080 UI to these later sources. Full Goal,
A/B1/B2/C/D/fixedFWM and historical performance failures remain open.
