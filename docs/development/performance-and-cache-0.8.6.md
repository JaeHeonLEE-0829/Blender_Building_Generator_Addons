# Rollback work and managed cache — 0.8.6

This is further stage-A implementation. A, B1, B2 and the complete hillside gate
remain open. The other seven environment generators stay disabled. The accepted
B1/B2/C/D scope and fixed F3/F25/F100/F400/W/M contents have not been reduced.

## Runtime and compatibility

Runtime source SHA256:
`4e57ff95285f913f611bbede5744bc2ed9deeea0581b2b94817bfb461f157a9b`.
Installable ZIP SHA256:
`7455a24e429b29be3b859fb396f48f58115c50f57aadf4939ace5bc8b2ffbafa`.

BuildingBlueprint remains authoritative. Core and generators import no bpy.
Changes still pass through PlanDiff, ChangeSet, Transaction and Blender adapters.
Environment 1.1, City 1.2, VillagePreset 1.0 and persisted plan identities are
unchanged. No cache setting is selected on the user's behalf, and registration
and reload do not open a setup dialog.

Rollback compares local RNA transforms as well as world matrices, data pointers,
custom properties and scene document values before writing. Nested, unknown
custom properties are captured independently. Placement locks and display size
are restored too. The combined environment/city adapter evaluates the depsgraph
once after restoration instead of once per child adapter. Actual mesh facts and
post-rollback signatures are still checked. Document-hash reuse requires exact
equality with the original immutable raw string; a later edit forces rehashing.

Environment and placement snapshots now hold Python value records and references
to the original mesh/collection, instead of allocating backup Blender Object IDs.
These adapters replace meshes rather than editing them in place and defer object
deletion until commit, so the original datablocks remain available for rollback.
The write set and failure/resource checks remain intact. This removes backup ID
creation/deletion and the resulting unrelated depsgraph rebuild, rather than
merely moving the same work to more timers. Building source snapshots outside
these adapters retain their existing implementation.

## Cache behavior

- Explicit **copy from existing verified cache** reads an owned managed-v1
  manifest, verifies each payload and the destination readback, and copies only
  supported derived plan/tile/thumbnail/RGBA entries. Source originals are never
  moved or deleted. Changed, missing, oversized and leased entries are skipped;
  scratch/invalid files are excluded. Untagged older folders cannot establish
  ownership and are refused without adopting their contents. This is not a
  general importer for arbitrary historical cache directories.
- Copy runs in a file-only worker. Esc stops between entries; completed verified
  derived copies remain usable. The UI states this explicitly. Reload cancels and
  joins the worker before releasing stores. No scene transaction starts for this
  cache-copy operation.
- Terrain and scatter tile plans use a source/resource namespace, content key,
  canonical component payload and verified content hash. A bounded RAM cache
  retains up to 64 MiB of canonical payload bytes; Python overhead and process
  memory are measured separately. Frame-local plans keep mesh and vegetation
  position/species/variation/scale/rotation identity semantics.
- One planning batch leases the existing tile entries and reads its manifest
  once. Every requested file still passes live size and SHA256 verification.
  Last-use metadata is merged once at the end without replacing changed evidence.
- A full, busy, inaccessible or reserve-limited persistent cache does not change
  the selected preference or release active leases. Derived thumbnails use a
  disposable session store; decoded previews can fall back to a bounded 64-image
  RAM cache. Tile/whole-plan disk failures retain RAM or recompute the same result.
  Writes refuse to replace unregistered or user-modified files. Original presets,
  covers, resources, HDRIs, organization and recovery records are outside eviction.

## Evidence and interpretation

The machine is the i5-6600 / GTX 1060 6 GB reference machine. Benchmarks, tests and
renders run sequentially in private processes. Cold observations are separate
from 20 warm repetitions; nearest-rank p95 is used. The archived scale fixtures
lack approved fences/gates/facilities/poles/wires and are timing fixtures only.
They are not approved F scenes; the two-village foundation fixture is not M.

Raw records and exact source revisions are indexed by
`.local/environment-v1/a-foundation-086/current-validation.json`. Operator-call
measurements do not establish a 150 ms bound for the entire Blender event loop,
depsgraph work outside those calls, or native Undo/Redo. External test-side full
reconciliation is timed separately from production cancellation completion.
Active nested call rows overlap and must not be added together; process CPU
includes all process threads.

Earlier private browser exits produced Blender's global temporary `quit.blend`.
That recovery file is retained, not treated as managed cache or deleted. The
final browser driver exits its disposable process after cleanup without writing
that global recovery record. The open user scene is never loaded from a fixture.

The 0.8.5 200.9 ms cancellation failure remains recorded in
[the 0.8.5 report](performance-0.8.5.md). A diagnostic run on that exact source
reproduced over-200 ms calls. It identified repeated document hashing, duplicate
depsgraph evaluation and backup Object lifecycle work. The first 0.8.6 candidate
still failed: source `728c6dafeeb6` measured maximum 169.8 ms in 20 cancellations
per boundary. Line profiling attributed 1.206 s across eight diagnostic restores
to the final native view-layer update; resource scanning was 0.061 s. These
profiled observations explain work, not acceptance p95.

The final value-record snapshot source measures cancellation at a deterministic
post-snapshot/pre-mutation boundary and immediately after a real environment
mutation. This avoids missing a short APPLY stage by timer polling. The earlier
stage-polling driver failed to inject one cancellation after two samples; that
incomplete run is retained as a harness failure and supplies no p95. Each complete
attempt requires CANCELLED, exact raw document/plan restoration, complete Blender
resource-inventory equality and actual environment/city reconciliation. Failure
injection before, during and before publication remains covered by focused village
tests. This does not complete every approved late-thumbnail/HDRI/VFX/package
failure matrix.

