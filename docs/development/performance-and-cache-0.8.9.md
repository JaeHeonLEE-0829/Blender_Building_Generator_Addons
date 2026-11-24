# Stage A cache safety and practical workloads — 0.8.9

A/B1/B2 and the hillside final gate remain open. All seven other environment
generators remain disabled. No missing requirement is removed or reclassified.
The [0.8.8 requirements review](performance-and-cache-0.8.8.md) remains the
starting acceptance inventory; the evidence below updates particular cases only.

## Implementation

Two failures were reproduced on the original 0.8.8 source in private roots:
single-file `write` replaced a file created between checking and publication;
two real processes admitted 10 bytes each under a 10-byte quota, then registered
20 bytes. Gates expose the actual interleavings; they do not establish a random
frequency. `baseline-088-races.json` retains this evidence.

Managed writes now hold one index lock across admission, eviction, publication
and commit. Both batch and single writes use no-replacement publication and
verify existing registered bytes; immutable reuse still works at full quota.
Missing registered bytes require physical-space admission, while net quota
accounts for the stale registration. External disappearance after admission is
not an excuse to allocate unreserved bytes. Busy stores remain disposable misses.

Migration captures manifest evidence and a read lease under the same lock and
holds source/destination protection through verified copy/readback. It rechecks
leases acquired after enumeration. Used timestamps may change without invalidating
identity, but other changed manifest evidence is rejected. Original files never
move or disappear. An uncertain manifest commit rereads registrations before
cleanup; only newly created, still-identical unregistered files with the same
device/inode identity may be removed. A byte-identical external replacement stays.

Root configuration observes cancelled tile workers until their outer planning
session exits. Thumbnail scratch and output in different stores both get leases;
shutdown kills/joins workers before deleting temporary storage. Refreshed design
thumbnails publish a new content path if the original exists, protecting readers
and edits. Epoch/Blueprint checks reject late results. When persistent and scratch
fallback capacity are both unavailable, rendering does not start; existing
external images can still decode through bounded browser RAM. No persistent root
is selected for the user and reload opens no setup dialog.

Blueprint/schema/seed/quality/identity rules and actual scene observation,
postconditions and reconciliation are unchanged. Exact authority/plan/ChangeSet
comparisons cover cache paths. Large-bundle tests use a 9MiB bundle and two 5MiB
bundles: transport buffers retain at most 8MiB or one oversized bundle, are LRU
bounded, reread evicted files, and clear at planning-session exit. The component
64MiB budget is independent and is not a whole-process memory limit.

## Real process and filesystem conditions

One coordinated functional test launches actual independent Python processes:
competing writers, two readers, collection, migration, a lease arriving after
enumeration, and fresh-process readback after an injected post-commit exception.
Live leases protect both packed and legacy tile files, changed/unknown files and
original presets survive, and capacity never exceeds its admission quota.

An explicitly checked private NTFS directory receives a real deny-create ACL.
The OS returns `PermissionError`/errno 13. Deterministic planning and ChangeSets
survive failed writes and RAM reuse; the ACL is restored and subsequent writing
is verified. No user storage is modified. This tests actual ACL denial, not
actual device removal, controller faults, power loss or OS file-cache flushing.
The commit exception is an injected failure and is labelled separately.

## Mixed, partial and local-update measurements

One frozen driver on the archived 100-site/10-road input records cold plus 20
warm samples, process CPU, working/private/peak memory, generation work, verified
payload bytes, decoded member bytes and manifest I/O. No render or other test
overlaps. Whole-process CPU is not main-thread CPU; I/O counts are application
bytes/attempts, not physical disk traffic. The OS page cache is not flushed.

- One sparse lookup: cold 0.029s, warm p95/max 0.039/0.041s, CPU p95 0.047s.
  One whole bundle reads 1,524,095 bytes for a 1,394-byte member: 1,093x amplification.
- One member from each of four bundles: cold 0.081s, p95/max 0.088/0.089s;
  4,854,907 raw bytes for 16,118 member bytes: 301x amplification.
