# B1: editable external ground copies and explicit village connections — 0.8.10

This completes the two ground operations authorized for this iteration. A, the
rest of B1, B2 and the hillside final gate remain incomplete. The seven other
environment generators remain disabled. The approved A–D scope and complete
F/W/M fixtures are retained; these small functional fixtures are not F or M.

## User operations

In **환경 · 지면과 대지**, explicitly choose an external mesh in the ground
field. **외부 지면 → 편집용 복사 미리보기** captures its evaluated world-space
mesh; the dialog allows an XYZ offset. Confirm or cancel the preview separately.
The original object's mesh, transform, parent/collection connections, materials,
images, visibility and custom properties are not rewritten or stamped. An offset
is explicit: overlapping original/copy visibility is the user's choice.

The environment owns the independent copy, including independent materials,
nested shader groups and packed image pixels. Mesh topology, material slots,
UV maps, supported named attributes and custom normals are retained. Height
brushes edit this copy. After direct mesh/material edits, select the copy and
use **선택 복사본의 직접 수정 수락** to publish the observed edit into authority.
Ordinary application still detects and rejects unaccepted edits. Protected
plot/road levels and existing linked villages are validated after realization;
an incompatible edit rolls back rather than moving buildings or flattening a
different owner's ground.

For an existing village, choose its scope and an actual existing ground object,
then **선택 마을 → 지정 지면 연결 미리보기** and confirm/cancel. For a new village,
choose **기존 지면 연결** before opening its preset and explicitly choose the
target. External mesh, environment mesh copy and generated terrain targets are
resolved by stable references. Names are labels only. Self-terrain import remains
the default. Missing, deleted, incompatible, uncovered or changed references
produce an error; they never generate a replacement floor.

Connection retains the village's frame, plot IDs, protected levels, building
positions, design sharing and frozen local vegetation rows. It replaces only
that village's terrain realization with a virtual ground link; target ground
geometry/materials are read-only. The full footprint must have upward surface
coverage, including holes between grid samples. Plot/access and road/sidewalk
heights must match within 1.1cm, and stored plant contact within 2.5cm. These are
acceptance tolerances, not an automatic regrading operation. Incompatible slopes
are rejected. Moving linked frames or deleting another village's referenced
ground is blocked; deleting the linked village preserves its target.

## Data and transaction boundary

Only explicit copy/link publication upgrades Environment to **1.2.0**. Reading
Environment 1.0/1.1 and City documents does not migrate or rewrite them. City
1.2 and VillagePreset 1.0 stay unchanged. Environment 1.2 adds `MESH` grounds
(value-only mesh, mesh digest, owned material references) and `LINK` aliases
(target ground ID, surface evidence and original terrain template). Original
site ground IDs remain aliases, so plot/building bindings keep their identity.
An external target uses a scene-owned stable reference registry; no identity
property is written onto the original object. Older readers see 1.2 as read-only.

Core/Generator remain bpy-free. Commands propose documents; generators produce
plans, then PlanDiff → ChangeSet → Transaction → Blender adapters realize them.
The adapter validates actual target meshes, original input evidence, copies,
postconditions and reconciliation. Explicit edit acceptance permits only the
exact captured copy observation. It does not accept unrelated edits. Failure
and cancellation restore exact raw documents/plans, previous mesh pointers,
registries and newly allocated resources, including nested groups/images.

## Supported limits and deferred work

Copies are static evaluated meshes, up to 200,000 vertices/400,000 triangles.
Material animation/drivers, unsupported mesh attribute types, movies/UDIMs and
individual images above 256MiB are explicitly rejected. Missing image pixels
are rejected. Applying modifiers before accepting direct copy edits is explicit;
accepting custom split normals in a rotated village frame is not supported yet.
New externally shared material slots are rejected on acceptance; edit the owned
copied materials instead. A source image's ordinary Blender save requirements
still apply; the tool never silently packs or rewrites a read-only original.

`.blend` save/reopen retains owned assets and external references. Portable
village resource packaging for mesh/link grounds remains deferred and export is
explicitly blocked. **편집 가능한 기존 지형에 적용** is the third, unimplemented
mode, and is blocked explicitly. This release does not add automatic terrain
following, regrading, road/plot editors, facilities, water, bridges or compositing.

## Validation and retained failures

The task record is `.local/environment-v1/b1-ground-0810/current-validation.json`.
It links frozen source/ZIP hashes, focused tests, native GUI events, fresh-process
save/reopen, installed MCP operators/Eevee render and original scene restoration.
Intermediate test failures are retained beside the final records. The native
dialog cancellation error found during UI testing was fixed before final reload.

Final frozen runtime: **295 pure tests**, **65 focused Blender tests** (23 new
ground, 13 environment, 13 village, 6 observation, 4 recovery, 6 appearance),
27 native sidebar/dialog/Undo/Redo input steps and installed MCP/Eevee rendering.
The new ground suite covers explicit external/owned mesh/generated terrain
targets, tiny holes and peaks, protected heights, preview ownership, accepted
unknown metadata, copy image/material independence, failure/cancel recovery and
missing sources. Surface edge ambiguity in Blender's BVH is resolved from the
same observed triangles; no replacement floor or weaker object observation is used.

A three-village/six-building `.blend` reopens with exact raw documents/plans,
source preservation, independent designs/assets and stable references/ownership.
Its planner constructs one canonical `ENV_MESH` component (reported by the generic
terrain counter); this is not a zero-generation claim for mesh planning. A copy
of the original 0.8.4 fixture retains both authority hashes and six placements,
with zero terrain/scatter generation. The 0.8.9 reader preserves a 1.2 document
read-only. These remain scoped functional/compatibility checks, not full M.

All **220 runtime files**, their sets and bytes match workspace, installed
0.8.10 and ZIP. Source SHA256:
`8a21b5f6338882b0db0a6db4c20b34a38898d5db2a55d9a3204fd7c5f6cbd409`.
ZIP SHA256:
`557e8f01667554d3b1d7da1e40cc9bc9b964fc2b6e80669745fbd6d7f55d594a`.
The MCP render is `.local/environment-v1/b1-ground-0810/mcp-ground.png`.

The original one user scene, three object links, transforms, selection, World,
compositor and texts restore. Active Blender test IDs, preview handlers and
drafts remaining: zero. The global unsaved-change flag remains set after the
isolated scene was created/deleted; no user file was saved or reopened to clear
it. Native Undo internals/history are not claimed as a complete measurement or
whole-process resource inventory. The preserved `Temp/quit.blend` SHA256 remains
`d63e1828be6346edca4b755c03e1071e36683c4df55869e3ffc3ca818bc796f8`.

No full performance matrix was rerun and no new p95 acceptance is claimed.
0.8.9 cancellation maximum 151.7ms still fails 150ms. Original movement 1s and
material 0.5s goals, 400-building failures, full-village import/cache-hit/cleanup
costs and full event-loop/native Undo measurement limits remain open. Complete
facility-equipped F3/F25/F100/F400/W/M remain unverified.
