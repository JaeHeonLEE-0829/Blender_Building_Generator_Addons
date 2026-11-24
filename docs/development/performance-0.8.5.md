# Environment metadata work — 0.8.5

This is a further stage-A slice, not completion of A, B1 or B2. The other seven
environment families remain disabled. The full accepted A–D scope is retained.

## Change and compatibility

`PlannedComponent` keeps immutable spans of canonical geometry fields. Frame
metadata changes reuse these bytes and preserve unknown geometry/header fields.
Legacy noncanonical constructors still canonicalize through the existing reader.
There is no schema or persistent hash change. Terrain, scatter coordinates,
species, variation, protected elevations and building design authority are kept.
Opaque fields at the plan payload root are retained too, including fields whose
canonical sort order puts them before the component header. Stored geometry is
indexed once on its first metadata query; subsequent frame edits retain those
immutable spans rather than repeating that decode.

Seeding a frame planner recovers its local immutable entries and seeds the framed
cache too. Unchanged villages keep the same plan objects; moving one frame changes
only its wrapper. Small metadata queries used by transaction routing no longer
decode the complete geometry. Local edits skip dependency queries and candidate
seed construction for remote tiles whose cached geometry is unchanged.

The environment adapter builds an identity index only inside one synchronous
apply slice. It discards that index at every transaction yield. Postconditions
still enumerate actual Blender objects, and mesh/shader observations remain in
place. A regression test inserts a duplicate after a yield and requires rejection;
rollback restores the original objects and documents.

Runtime source SHA256:
`20593dcd78018ffa615e9f002cf67e3dc2a5b7d51a8e9b672adff06678c888aa`.
Installable ZIP SHA256:
`a6eefa5dcaf3d5e6d1462416db323bcfe8ec00c314f536132740ab66938d7991`.

## Scope of evidence

The final pure suite passed 254 tests. Focused Blender suites passed 12 village,
10 environment, 6 appearance and 4 recovery tests. These counts establish only
the tested behavior, not completion of the approved environment plan.

Runtime verification uses private Blender processes and an isolated MCP scene.
The user's currently open Blender contained one scene and three object links;
these were preserved through installation reloads and final MCP verification.
No existing scene, text, selection, World or compositor reference was replaced.

The native journey uses the archived 0.8.3 starter. It retains original source
component counts 139/123/477 and all existing vegetation. It performs 24 checks,
renders two villages/six buildings and reopens the saved file in a new Blender
process. Reopening reconciles both documents and regenerates zero terrain/scatter
tiles. This foundation scene is not facility-complete F3 or M.

Native journey timings are single-run observations and overlapped MCP work.
They are excluded from p95 performance evidence. The baseline 0.8.4 diagnostic
has three profiled samples and is likewise excluded from formal classification.
The native journey was recorded on intermediate source `6f3d3d9e9dc5`; the final
patch additionally retains opaque plan-root fields. The installed final source
was reloaded and rendered again via MCP. A private copy of the original verified
0.8.4 two-village blend was reopened/reconciled on the final source: both original
authority hashes and all six placements remained identical, with zero terrain or
scatter regeneration. The original 0.8.4 evidence directory was not rewritten.

Twenty-sample movement/brush/material runs use the unchanged archived starter and
25/100-building terrain/scatter fixtures. They do not contain the approved fence,
gate, intersection, facility, pole and wire inventory. Timing results cannot close
the F3/F25/F100 gates. Reports include source/fixture hashes, cold commands, raw
samples, native Undo/Redo, CPU, memory and work counts. Active-call rows overlap
when nested and must not be summed; CPU is process-wide, including other threads.
Movement cancellation is sampled at PLAN and APPLY once each, with request-to-
restored latency separate from command latency. Those probes are not twenty-run
cancellation p95 evidence. Their measured main-thread calls nevertheless count
toward the 150ms maximum; they are not hidden by the normal-command maximum.

Intermediate source `6f3d3d9e9dc5` recorded a failed 100-building brush p95 of
2.048s and a 203ms cancellation call. These immutable reports are retained under
`.local/environment-v1/performance/`; a later faster run does not remove that
failure. One intermediate 25-building run overlapped reopening and is excluded.
An attempted run with a nonexistent scale-fixture suffix produced no performance
report; the runner now validates all chosen input files before starting and allows
separate starter/scale suffixes.