- All 800 lookups: cold 0.542s, p95/max 0.559/0.570s; four bundle reads,
  4,854,907 bytes for 4,789,764 member bytes: 1.014x. This is lookup-only, not
  full planner time and cannot be compared directly with the older 0.735s plan.
- Three packed and three legacy members: cold 0.016s, p95/max 0.020/0.025s;
  one pack plus three legacy reads, 20,272/20,019 bytes, 1.013x amplification.
- Seeded local height update: cold 0.098s, p95/max 0.043/0.043s; warm reads
  two cached members in one 10,099-byte pack. It reuses 400 terrain tiles and
  generates zero terrain/scatter tiles on warm repetition. Unseeded rebuilding
  of that updated input is separately measured, p95/max 0.774/0.897s.

Every session retains live byte verification. Sparse amplification and manifest
I/O remain real costs; these cases do not justify removing checks. Raw before/
after memory and separate manifest reads/writes accompany every sample.

## Whole-village observations

Six functional diagnostic observations import the original three designs with
139/123/477 components and the original vegetation into the archived six-building,
two-village scene. Two independent imports per mode are not a 20-sample p95 or
F25 benchmark. No other test/render overlaps; source, driver and support bytes
are frozen and recorded. None/disk/RAM preview times span 1.958–2.267s; complete
confirmation spans 21.036–22.071s, process CPU 26.781–29.172s. Multi-threaded process
CPU can exceed wall time.

The task's APPLY interval spans 16.305–17.352s, journal 1.839–2.009s, native
evaluation 0.488–0.613s, reconciliation 0.464–0.597s, persist 0.082–0.116s.
Three building preparations take 2.249–2.530s of observed active wall calls;
739 building adapter apply calls take 4.420–4.632s. These nested/worker observations
overlap task intervals and must never be summed or equated with the entire UI
interval. Explicit I/O/mesh observation/persistence calls remain in raw records.

All six imports fork independent design/authority IDs: building plan cache
hits are zero (three misses/puts), tile hits are zero (128 misses); each disk
confirmation writes one new tile pack. Same-authority cache timings do not
predict this workload. Reusable identity-independent templates would need an
explicit remapping contract preserving Blueprint identities and local vegetation;
no identity weakening is introduced here. Full import native realization and
cache-key reuse are substantive remaining work, rather than small-cache latency.

Confirmation operator-call maxima are 159.1–207.7ms in this instrumented diagnostic
run, exceeding 150ms. This is a retained observed failure, not formal acceptance;
it cannot be hidden by cancellation/movement timings. Preview cancellation and
normal deletion are separately recorded. After each normal deletion, all resource
count deltas are zero before test isolation cleanup; original authority differs
only in revision (+2 for successful add/delete), and plan components match exactly.
Failure/cancellation tests continue requiring exact raw documents and ID inventory.
Full-village cancellation after mutation has focused correctness coverage but no
20-repetition restoration p95 in this diagnostic driver.

Initial diagnostic drivers incorrectly required revision rollback after a
successful delete, then called a nonexistent plan method. Their failed logs remain.
A third diagnostic attempt was interrupted when support-driver metadata changed;
its timings are explicitly discarded. The final driver captures/checks support
bytes as well and all six final observations complete without driver/runtime edits.

## A acceptance still required

Compatibility, local coordinates, partial invalidation and managed caching are
implemented foundations with scoped tests. Device removal and broader lifecycle/
host scheduling conditions remain unverified. Whole independent-village import
is a separate workload from same-authority plan reuse. Full main-loop/viewport/
depsgraph/native-Undo intervals are not measured by operator call timing.

Complete F3/F25/F100/F400 depend on B1 editable ground/copy/link/apply modes,
parcel/road editors, fences/gates, junctions/crossings/signs, actual facilities,
poles/wires and specified counts. W needs B2 connected water and bridges; M
needs external ground and cross-village links. Archived fixtures omit these.
Those gates remain required and unpassed. Next architectural work is editable
external-ground ownership/copy and the three ground modes, alongside the remaining
A acceptance conditions; this is not an A-complete declaration or C activation.

