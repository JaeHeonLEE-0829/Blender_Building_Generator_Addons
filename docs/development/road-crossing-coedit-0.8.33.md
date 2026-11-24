# Road/junction and crossing coedit — 0.8.33

The existing junction panel now offers **영향 횡단보도 함께 편집**, default off.
Without consent, an edit that changes an existing crossing's exact road snapshot
is blocked and lists the affected junction/crossing/road/segment IDs. With consent,
the existing width, sidewalk and joint-height proposal updates every affected
crossing in the same transaction. The preview shows old/new references and
dimensions; IDs, authored crossing dimensions/offset/direction, exact asset binding,
country rule and opaque nested data survive. This is not a nearest-road resolver.

Existing membership, point and segment IDs must remain. Unsupported target changes,
locks, detached/direct edits, attachments, inadequate sidewalks, grade or protected
frontage conflicts remain blocked. The old connected-road point-edit restriction
and explicit sidewalk-facility reattachment requirement remain. No buildings,
parcels, plants, protected heights or unrelated roads are adjusted to make an edit fit.
Public document format stays Environment 1.18 / City 1.2 / VillagePreset 1.0.

`core.road_crossings.coedit` preserves opaque snapshot fields while refreshing
known values. Existing `road_junctions.propose` → road runtime → PlanDiff/ChangeSet
→ combined Transaction/Blender Adapter performs publication and recovery. Actual
old parent/paint geometry and transforms, late raw/settings/native-property edits,
planned and final crossing contact/collision checks remain active. A newly added
obstacle in a widened corridor is rejected before writes.

The integrated sample exposed a separate correctness defect: ground evidence
constructed an incomplete document without fences, causing unrelated explicit
gate references to appear broken. The key now hashes the same base values and
junction list directly, with the **identical prior content-key formula**. Actual
broken gate references still fail document validation. No authority data changes
during diagnosis/key computation.

## Evidence and limits

Canonical evidence is `.local/environment-v1/full-goal-20261025/coedit-record.json`.
Source/install/ZIP: 310 runtime files, source
`69f3b0fa732730f73f3fb12dc03deffbabca65fa54596f9c58ab9a153204f8eb`, ZIP
`b6fca52adffa5305edd6fef49e708be604274453aed00d592c90bbebae4c0fd6`.
Actual loaded modules originate in the installed add-on folder.

Five initial pure tests and three native tests preceded the late-obstacle guard;
two native tests rechecked that guard and exact cancellation/failure/persistence
rollback on its source. One final-source pure test reproduces/fixes the unrelated
gate evidence defect and verifies the unchanged hash formula. These are different
execution sources; they are not one final-source suite.

Final-source actual MCP public operators verified default block, three-child
width 5m/sidewalk 3.5m coedit, API Undo/Redo with exact raw restoration, a T junction
height of 0.273m, insufficient sidewalk block/cancel, save and test-file reopen.
The copy contains 18 parcels, 13 buildings, 9 designs, 388 plants, 10 junctions and
5 crossings. The extra three-junction island was fixture preparation, not UI
road creation. All design/city/environment reconciliation and regenerated plans
match after reopening. The immediate load-post combined assertion failed without
isolating its exact stage; the retained later diagnostic and settled proof verify
the final state without repeating file open.

The private window became foreground. Interactive native-event guards were kept,
so **native field/button input and native keyboard Undo/Redo for the new option
remain unverified**. MCP operator/RNA calls, the real panel screenshot and API
Undo/Redo are recorded precisely; they are not native click evidence. No Computer
Use, OS input or activation command was used. This evidence gap remains required.

Actual serial Eevee network/raised-T-ramp renders were inspected. The initial
whole shot was blank because its temporary camera clip end was too short; that
failed image is preserved, and only the whole shot was repeated with a sufficient
clip range. The whole image is a fixture inventory overview, not an F/art gate.

Both private GUI processes were closed through MCP with `os._exit`. The original
user scene's inventory and exact transforms match the 0.8.32 baseline: one scene,
three object links, dirty false, no drafts/previews/handlers/jobs. The original
global `quit.blend` remains missing and its preservation remains **failed**.

No formal performance pass is claimed. Historical cancellation 151.7ms, original
1s/0.5s targets and 400-building stress failures remain. A/B1/B2/C/D, full F/W/M
and final gates remain unfinished; the other seven environments stay disabled.
Next approved work is direction-bound stop/direction/pedestrian/speed signs, while
the native control evidence above stays pending.
