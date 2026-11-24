# Village and cache implementation — 0.8.4

Current B1 slice: [0.8.17 vegetation brushes and the six-parcel editing workflow](vegetation-workflow-0.8.17.md).
The [0.8.14 safe parcel split/merge](parcel-topology-0.8.14.md) remains supported.
The [0.8.13 authored parcels and site/manual-placement references](parcels-0.8.13.md) remain supported.
The [0.8.12 polygon boundary editing and shared snapping](region-boundaries-0.8.12.md) remain supported.
The [0.8.11 terrain application](terrain-application-0.8.11.md) remains supported with its explicit limitations.
The [0.8.10 editable copies and connections](ground-modes-0.8.10.md) remain supported. Portable resource packaging and the rest of B1/B2/C/D remain unfinished.

Current stage-A work: [0.8.9 cache publication/lifecycle safety and practical workloads](performance-and-cache-0.8.9.md).
Earlier work: [0.8.8 tile bundles and requirements review](performance-and-cache-0.8.8.md).
Earlier work: [0.8.7 observation, invocation and cache batching](performance-and-cache-0.8.7.md).

The subsequent rollback, verified migration, tile persistence and exhaustion
fallback work is documented in [0.8.6](performance-and-cache-0.8.6.md). The
historical results and limitations below remain recorded for their own revisions.

The subsequent stage-A metadata work is documented in
[0.8.5 performance work](performance-0.8.5.md). The 0.8.4 evidence below is retained
as historical evidence; it is not a statement about a newly loaded runtime.

This implements an initial part of stage A of the approved integrated plan. It
does not close A, B1 or B2 and does not enable the other seven environments.
The full approved scope remains assigned to A–D; missing features are not
reclassified as exclusions.

## Implemented authority and workflow

Environment 1.0 and City 1.0/1.1 remain lossless readers. An explicit **기존 환경을
마을로 묶기** operation creates Environment 1.1 / City 1.2. One scene document
pair contains all villages. The environment owns rigid frames and each generated
entity identifies its owner/frame. Placement positions are local, with explicit
world projections for queries, previews, collision checks and generation. Missing
frames or mismatched owners fail; they never imply a world-origin fallback.
Combined transactions validate environment/site/placement links before mutation.

The village scope selector stores a stable ID. Its presentation enum cannot
silently select a different village after insertion, deletion or JSON sorting.
XYZ translation and arbitrary Z yaw are supported, with scale fixed at one.
Moving the frame changes realized object transforms and retains environment
meshes. Locked/detached parts, external edits and cross-village connections block
incompatible operations. Scene-owned library designs and other village users
survive village deletion. Terrain is retained by default in its original frame.

**마을 설계 저장 → 마을 추가 · 블록아웃 미리보기 → 마을 추가 확정/미리보기 취소**
uses a checksummed VillagePreset 1.0 JSON document. It embeds editable Blueprints,
forks design/component/placement identities on each import and retains internal
sharing. A changed scene pair invalidates the preview. Unpublished source scenes
and their resources are removed on cancellation/failure. Load, save, Undo/Redo
boundaries cancel pending village work and discard drafts before Blender releases
RNA references.

The current UI supports built-in resources and adding nonoverlapping preset
terrain. Specified ground and unmanaged nearby ground candidates are checked
before preview and again before publication. Existing-ground connection and
terrain-application modes are **not implemented** and are blocked explicitly.
User-asset packaging, village/environment/look browser providers, multi-selection
village transforms and scene-owned cross-village connection creation remain open.

## Vegetation compatibility

Grouping freezes the original scatter positions, species, variant indices,
scale, yaw and random keys in village-local space. Original tile-grid offsets
are retained, so migration does not alter the triangulated contact surface.
UUIDs and world transforms are excluded from variation. A stored layout checksum
protects the frozen layout. A bounded pure index partitions these points by local
tile; localized terrain edits do not repeatedly scan/hash the whole stored layout
for every affected tile. Index scans and contact evaluations have separate work
counters. Terrain edits update Z contact while preserving local XY and variants.

Earlier 0.8.4 fixtures lacking a layout checksum remain readable and unchanged;
their derived index key is computed without writing into the source document.
Frozen-layout density redistribution and the interactive vegetation brush are
still pending B1. The UI blocks unsupported redistribution rather than ignoring
the requested density.

## Optional managed cache

Registration opens no dialogs and creates no D-drive directory. The environment
panel offers a folder selector and **나중에 설정**. The proposed directory is
`D:\BuildingCreatorCache`; ownership is limited to `managed-v1` below the chosen
root. A pre-existing folder without a valid marker is refused. No persistent
selection, unavailable paths and deferred setup use a disposable session store
for thumbnail/browser/job files. Logical plans remain in RAM unless persistence
is explicitly configured.

