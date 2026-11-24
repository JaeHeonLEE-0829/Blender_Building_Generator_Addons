# Stage-A tile transport — 0.8.8

A, B1, B2 and the hillside final gate remain incomplete. All seven other
environment generators remain disabled. The accepted A–D requirements and fixed
fixtures are unchanged. This slice implements bounded tile bundles and expands
cache scale/failure evidence; it does not substitute planning timings for import
or complete-scene performance.

## A requirements checked against current code

- **Compatibility and authority: implemented foundation, partial acceptance.**
  Environment 1.0/1.1, City 1.0/1.1/1.2 and VillagePreset 1.0 readers retain stable
  identities and unknown data. Blueprint remains authoritative, Core/Generator
  remain bpy-free, and changes pass through PlanDiff/ChangeSet/Transaction/Adapter.
  A copy of the original 0.8.4 two-village file is the compatibility specimen;
  full portable user resources and unresolved native edits remain B1 dependencies.
- **Coordinates and reuse: implemented foundation, incomplete M acceptance.**
  Village-local XYZ/Z-yaw with unit scale, independent imports, shared internal
  designs and frozen local vegetation are implemented. Frame movement reuses
  geometry/meshes; local building edits invalidate local tiles only. External
  editable copies, link/apply ground modes and cross-village connections are
  missing B1 work. Therefore the archived two-village specimen is not M.
- **Cache: implemented managed store, broader coverage still required.**
  Explicit optional roots, owner/path/checksum/lease safeguards, verified copy
  migration, tile persistence and exhaustion fallback are implemented. This
  revision reduces transport file count and tests larger input plus combined
  migration/failure conditions. Whole village import, thumbnail RAM exhaustion,
  real device removal/ACL failure and multi-process contention are separate
  remaining acceptance cases. Injected file failures do not establish those cases.
- **Performance: incomplete.** Archived operator calls, cancellation, native
  Undo/Redo return time, process CPU/memory, generation work and logical I/O have
  explicit scopes. No full event-loop/depsgraph/native-Undo 150ms guarantee exists.
  Original 100-building move/477-component material targets and the 400-building
  stress failure remain independently recorded. The old 177.7ms invocation spike
  has no established exclusive cause; fewer document reads do not prove one.
- **Fixed acceptance scenes: not implemented or verified in full.** F3/F25/F100/
  F400 need B1 fences/gates, junctions, crossings, signs, facilities, poles/wires
  and the specified counts. W needs B2 water/bridges; M needs B1 external ground
  and village links. Existing timing specimens lack these assets. This is an
  explicit dependency, not removal of a gate or permission to enable C.

The next architectural dependency after the remaining A cache/measurement work is
B1's editable external-ground copy and the three ground modes, followed by the
region/parcel/road editors and actual facilities. Full F acceptance cannot be
completed by adding labels to the existing incomplete fixtures. A remains open;
this document does not authorize skipping its remaining requirements.

## Implementation and safety boundary

On the unchanged 0.8.7 source, diagnostic cProfile assigns about 0.179s of a
0.334s small-input disk-hit run to 128 live `_file` checks. On the archived
100-building input it assigns about 1.135s of 2.645s to 800 checks. Repeated
ancestor lstat/resolve operations dominate those checks. These are diagnostic
profiles, excluded from acceptance p95.

New tile transports use at most 256 entries or approximately 8MiB per write
batch, plus the final member. A bundle has a versioned binary magic, bounded JSON
directory and unchanged member transport bytes. The deterministic managed key
lists member tokens; no secondary catalog or document mutation is necessary.
Every planning session leases registered bundles, validates the live path and
reads/verifies the entire requested bundle's size and SHA256 before reuse. The
directory must cover the body exactly with unique expected members, integer
nonoverlapping spans and no trailing bytes. Each requested member still passes
canonical-byte, component-ID, payload hash, version and content-key checks.

One verified immutable buffer serves its members within that planning session.
Buffers are bounded independently of the 64MiB component cache: at most 8MiB or
one oversized bundle, with at most 16 retained entries. Buffers never survive a
planning session. Files are reread and reverified in the next session. A local
lookup may read unused members in its bundle; raw file bytes and decoded member
bytes are measured separately. Bundling trades eviction/read granularity for
fewer actual files; it does not bypass byte verification or cache ownership.

The existing managed-v1 index/marker format remains valid. Old individual JSON
tiles are still readable. Copy migration recognizes registered `.tilepack`
derived files, verifies source/destination bytes, skips live/changed/unknown
entries and retains completed copies on cancellation. Old versions ignore the
new suffix during migration. Persistent-root selection and user files are not
changed. Original presets, covers, assets, HDRIs and recovery/organization records
remain outside cache cleanup.