Historical 200.9/169.8/160.0ms cancellation failures, the unresolved 177.7ms
invocation spike, the 0.8.7 152.3ms diagnostic profile, 0.8.8's initial 0.299s
small-disk p95, original movement/material targets and 400-building failures
remain in their original records. Fast subsequent samples do not erase them.

Exact final source/ZIP hashes, raw-file hashes, installation, actual MCP render,
scene restoration and final test results are indexed in
`.local/environment-v1/a-foundation-089/current-validation.json`.

## Final source and repeated planning/cancellation

Runtime SHA256: `63bfa6736cc0831b95b53d9ce6a63370eef33ea724b506c2a9e0cdc715cdff4f`.
ZIP SHA256: `162143e265e9160b50a7821d6f04430de5aec968251d0f2a64c9a4d9c9b03725`.

The archived 100-site/10-road, 910-component, 29,741-scatter input has cold plus
20 warm full-plan samples per mode. None/disk/RAM warm p95 is
17.216/0.740/0.165s. No-cache maximum 20.642s remains in the raw record; its
exclusive cause is not established. Disk cold is 17.648s; disk warm max 0.743s,
CPU p95 0.734s. Disk warm verifies four complete packs (4,854,907 bytes),
800 members (4,789,764 bytes), two index reads (112,562 bytes) and two metadata
writes (about 56,681 bytes). Disk cold writes four payloads, 4,854,907 bytes,
and nine metadata files/updates, 164,627 bytes. RAM warm performs no payload or
manifest I/O. Full before/after/peak working set/private memory and CPU are in
the indexed samples; these are whole-process costs. Cache-hit terrain/scatter
generation is zero, versus 400 each without cache. Input/plan hashes are exact.

100-building cancellation has cold plus 20 samples before mutation and 20 after
actual mutation. Measured-call p95/max is **71.1/151.7ms**, so the maximum 150ms
criterion **fails on this source**. Every repetition still restores exact raw
documents/plans, every resource ID and actual environment/city reconciliation.
The old fast results are not substituted for this current failure. This is
operator/cancel timing, not a guarantee over the entire event loop or native
Undo internals. The new full-village diagnostic call failure also remains.

Cancellation request-to-restored p95 is 0.069s before mutation / 0.429s after
mutation; including separate inventory and actual reconciliation it is
0.265/0.638s. Cold call maxima are 73.6/129.2ms. Receipt API, rollback, inventory,
reconciliation, cleanup and diagnostic I/O remain separately observable in raw
records. No nested active-call sum is reported as total wall time.

Repeated ordinary commands (cold, then 20 warm):

- 100-building move: cold 1.188s; p95/max 1.201/1.273s. Undo/Redo p95
  0.192/0.191s. Measured call p95/max 69.2/130.6ms. First warm repetition generates
  four terrain/scatter tiles and reuses 396 terrain tiles; the next 19 repetitions
  hit eight local RAM members, generate zero and reuse 400. All query only four
  local tiles, generate one site/no roads, and compile zero shared buildings.
  Remote regeneration remains zero; a collector assumption that every repetition
  must regenerate four tiles was corrected against actual RAM-hit evidence.
- 477-component material on the three-building specimen: cold 1.399s;
  p95/max 1.323/1.375s. Undo/Redo p95 0.509/0.517s; call p95/max 70.5/130.9ms.
- Rigid three-building village move in the two-village/six-building specimen:
  cold 1.000s; p95/max 0.965/0.998s. Undo/Redo p95 0.229/0.224s;
  call p95/max 114.2/123.1ms. Every environment mesh pointer is retained;
  terrain/scatter generation, dependency queries and shared compilation are zero.

These ordinary-command samples satisfy the accepted 1.5s/1s bands within their
measured scope. The original 100-building 1s and material 0.5s goals still fail;
cancellation maximum and full-import diagnostic failures prevent an overall
performance-pass claim. No 0.8.9 repeat of the 400-building stress, height brush,
material-25/100 or 3/25-building move is claimed. Their historical results stay
attached to their actual sources, including the unresolved 177.7ms invocation.