Logical-plan disk keys include runtime source/resource bytes and generation
inputs. Derived source/asset previews, decoded RGBA and thumbnail job scratch
share the managed path provider. Thumbnail children render to scratch, publish
after successful exit and preserve existing preset covers on cancellation.
Owner markers, path containment, file manifests/checksums, process leases, disk
reserve and quota guard eviction. Unknown files and changed registered files are
retained. Unknown/live lease owners block eviction. Switching roots leaves the
old persistent root intact. Original preset JSON/cover PNG, user assets/HDRIs,
organization records, saved blends/renders and recovery journals are excluded.

Still pending: optional verified migration of older cache paths, persistent
environment tile caching, complete cache-hit/CPU/memory benchmarks, and memory
preview fallback when an explicitly selected persistent cache is exhausted.

## Evidence and gates

Pure tests cover version preservation, local scatter/variant reproducibility,
rigid transforms, independent imports, owner protection, partial work, cache
corruption/namespace/quota/lease handling and safe paths. Blender tests cover real
mesh retention, frame alignment within 1mm, combined publication/deletion,
rollback after mutation, three injected import-failure stages, unmanaged ground,
stable UI scope, thumbnail rendering and worker cancellation. Native tests use a
private copy of the frozen 0.8.3 starter; MCP uses a temporary scene and removes
every newly created data-block before restoring the user's scene inventory.

Local evidence is under `.local/environment-v1/`: `village-084-final.log`,
`cache-084-integration.log`, `thumbnails-084.log`, `browser-native-084/result.json`,
`village-native-084*/`, `installation-0.8.4.json`, `mcp-0.8.4-result.json` and
`unit-084-final.log`. Source hashes are recorded beside the final native fixture.
The latest village suite is `final-084-test_village.py.log`.

The two-village demonstration contains six buildings and the old starter's
vegetation; it is **not** the approved facility-complete F3/F25/F100/F400 or M
acceptance fixture. Its single-run timings are smoke observations, not p95 gate
evidence. Previous 0.8.3 performance failures remain open. No new formal large-
scene performance pass is claimed.

B1 remains responsible for editable external-ground copies, region and parcel
tools, split/merge, chosen-preset auto placement, vegetation brush, fences/gates,
facilities, poles/wires, complete component editing, HDRI workflow and portable
resource packs. B2 must complete connected water before bridges, then five
compositor effects, actual VFX separation and the first-scene gates. C and D
retain the eight environment rules, six visual criteria, two expressions, engine
matrix, animation, full failure recovery and frozen scale benchmarks. Reserved
graphs are rejected by the current generator instead of being silently omitted.

### Final 0.8.4 verification

Runtime source SHA256:
`93b236612ced8c1b025d282b1fbb90c4f8a6feee4e106a01d511624c4fe5652c`.
The full pure suite passed 249 tests. The focused Blender suites passed 11 village,
2 cache configuration/cancellation, 3 rendered asset thumbnail, 10 environment,
13 task-monitor and 4 recovery tests. The browser native journey passed 28 checks;
the final native village journey passed 24 checks. Fresh-process reopening
restored both document hashes, all six placements and the persisted generation
plan with zero terrain/scatter regeneration.

`village-native-084-verified/` contains the final blend, PNG, original recipe bundle,
authority hashes, source/package/input-fixture hashes and reopening results.
It uses two villages, six buildings, 530 vegetation instances and original source
Blueprint component counts 139/123/477. Single-run observations were three-building
village move 1.503s, Undo return 0.203s, second-village preview 2.643s and import
confirmation 38.408s.
Live MCP installation/verification was also active; these are not isolated formal
performance results. They do not pass any F25/F100 gate or supersede the earlier
0.8.3 failed measurements.

The installed package was updated/reloaded and every source byte checked against
the ZIP. MCP then exercised real building/terrain publication, migration, rigid
movement with mesh reuse, 1mm frame agreement and a second independent import in
an isolated scene. All four original user scenes and 517 linked object occurrences,
their documents, transforms, World/compositor references, text contents and
selection were retained. No temporary Blender ID remained. No persistent cache
folder was chosen on the user's behalf.

The native workflow was recorded on source `c3686241164a`; the final patch only
rejects an invalid City 1.2/legacy-environment pair instead of substituting an
identity frame. Its focused village suite passed all 14 tests. The fixture was
reopened/reconciled again and MCP was rerun on the final installed source.
`current-validation.json` links these exact revisions and their evidence.

Unknown scene-level extensions, extra root/payload fields and opaque preset
metadata are retained per village without overwriting the destination scene's
extensions, then restored on export. Unplaced village-owned designs are also
captured/removed with their owner; scene-owned library designs remain independent.
Exports currently capture authoritative Blueprint edits, not unresolved native
mesh modifications or detached geometry; portable resource capture remains B1.