Publication retains the existing no-replacement hard-link boundary and uncertain
commit cleanup. Full/inaccessible/busy stores leave the identical plan in RAM or
recompute it. Changed or unregistered bundle files are not repaired or deleted.
Scene observation, actual edit detection, postconditions and reconciliation are
unchanged. Pure tests compare complete plans and ChangeSets across cache paths.

## Evidence scope

Fresh inventory corrects an earlier description: the small cached input has
three sites, one road, 132 plan components and **265 logical scatter rows**,
not the 530 stated in the 0.8.7 prose. Its archived blend SHA256 is
`21e0f62b3d7c8887ef06e207fd297145aaa2df04c39a3a25693eac3f63dc6853`;
blend, input-document and plan hashes equal the 0.8.7 cache report exactly.
No component or quality was reduced. The large unmodified input has 100 sites,
10 roads, 910 plan components and 29,741 scatter rows; the 29,738 count in movement
reports is after the local edit. These are input/output inventories, respectively.
Neither scene has the approved complete facility inventory.

The benchmark driver records the actual archived fixture/hash, sites/roads and
vegetation instances; cold plus 20 warm healthy/migrated samples; wall/process CPU; before/after/
peak working set and private memory; generator counts; RAM/disk/miss counts;
verified bundle bytes, decoded member bytes and actual payload/manifest I/O.
The benchmark-only `files` layout is a controlled comparison on the same runtime,
not a second production path. I/O counts are application-level successful bytes
and attempts, not OS physical device traffic. OS page cache is not flushed.

Migration setup is timed separately from plan cold/warm samples. Input document,
plan hash and source file bytes are checked for preservation. Private Blender
processes, benchmarks and renders run serially. The live user scene is only used
to inspect the installed version and to host an isolated MCP test scene whose
new IDs are removed after rendering.

Full, injected I/O failure and migrated-to-full scenarios use cold plus three
functional repetitions, with no p95 or performance-pass classification. The
healthy and successful/changed/cancelled migration modes retain 20 warm samples.

The initial new benchmark instrumentation erroneously looked for `points`
instead of `groups` when counting vegetation. It was corrected to match actual
scatter transport. Driver bytes are now captured at process start and saved
beside each report; final comparisons use one frozen driver. Initial reports
remain intact, including a small-input disk p95 of **0.299s**, max **0.386s** on
the same runtime. A later fast repetition does not erase that I/O/scheduling
outlier. Its exclusive cause is not established. The old input/plan hashes and
timings remain observations, with the initial inventory/driver metadata caveat.

Historical 0.8.5/0.8.6/0.8.7 failures and rejected intermediate sources stay in
their original files. See [0.8.7](performance-and-cache-0.8.7.md); later fast
samples do not erase earlier slow samples. Final results and exact source/ZIP
hashes are recorded in `.local/environment-v1/a-foundation-088/current-validation.json`.

## Final installed-source verification and measurements

Runtime SHA256: `f345424d02de416cac0ad1ed2660dc09518a8b64eddf13b67de8153b423bdf60`.
ZIP SHA256: `9228f2be75a28fe3eae5c7e093b27b1b170660df1e0517c714e6c9e6e575e25b`.

Every runtime file and the complete file set agree across workspace, ZIP and installed add-on. Loaded 0.8.8 is registered in Blender 5.2.2 LTS. Actual local MCP checks packed disk hits, authority/plan/ChangeSet equality, publication, grouping, rigid mesh reuse, 1mm alignment and an independent second import; an 800x500 Eevee render is `.local/environment-v1/mcp-088/two-villages.png`. Original one user scene/three object links, transforms, World/compositor references, texts and selection are restored, with zero test Blender IDs. The original Render Result remains 0x0 and Viewer Node dimensions remain 256x256.

Pure tests: 274. Focused Blender tests: 51 (environment 13, village 13, cache 6, asset thumbnails 3, recovery 4, appearance 6, observation 6). Source/preset thumbnail rendering gives identical pixels and cancels safely. Native browser input passes 28 checks and the global recovery-file hash remains equal. Original 0.8.4 copy reopening retains both document hashes and six placements, with zero terrain/scatter generation. These are scoped checks, not A/B completion.

Cache figures below use one frozen driver and separate private processes on i5-6600 / GTX 1060 6GB. Each healthy mode has one cold plan and 20 warm plans. Cold excludes scene loading and managed-root construction; migrated cache creation/copy is separate setup. No OS file-cache flush. Times are seconds; memory is whole process, not allocations attributed only to cache.

