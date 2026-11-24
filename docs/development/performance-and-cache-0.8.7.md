# Stage-A observation, invocation and cache work — 0.8.7

A, B1, B2 and the hillside final gate remain incomplete. All seven other
environment generators stay disabled. This update retains the full accepted
A–D scope and the complete fixed-fixture contracts; archived incomplete scenes
remain timing fixtures and cannot stand in for F3/F25/F100/F400/W/M.

Runtime source SHA256:
`0196a474c0f59264f06bcd855359ef7776a095576d211cf933c69684b9f21d66`.
ZIP SHA256:
`c486308bd9deabd3d6a18de79805b7ffb0c2c3ced61852f51ddd28a34328a732`.
The package is `dist/building_creator-0.8.7.zip`.

## Actual work removed

The 0.8.6 rollback profile attributed time to a native view-layer update, but
its nested call graph also contains the environment observation handler:
four callbacks spent 0.225 s inspecting 3,696 headers (profiled diagnostic only).
The handler is intentionally still active under MutationGuard: unrelated user
edits must invalidate prior evidence even while an add-on transaction runs.
This update does not disable it, skip object/mesh checks or widen a timer budget.

Observation reads the same writable semantic RNA fields through a cached bulk
attribute accessor, retaining array and enum-set normalization. Immutable exact
matrix row tuples replace per-element rounding and repeated scalar construction.
The node/shader/mesh checks and actual postconditions remain. A regression compares
the old field-by-field extractor with the new result and requires previously
detectable float32 matrix edits and modifier changes to stay detectable.

An initial experiment used a frozen mathutils Matrix. The deeper precision test
found that Blender Matrix equality tolerates some previously observable edits
(10.0 to 10.000000953674316). That experiment was rejected. Sources
`feb81bb64005` and `09396a852ea6` and their measurements are retained as rejected
intermediate evidence; they do not supply the final-source acceptance numbers.
The final source uses exact Python tuple equality and passes that precision test.

City invocation reads one current document pair, projects placements once and
reuses that synchronous input for collision/height/ground checks and design-shape
queries. Nothing survives a modal yield. The prior path loaded Environment three
times, City twice and projected the same placements repeatedly. Actual Blueprint
text is still read to detect edited source dimensions. No geometry/quality or
collision rule was reduced, and Blueprint/PlanDiff/ChangeSet/Transaction/Adapter
authority and existing data formats stay unchanged.

## 177.7 ms invocation investigation

A new `--profile-invoke` diagnostic wraps the actual bpy operator call and records
individual cProfile files plus GC callbacks. On the unchanged 0.8.6 source,
21 invocations did not reproduce the historical 177.7 ms spike: the largest
profiled observation was about 62 ms, including profiling-file overhead. The
profile identifies repeated document decode/validation/deepcopy as removable
work. It does **not** prove the exclusive cause of the old spike. There was no
large GC pause in those sampled invocations. Aggregate diagnostic I/O time is not
used as attribution for a specific invocation. The old failure remains recorded;
the historical spike's exclusive cause is still unresolved.

Profiled records never receive acceptance p95/pass classification. Normal-command
measurements and repeated cancellation records are evaluated independently.
The final-source invocation profile confirms Environment reads 3→1, City reads
2→1 and world projections 3→1 in a warm call; its execute cumulative time changes
from about 39 to 19 ms under cProfile. These are work/attribution diagnostics,
not acceptance p95. Both raw invocation/GC trace sets and their hashes are linked
from the current validation index.

## Cache I/O and byte verification

ComponentCache queues at most 256 writes or approximately 8 MiB of pending
payloads per flush. One bulk lease, quota/reserve collection and index publication
replace per-entry metadata rewrites. The bounded RAM cache remains separate.
An eviction pass that changes no entries no longer rewrites the same manifest.

Pure key addressing avoids duplicate path creation/resolution before a read.
The live I/O boundary still checks containment, ownership, leases, actual file
size and SHA256. Canonical transport is parsed and re-encoded once to verify
canonical bytes and embedded identity, then keeps those verified bytes/hash;
legacy noncanonical constructors retain their compatibility normalization.
Integral floats, duplicate keys, malformed JSON, nonfinite numbers, wrong identity
and hash mismatch are rejected. Unknown canonical root/header/geometry fields are
retained. Cache misses/failures cannot change the authoritative input or output.

Bulk publication never replaces an existing file. Atomic hard-link publication
also refuses a file created between checking and publishing; unsupported linking
or other disk errors use the existing RAM/recomputation fallback. Changed and
unregistered files are retained. Partial I/O failure removes only newly created,
still-identical, unregistered payloads; uncertain committed entries and subsequent
user changes remain protected. Tests inject a failure during publication and an
external-file creation race. No original resource or recovery record is adopted
as cache. Persistent-root selection, managed-v1 format, optional verified copy
migration, cancellation semantics and no-popup registration are unchanged.

## Final-source evidence

Two serial unprofiled runs contain cold plus 20 warm cancellations at each
post-snapshot/pre-mutation and actual post-mutation boundary. Call p95/max is
70.7/130.9 ms and 71.0/135.0 ms; both meet 150 ms within the measured operator-call
scope. Cold call maxima are 128.8/127.4 ms. Each attempt checks CANCELLED, exact raw
documents/plan, the complete resource ID inventory and actual environment/city
reconciliation. These are not the rejected intermediate-source results.