Full-plan cache mode details: cold none/disk/RAM 16.591/17.648/16.927s;
warm maximum 20.642/0.743/0.178s; CPU p95 16.781/0.734/0.172s.
Warm working set ranges are 503.6–505.3 / 394.9–453.6 / 471.3–471.3MiB,
private memory 569.2–570.3 / 456.5–515.6 / 543.3–543.3MiB. Memory belongs to the
whole private Blender process and is not a cache-only allocation estimate.

Final-source checks: 284 pure tests; 58 focused Blender tests (environment 13,
village 13, cache 13, asset thumbnails 3, recovery 4, appearance 6, observation 6).
Actual source/preset thumbnails have identical pixels and safe cancellation.
Native browser input passes 28 checks; global `Temp/quit.blend` SHA256 remains
`d63e1828be6346edca4b755c03e1071e36683c4df55869e3ffc3ca818bc796f8`.
Original 0.8.4 copy reopening retains both authority hashes and six placements,
with zero terrain/scatter generation. Architecture verification and diff checks
pass. These test counts do not establish full feature/stage completion.

Loaded 0.8.9 in Blender 5.2.2 LTS is registered and all 215 runtime files/file sets
match workspace, installed add-on and ZIP. The dedicated Blender MCP tool performs
actual transactions, packed-cache verification, independent imports, 1mm frame
alignment and rigid mesh reuse, followed by an 800x500 Eevee render at
`.local/environment-v1/mcp-089/two-villages.png`. Original one user scene/three
object links, transforms, World/compositor references, texts and selection are
restored; test Blender IDs are zero. Render Result remains 0x0, Viewer Node
256x256. No permanent user cache root was selected and no commit/push was made.

A deliberately interrupted private diagnostic left one empty directory under
the private evidence root. Automatic approval review blocked its deletion by
policy without a more specific reason; it is preserved and recorded. It contains
no files and is separate from the zero-residue Blender ID checks. No further
deletion was attempted.

## Additional whole-village diagnostics and callback boundary

A second frozen whole-import driver installs its hooks before registration and
asserts that modal calls are actually observed. Its six observations retain the
same original components and authority checks. Confirmation is slower,
25.872–27.128s (process CPU 31.813–33.188s), preview 1.989–2.342s. APPLY task
intervals are 20.357–21.512s, journal 2.048–2.222s, evaluation 0.461–0.713s,
reconciliation 0.740–1.063s, persist 0.076–0.194s. Invocation/modal maxima
161.5–170.7ms still exceed 150ms. Earlier 21.036–22.071s observations and
207.7ms maximum remain in their original files; neither set is a formal p95.
The drivers differ in hook-registration/check metadata, so these sets are not
combined into an acceptance distribution or an exclusive-cause comparison.
Both have zero independent-import plan/tile hits and zero post-delete resource
count increases. No unchanged fixture is reclassified as F25.

Whole-village cancellation diagnostics additionally instrument source disposal.
One observed actual-mutation cancellation takes 3.525s to restore / 3.587s through
external inventory/reconciliation. Three `discard_source` calls take 3.269s active
wall/3.250s process CPU; environment restoration 0.108s, diagnostic I/O 0.155s,
external reconciliation 0.059s and inventory 0.002s are separate observations.
These calls may overlap higher-level boundaries and are not summed.
This identifies source disposal as substantive remaining cleanup work.

Callback hooks are not an event-loop bound. A before-apply cancellation can finish
without an observed TIMER or cancel callback; a new overstrict driver assertion
incorrectly rejected that case. Its failure logs remain. The final diagnostic
reports actual invocation/modal/cancel callback counts rather than claiming
complete coverage and still requires callbacks after actual mutation. Source
disposal can exceed the recorded hook maxima, so low hook maxima never establish
a 150ms cancellation guarantee. Exact raw authority, every Blender ID and actual
reconciliation checks remain mandatory and unchanged. This is functional
diagnosis, not a 20-repetition full-village cancellation gate.