**small: 3 sites / 265 scatter rows.**

- none/packs: cold 0.128; warm p95 0.127, max 0.127; CPU p95 0.125. Working set 294.3–294.5 MiB, private 356.1–356.1 MiB. Raw: `.local/environment-v1/performance/cache-none-packs-healthy-starter-selection-f345424d02de-20261023T033047Z-052a69.json`.
- disk/packs: cold 0.172; warm p95 0.059, max 0.059; CPU p95 0.062. Working set 293.7–293.7 MiB, private 354.6–354.6 MiB. Raw: `.local/environment-v1/performance/cache-disk-packs-healthy-starter-selection-f345424d02de-20261023T033050Z-57b9a1.json`.
- memory/packs: cold 0.129; warm p95 0.018, max 0.018; CPU p95 0.016. Working set 294.2–294.4 MiB, private 356.3–356.3 MiB. Raw: `.local/environment-v1/performance/cache-memory-packs-healthy-starter-selection-f345424d02de-20261023T033052Z-b5c861.json`.
- disk/files: cold 0.844; warm p95 0.262, max 0.263; CPU p95 0.266. Working set 295.0–295.0 MiB, private 356.2–356.2 MiB. Raw: `.local/environment-v1/performance/cache-disk-files-healthy-starter-selection-f345424d02de-20261023T033100Z-b632c0.json`.

- Disk files actual I/O: cold 128 payload writes / 267563 bytes, 3 metadata writes / 47850 bytes; warm 128 payload reads / 267563 bytes, 2 index reads / 75432 bytes, 2 metadata writes / 47781 bytes. Verified member transport is 267563 bytes; packed directory overhead is included in file bytes.
- Disk packs actual I/O: cold 1 payload writes / 277861 bytes, 3 metadata writes / 9354 bytes; warm 1 payload reads / 277861 bytes, 2 index reads / 18244 bytes, 2 metadata writes / 9278 bytes. Verified member transport is 267563 bytes; packed directory overhead is included in file bytes.

Warm disk/RAM plans generate zero terrain/scatter tiles; no-cache regenerates 64 terrain and the same number of scatter tiles. RAM payload/index I/O is zero. Cold packed file count falls from 128 to 1 (small) and 800 to 4 (large).

**large: 100 sites / 29741 scatter rows.**

- none/packs: cold 16.992; warm p95 16.965, max 16.994; CPU p95 16.641. Working set 487.2–504.5 MiB, private 569.1–570.3 MiB. Raw: `.local/environment-v1/performance/cache-none-packs-healthy-scale-100-082-final-f345424d02de-20261023T033654Z-4a6914.json`.
- disk/packs: cold 16.833; warm p95 0.735, max 0.757; CPU p95 0.734. Working set 394.6–452.0 MiB, private 453.0–511.1 MiB. Raw: `.local/environment-v1/performance/cache-disk-packs-healthy-scale-100-082-final-f345424d02de-20261023T033727Z-7db0f8.json`.
- memory/packs: cold 16.555; warm p95 0.214, max 0.223; CPU p95 0.172. Working set 471.9–471.9 MiB, private 559.3–559.3 MiB. Raw: `.local/environment-v1/performance/cache-memory-packs-healthy-scale-100-082-final-f345424d02de-20261023T033750Z-b79827.json`.
- disk/files: cold 21.083; warm p95 2.011, max 2.127; CPU p95 2.000. Working set 404.1–444.7 MiB, private 461.8–506.1 MiB. Raw: `.local/environment-v1/performance/cache-disk-files-healthy-scale-100-082-final-f345424d02de-20261023T033853Z-3b616d.json`.

- Disk files actual I/O: cold 800 payload writes / 4789764 bytes, 9 metadata writes / 751693 bytes; warm 800 payload reads / 4789764 bytes, 2 index reads / 471834 bytes, 2 metadata writes / 298390 bytes. Verified member transport is 4789764 bytes; packed directory overhead is included in file bytes.
- Disk packs actual I/O: cold 4 payload writes / 4854908 bytes, 9 metadata writes / 164625 bytes; warm 4 payload reads / 4854908 bytes, 2 index reads / 112560 bytes, 2 metadata writes / 56684 bytes. Verified member transport is 4789764 bytes; packed directory overhead is included in file bytes.