## Final-source measurements

All values here belong to source `4e57ff95285f`; cold samples remain in the raw
records. The 3/25/100-building movement p95 values are 0.346/0.554/1.097 s;
height-brush p95 values are 0.541/0.850/1.693 s. These satisfy the agreed total
time bands on the archived incomplete fixtures. The original 1 s move target is
still missed at 100 buildings. A 25-building invocation reached 177.7 ms; this is
a retained maximum-call failure, despite its fast total and call p95. Attribution
of that invocation spike is unresolved; aggregate diagnostic I/O rows alone do
not establish its exclusive cause.

The missing material-25/material-100 measurements now have 20 samples each:
p95 0.387/0.382 s on the selected 123-component design, with Undo/Redo below 1 s.
The separate 477-component design measures apply 1.343 s, Undo 0.526 s, Redo
0.498 s p95. Its agreed 1.5 s total band passes; the original 0.5 s target fails.
Native Undo/Redo durations are not covered by the 150 ms operator-call claim.

Two complete 20-per-boundary cancellation runs are retained. The first measures
call p95/max 70.7/142.6 ms. The additional instrumented run measures 71.8/160.0 ms,
including three post-mutation calls over 150 ms. **Cancellation maximum remains
failed.** Its request-to-restored p95 is 0.069 s before mutation and 0.409 s after
mutation; the earlier run measured 0.064/0.483 s. The request setter, transition
to rollback, adapter restoration, post-rollback signatures, diagnostic I/O, test
resource inventory and full test reconciliation have separate raw fields. After
mutation, the latest request-to-external-verification p95 is 0.610 s, which includes
the extra test-side reconciliation, rather than hiding it in restoration timing.

The final diagnostic-only line profile attributes 0.613 s across eight restores
to native view-layer update, compared with 1.206 s in the earlier candidate;
resource scanning remains 0.063 s. The two are diagnostic explanations, not a
replacement for the failed unprofiled 160.0 ms maximum. Snapshot creation now
allocates zero Blender IDs, and snapshot cleanup no longer deletes backup IDs.

For a six-building/two-village foundation scene, moving the three-building village
has p95 0.963 s. Each attempt retains all environment mesh pointers and records
zero terrain/scatter generation, dependency queries and shared-building compilation.
The 100-building local move generates four local terrain/scatter tiles and reuses
396 terrain tiles; focused factory-call and object-identity checks require zero
remote regeneration. No shared building is recompiled in the measured local edits.

The 400-building archived stress run measures movement 3.939 s p95 and measured
call p95/max 217.2/263.1 ms: failed. It remains separate from standard interactive
acceptance and is not a facility-complete F400.

In separate private processes on identical three-building/530-plant input,
no-cache/disk-hit/RAM-hit full-plan p95 is 0.126/0.405/0.017 s; process CPU p95 is
0.125/0.391/0.016 s. Cold is 0.126/3.372/0.124 s. Each hit run reuses all 128 tile
entries without terrain/scatter generation. Disk reads 267,563 payload bytes and
about 75 KB of index data, writes about 48 KB of metadata in two writes per plan;
RAM has no tile/index I/O. Process working sets are approximately 306 MB and
private memory 371 MB, with before/after/peak values per sample in the raw files.
OS page cache is not flushed. Disk hits remain slower than this cheap input's
generation, and cold persistence still performs per-entry writes. Broader cache
scale, batching of cold writes and end-to-end complete-fixture performance remain
open. A faster RAM hit does not supersede the disk result.

## Open gates

Final measurements are recorded below and in the machine-readable index. They
do not erase historical failures or transfer approval to complete fixed fixtures.
Disk tile transport must be assessed separately from RAM reuse: verified disk
hits can still cost more than generation on the small archived input. There is
no claim that persistence makes every terrain input faster.

Editable external ground copies, village existing-ground connection/application,
resource packaging, all B1 editors/facilities/HDRI, B2 connected water/bridges and
separated VFX compositing remain incomplete. Full CPU/memory/cache coverage over
approved complete fixed fixtures, the complete cache-related scene-import failure
matrix, first-scene acceptance and C/D remain open. No commit or push was made.

## Installed verification and restoration

The final source passed 259 pure tests and 44 focused Blender tests: environment
13, village 13, cache runtime 5, asset thumbnails 3, recovery 4 and appearance 6.
The separate design/source thumbnail script rendered identical PNGs and checked
deduplication/cache/cancellation. Native two-pane browser input passed 28 checks,
including GPU preview textures, multi-selection/drag, organization Undo/Redo and
Esc. Its final exit preserved the existing global recovery file hash.

The installed 0.8.6 package was reloaded in Blender 5.2.2 LTS. Every installed
runtime file equals both the package and workspace source. The final MCP run
checked real publication, rigid frame/mesh reuse, independent second import and
an actual 800 × 500 Eevee render, then restored the original unsaved `Scene` with
Camera/Cube/Light: one scene, three linked objects and zero remaining test IDs.
World/compositor references, texts, transforms and selection were preserved.
The render is `.local/environment-v1/mcp-086/two-villages.png`.

A fresh private process reopened a copy of the original 0.8.4 two-village file.
Both authoritative hashes and all six placements survived, with zero terrain or
scatter regeneration. Its file is under `compatibility-084-to-086/`; the original
fixture and live user scene were not replaced. Repository architecture checks
and `git diff --check` passed. The machine-readable index contains exact raw-file
hashes, cold/warm records, CPU/memory/I/O data and retained failures.