In the second run, request API p95 is 0.013/0.024 ms, request-to-rollback-stage
p95 0.025/0.157 s, and request-to-restored p95 0.069/0.385 s (before/after mutation).
Extra test-side resource inventory takes about 1.9 ms p95 and full actual-object
reconciliation about 0.205/0.206 s p95. Including those checks, request-to-external-
verification p95 is 0.271/0.586 s. Nested adapter restore, signature, snapshot
cleanup and diagnostic I/O calls are separate raw fields; they must not be summed.
Process CPU is distinct from main-thread wall duration.

The final diagnostic-only line profile attributes 0.494 s across eight restores
to view-layer update (including nested handlers), versus 0.613 s in 0.8.6;
resource scanning is 0.062 s. The profiled call maximum is 152.3 ms and is retained
as diagnostic evidence, never used as a passing latency sample. No guarantee is
made for the entire event loop, unsampled depsgraph work or instrumented execution.

Normal archived 3/25/100-building movement p95 is 0.382/0.493/1.114 s and brush
p95 0.556/0.642/1.439 s. The 25-building invocation itself is p95 9.6 ms, maximum
36.5 ms (cold 53.4 ms); the normal command's overall call maximum is 43.9 ms.
These samples pass their agreed timing bands. The historical 177.7 ms invocation
remains a failure with unresolved exclusive attribution. The original 1 s move
target still fails at 100 buildings.

Material-25/material-100 select the existing 123-component design: p95 apply
0.378/0.387 s. The separate 477-component design is p95 apply 1.300 s, Undo 0.497 s,
Redo 0.505 s, so the original 0.5 s material target still fails. The 400-building
archived stress run is p95 movement 3.326 s and call p95/max 216.6/223.3 ms: failed.
Its specimen contents and quality have not been reduced.

The six-building/two-village foundation fixture records p95 frame move 0.980 s.
All 20 attempts retain every environment mesh pointer, generate no terrain or
scatter, make no tile-dependency queries and compile no shared building. The
100-building local move still records four local terrain/scatter generations,
396 reused terrain tiles and zero shared building compilation. The focused
factory-call/identity tests continue to require zero remote tile generation.

For identical archived 3-building/530-plant plan input in separate processes,
no-cache/disk-hit/RAM-hit p95 is 0.127/0.265/0.015 s; process CPU p95 is
0.125/0.250/0.016 s. Cold is 0.124/0.850/0.125 s, with disk cold CPU 0.781 s.
Disk cold metadata writes fall from 385 (about 4.85 MB) to 3 (47,850 bytes),
and index reads total 87 bytes. The same 128 payloads/267,563 bytes are stored.
Warm disk hits read all 128 verified payloads, about 75 KB of index data and write
about 48 KB of lease/usage metadata in two writes. RAM has no payload/index I/O.
Working sets are about 306 MB; private memory is 354–371 MB, with per-sample
before/after/peak values in the raw data. Logical successful payload bytes are
distinct from metadata bytes and OS physical I/O. OS file cache is not flushed.
Disk hits still cost more than recomputation for this small input; neither RAM
speed nor fewer cold writes supersedes that result or proves F25 import timing.

The final source passes 264 pure tests and 50 focused Blender tests (environment
13, village 13, cache 5, asset thumbnails 3, recovery 4, appearance 6, observation
6). The separate design/source thumbnail script renders identical PNGs and checks
cancellation. Native two-pane browser input passes 28 checks and preserves the
global Temp/quit.blend hash. A copy of the original 0.8.4 two-village file reopens
with both authority hashes, six placements and zero terrain/scatter regeneration.

Installed 0.8.7 is reloaded and every runtime byte matches both ZIP and workspace.
Actual MCP publication, grouping, rigid movement, independent second import and
800×500 Eevee rendering run in an isolated scene. Cleanup restores the original
unsaved Scene/Camera/Cube/Light, World/compositor references, texts, transforms
and selection: one user scene, three object links, zero remaining test IDs.
The actual render is `.local/environment-v1/mcp-087/two-villages.png`.

## Scope and open gates

Raw current-source measurements, cold samples, CPU/memory/work/payload/index I/O,
installed-source verification, render and restoration are indexed by
`.local/environment-v1/a-foundation-087/current-validation.json`.
The i5-6600 / GTX 1060 6 GB workstation runs tests, benchmarks and renders serially.
OS file cache is not flushed. Operator-call timing cannot establish a bound for
the entire Blender event loop or native Undo/Redo. Nested active-call rows overlap
and must not be summed; CPU is process-wide.

The prior 0.8.5 200.9 ms, candidate 169.8 ms, final 0.8.6 cancellation 160.0 ms and
25-building invocation 177.7 ms failures remain in their original raw files.
See [0.8.6](performance-and-cache-0.8.6.md). Faster later samples do not erase them.

Complete fixed facilities and fixtures, broad cache scale/failure coverage, full
event-loop performance and the historical invocation attribution remain open.
Existing-ground village modes, editable external copies, resource packaging and
the remaining B1/B2 work are not implemented by this slice. C/D remain gated by B.
Existing modified/untracked work is retained. No commit or push was made.