Warm disk/RAM plans generate zero terrain/scatter tiles; no-cache regenerates 400 terrain and the same number of scatter tiles. RAM payload/index I/O is zero. Cold packed file count falls from 128 to 1 (small) and 800 to 4 (large).

Fourteen final cache combinations are indexed: eight healthy layout/mode/scale comparisons and six large migration/fault scenarios. Successful, changed-source and cancelled migration each have 20 warm plans; full, injected I/O failure and migrated-full have cold plus three functional checks only. All preserve input/plan hashes; source files stay intact; no lease is left. Changed/unregistered payload and no-replacement race tests retain user bytes.

**Current archived operator measurements, cold separate and 20 warm:**

- move-25: move p95 0.535s, undo p95 0.085s, redo p95 0.079s; call p95/max 25.2/44.6ms. Agreed archived timing bands met. Raw `.local/environment-v1/performance/move-25-f345424d02de-20261023T032301Z-d760c8.json`.
- move-100: move p95 1.224s, undo p95 0.193s, redo p95 0.175s; call p95/max 70.2/72.3ms. Agreed archived timing bands met. Raw `.local/environment-v1/performance/move-100-f345424d02de-20261023T032320Z-5247db.json`.
- material-3: apply p95 1.331s, undo p95 0.521s, redo p95 0.524s; call p95/max 70.6/124.1ms. Agreed archived timing bands met. Raw `.local/environment-v1/performance/material-3-f345424d02de-20261023T032359Z-cc7f08.json`.
- move-400: move p95 3.362s, undo p95 0.483s, redo p95 0.477s; call p95/max 219.0/231.6ms. Failed: move, main_thread.p95, main_thread.max. Raw `.local/environment-v1/performance/move-400-f345424d02de-20261023T032457Z-42db64.json`.
- village-frame-6: move p95 1.045s, undo p95 0.226s, redo p95 0.217s; call p95/max 115.2/121.0ms. Agreed archived timing bands met. Raw `.local/environment-v1/performance/village-frame-6-f345424d02de-20261023T032638Z-f3466d.json`.

The original 1s 100-building move and 0.5s 477-component material goals still fail; the current 1.045s village frame move also misses the original 1s movement target. 400-building stress still fails. Brush and material-25/100 timings were not repeated in this revision; their prior results stay attributed to 0.8.7. Local 100-building movement regenerates four terrain/scatter tiles, reuses 396 terrain tiles and compiles zero shared buildings. All village movement samples retain environment mesh pointers, zero terrain/scatter generation, dependency queries and shared compilation.

Cancellation: cold separate plus 20 samples per phase, operator-call p95/max 71.8/139.3ms. Exact raw documents/plan, complete Blender ID inventory and actual reconciliation are asserted every attempt.

- APPLY: request API p95 0.011ms; request-to-rollback-stage 0.025s; request-to-restored 0.069s; extra resource inventory 1.970ms; actual-object reconciliation 0.212s; request-to-external-verification 0.284s. Process CPU through restore/checks p95 0.062s.
- AFTER_MUTATION: request API p95 0.025ms; request-to-rollback-stage 0.163s; request-to-restored 0.410s; extra resource inventory 1.858ms; actual-object reconciliation 0.200s; request-to-external-verification 0.611s. Process CPU through restore/checks p95 0.641s.

Raw rollback active calls separately include city/environment restoration, actual post-validation, snapshot cleanup and diagnostic I/O. Nested rows overlap and must not be summed. A measured invocation/modal/cancel-call pass does not bound viewport drawing, whole event-loop scheduling, unsampled depsgraph work or native Undo/Redo internal intervals. The 177.7ms historical invocation cause remains unresolved.

New diagnostic profiles reduce `_file` calls 128→1 and 800→4, cumulative about 0.179→0.002s and 1.135→0.006s. Profile totals 0.334→0.086s and 2.645→1.058s are diagnostic observations only. Canonical/hash/identity validation remains, and is now the largest disk-hit cost in the large profile.

All raw file hashes, cold samples, work/memory/I/O, failure classifications, preliminary slow samples, compatibility, installation/render/restoration and the retained historical failures are linked by `.local/environment-v1/a-foundation-088/current-validation.json`. No commit or push, reset or clean was performed. A/B1/B2 and the complete F/W/M/final hillside gates remain open; C/D remain gated by B.

The current 25-building invocation is p95 9.0ms, max 9.6ms, cold 26.9ms.
This does not establish the exclusive cause of the historical 177.7ms spike.
Cold cancellation call maxima are 74.4ms before mutation and 133.5ms after mutation;
they are recorded separately from the warm call maximum of 139.3ms.