## Final-source timing results

The final-source runs were serial on the i5-6600 / GTX 1060 6GB workstation.
Each result below has one separately recorded cold command and 20 warm samples:

- Archived 3-building starter: movement p95 0.482s, height p95 0.680s.
- Archived 25-building fixture: movement p95 0.564s, height p95 0.798s.
- Archived 100-building / 29,738-plant fixture: movement p95 1.202s,
  height p95 1.774s; movement Undo/Redo p95 0.186/0.177s.
- The starter's 477-component design: material apply p95 1.374s,
  Undo/Redo p95 0.494/0.503s.
- Two-village/six-building foundation: moving the three-building village p95
  1.097s, Undo/Redo p95 0.234/0.228s. All environment mesh identities were retained.

The gate still **fails**. A measured 100-building cancellation call is 200.9ms,
above the 150ms maximum. Request-to-restored observations were 0.162s before
planning and 0.600s at APPLY. The 1s movement and 0.5s material original goals
also remain unmet. This update does not claim that all event-loop/depsgraph work
fits in 150ms: main-thread rows cover measured operator and cancellation calls;
native Undo/Redo restoration is reported separately as a whole call.

Each 100-building move generated four terrain/scatter tiles and one site, queried
four tile dependencies, reused 396 remote terrain tiles, generated no road and
compiled no shared building. A brush generated six local terrain/scatter tiles,
queried six dependencies and reused 394 remote terrain tiles. A rigid village
move generated no terrain/scatter/buildings and queried zero tile dependencies;
132 changed frame wrappers and 132 unchanged wrappers were recorded.

Whole-run process CPU / measurement wall time were 48.67/36.88s for movement,
61.44/47.21s for the brush and 61.42/52.39s for material edits. These include cold,
20 warm commands, Undo/Redo and validation; they are not per-command CPU times.
Peak working sets were 1.037GB, 1.016GB and 1.162GB respectively (decimal GB).
Private-memory fields and active-call breakdowns are in each raw report. GPU
memory was not measured.

The current-source audit also lacks material-25/material-100 and F400 stress
reruns. Full facility-complete F3/F25/F100/F400 and M remain unverified. The
archived scale timing bands do not replace these missing fixtures.

Persistent managed-v1 disk-hit/exhaustion and complete no-cache/disk/RAM CPU and
memory comparisons remain open. No persistent cache root was selected for the
user. The retained 0.8.3 failures are not rewritten by faster observations here.

## Evidence locations

- `.local/environment-v1/village-native-085/current-validation.json`: final source,
  package, installed runtime, test counts, raw run links and incomplete gates.
- `.local/environment-v1/performance/audit-20593dcd7801-20261022T232403Z-3e4e81.json`:
  final-source timing failures and missing scale measurements.
- `.local/environment-v1/085-exact-test_*.err` and `unit-085-exact.log`: final tests.
- `.local/environment-v1/compatibility-084-to-085/reopen.json`: original 0.8.4
  authority hashes on the final source, using a private copy of the old blend.
- `.local/environment-v1/mcp-085/two-villages.png`, `mcp-0.8.5-result.json`,
  `installation-0.8.5.json` and `loaded-085-exact.json`: installed-source render,
  resource cleanup, restored user scene and actual loaded version/hash.
- `.local/environment-v1/village-native-085/`: the six-building foundation blend,
  render, recipe and intermediate-source native journey/reopen evidence.

The local installable package is `dist/building_creator-0.8.5.zip`. Existing
uncommitted/untracked work was retained. No commit or push was performed.

## Outstanding work

A still needs verified migration of older caches, persistent terrain tile caches,
cache-exhaustion fallback, full cache comparisons and facility-complete performance
fixtures. B1 ground modes, parcel/region/road/fence/vegetation editors, complete
assets and HDRI/resource packs remain incomplete. B2 connected water precedes
bridges and VFX compositor coexistence; C and D remain gated by B.
