# Environment validation build (0.8.3)

The [0.8.79 shared-ground vegetation/copy-mesh correction](shared-ground-vegetation-0.8.79.md) extends the existing brush and preserves previous nested-format readers. Failed077/078 runs and final079 evidence are separated; full A–D acceptance remains open.

Current bounded work: [0.8.76 explicit scene-owned inter-village road endpoints](intervillage-roads-0.8.76.md), Environment1.29, reusing the existing roads and scene connection references. See `approved-work-ledger.json` for subsequent status and source-qualified evidence; historical descriptions below do not establish current implementation state.

Latest B1 work: [0.8.27 parcel-owned yard paving](yard-paving-0.8.27.md), using Environment 1.14, and [0.8.26 region creation/explicit shared relation unlink](region-authoring-0.8.26.md). Focused evidence has separate execution sources. The original recovery-file preservation gate failed; the full A–D Goal remains active and unfinished. Explicit access-point editing and the other remaining approved requirements are still pending in `approved-work-ledger.json`.

Earlier B1 slice: [0.8.20 multiple planar T/cross junctions on an existing road](road-network-0.8.20.md), using Environment 1.9 while retaining earlier document compatibility.
The [0.8.19 single-junction slice](road-junctions-0.8.19.md) remains supported; its one-junction-per-road limit is removed by 0.8.20.
The [0.8.18 road control points, widths and grades](road-editing-0.8.18.md) and [0.8.17 vegetation brushes → parcel layout → individual building → save/reopen](vegetation-workflow-0.8.17.md) remain supported within their documented limits.
The [0.8.14 safe parcel split/merge and occupied-site references](parcel-topology-0.8.14.md) remain supported.
The [0.8.13 parcels and site/manual-placement references](parcels-0.8.13.md) remain supported.
The [0.8.12 polygon region boundaries and shared snapping](region-boundaries-0.8.12.md) remain supported.
The [0.8.11 terrain application](terrain-application-0.8.11.md) and its limits remain supported.
The [0.8.10 copy and connection modes](ground-modes-0.8.10.md) and older document behavior remain supported. The broader stage gates remain unfinished.

The current stage-A cache safety and practical workloads are documented in
[0.8.9](performance-and-cache-0.8.9.md). Tile transport and its requirements review
are in [0.8.8](performance-and-cache-0.8.8.md). The earlier observation/invocation/cache
slice is [0.8.7](performance-and-cache-0.8.7.md); historical results below are retained.

For the current stage-A rollback/cache slice and its distinct evidence, see
[0.8.6 rollback and managed cache](performance-and-cache-0.8.6.md).

For the subsequent stage-A slice and its separate evidence, see
[0.8.5 environment metadata work](performance-0.8.5.md). The failed 0.8.3 results
below are retained; later timing evidence does not close the full hillside gate.

The currently enabled starter is a sloped residential area. The other seven
environment families remain unavailable until the first scene passes its complete
acceptance gate. This is not a declaration that the integrated environment plan is
complete.

## Ownership and editing

The following 0.8.3 description is historical; the current document versions and completed slices are linked above.

`EnvironmentDocument` 1.0.0 owns terrain, roads, protected plots, vegetation and
height strokes. `CityDocument` 1.1.0 associates a placement with an environment and
plot; old 1.0 documents are not upgraded merely by loading. Shared building designs
remain `BuildingBlueprint`s. A building reset releases plot occupancy and retains
the environment's ground and authored plot.

Ground selection checks an explicit surface before nearby candidates. An invalid,
incomplete or out-of-range reference does not cause a replacement floor. Existing
meshes are registered as read-only references without moving their collections or
editing their data. Editable import of external terrain is not implemented yet.

Movement retains the plot elevation by default. Terrain-follow is an explicit city
option. Plot, road and access conflicts prevent publishing. Placement edits and the
affected terrain/scatter tiles share one transaction. A source footprint edit also
proposes every plot using that shared source, across scenes; one locked plot or
conflict prevents the whole change. Source, plots and access paths roll back
together on failure or cancellation.

## Starting a scene

Open **환경 · 지면과 대지**, choose the rendered single-area or combined-scene
card, and choose a ground if one exists. The residential scene has three building
slots. Each slot opens the same image browser used by building presets and city
placement. Double-clicking a card assigns that slot without modifying the scene.
Bundled recipes and user presets retain their own occupancy, style, parameters,
overrides and seed. Designs too large for the starter's plots are rejected rather
than scaled to fit.

**지면 확인 → 블록아웃 미리보기** shows the selected buildings and protected
plots. **환경 확정** publishes them. Changing an input after preview requires a
new preview. Height strokes protect road and plot elevations. Day/night and HDRI
are separate scene-lighting operations; restoring lighting preserves the previous
World. Background/VFX compositing integration is still pending.

## Input and performance

The vendored VFX browser owns Ctrl+Z/Redo within both of its panes, including empty
history. Search text editing owns these keys while its dialog is active. Esc
cancels a drag or the current search entry without closing the browser. Outside
the browser, placement owns its unfinished preview: Esc removes it; Ctrl+Z exits
the tool and invokes one native Blender Undo. Key-release events do not terminate
a freshly reopened placement tool. A height brush's Esc cancels only the active
stroke; releasing a stroke publishes one Undo unit.

The user's revised practical tolerance is **main-thread p95 and maximum ≤150ms**.
On 2026-10-21 the user explicitly accepted **1.5s end-to-end for large movement
and material edits**. Original targets remain independently recorded: main-thread
p95 ≤100ms, movement and Undo/Redo ≤1s, a radius-10m height stroke ≤2s, and a
material value edit without shape changes ≤0.5s. The brush and Undo/Redo limits
were not enlarged by the 1.5s approval. These are
measured independently of shader compilation and rendering. Tests record the
actual scale and do not extrapolate the three-building result to a large city.

Diagnostic file writes run in a serialized file-only worker in GUI sessions. The
transaction waits asynchronously for the BEGIN record before changing Blender
data, preserving recovery ordering without holding a frame for filesystem fsync.
Replacement terrain mesh cleanup and rollback use only transaction-owned IDs,
without scanning all meshes. Undo journals retain pure changed IDs, never Blender
object references.

Material color/roughness/metallic edits can reuse a previously verified builtin
plan without compiling geometry. Rules, asset bindings and extension providers
fall back to their normal pipeline. Locks and detached components retain their
realization. A wall-color change updates the manifest of unaffected windows,
plants and lights without copying their meshes. Observations share material facts
only within a synchronous slice and invalidate that cache at every yield.
Material changes bind new materials to object slots instead of copying the mesh.
UVs, mesh identity, modifiers and transforms remain intact; rollback restores the
old object bindings. Subsequent geometry regeneration resets object overrides to
the new plan's material slots. Building cleanup releases only transaction-owned
resources. Live observations still read actual geometry and shader settings;
they do not trust a plan hash as proof that the scene is unchanged.

Terrain edits also check owned shaders before replacing a changed tile. A direct
shader edit is preserved and reported as a conflict; a failed operation restores
all earlier tile changes. New environment resource revision 4 uses scene-lit art
cards so foliage receives night lighting. Archived 0.7.4/0.7.5 shaders and resource
revisions 1–3 retain their appearance. Updating an existing environment's resource
revision requires the explicit expression-apply operation. Plan storage 2 retains
canonical geometry bytes; storage 1 still reads, and unknown future storage or
resource versions remain read-only.

The archived 0.7.4 entrance-clearance volume remains in place for those designs;
moving it to the newer volume had changed deterministic vegetation exclusions.
New profiles explicitly use clearance revision 2. Fixtures from the actual 0.7.4
source and retained 0.7.5 installation now regenerate identical vegetation IDs,
geometry, transforms and style. Their legacy shader/silhouette render comparison
is recorded separately from the new environment resource pack.

## Evidence and open gates

Reproducible drivers are in `tests/integration/`: `starter_input.py` exercises native
image selection, creation, fixed/following elevation, terrain edits, collisions,
Undo/Redo and lighting restoration in one continuous scene; `environment_renders.py`
reopens it and renders both expressions; `environment_contacts.py` checks actual
rendered triangle contact; `environment_async_gui.py` measures 20 native operations;
`linked_design.py` injects source-edit failures and cancellation. Runtime output
is under `.local/environment-v1/`, separate from the user's scene.

The latest frozen runtime is SHA256
`c066d23dff6d8da74ed98f3175b6729d5ca5bd6f9e25b884ecfb81b0fc93ace4`.
Native GUI benchmarks record one cold operation separately, then 20 warm edits
with exact document Undo/Redo assertions. Every raw report has a unique name,
source/fixture hashes, CPU time, memory and main-thread measurements. Profiled and
three-sample diagnostic runs never receive p95/pass classifications.

Latest serial p95 results, in seconds:

- 100m / 3 buildings: movement 0.559, radius-10m height edit 0.858. The largest
  477-component building's wall-color apply is 2.576, Undo 1.251 and Redo 1.345.
- 100m / 25 buildings / approximately 10,200 plants: movement 0.887, height edit
  1.254, 123-component wall-color apply 0.545. These meet the practical limits.
- 300m / 100 buildings / approximately 29,700 plants: movement 2.476, height edit
  3.977, 123-component wall-color apply 0.585. Movement Undo/Redo are 0.353/0.403.
  The largest measured normal-scale main-thread call is 151.4ms during a brush
  edit; material calls remain below 140ms in the 477-component run.
- 500m / 400 buildings / approximately 103,000 plants (stress only): movement
  6.536, Undo/Redo 0.784/0.691; main-thread maximum 329.1ms. Peak working set is
  2.02GB and private memory 2.64GB. The complete cold + 20 warm + cancellation
  benchmark consumed 152.64 CPU seconds / 159.43 wall seconds. This scale does
  not receive an interactive-performance guarantee. GPU memory was not measured.

Each measured move at 25, 100 and 400 buildings generated four terrain tiles,
four scatter batches and one plot; it hashed nine component inputs, generated no
roads and compiled no shared building sources. All 60/396/1020 remote terrain
tiles respectively were reused. The observed 27 reads include the operation and
its Undo/Redo verification, not just the command itself. Reduced work does not
override the failed wall-time measurements.

The performance gate **fails**: the 477-component apply and its Undo/Redo, and the
100-building move/brush, exceed the agreed limits. The 1.4ms brush peak overrun is
recorded rather than used to justify another round of marginal optimization.
The workstation's other applications stay open; these are measured workstation
results, not an idle-machine guarantee. An earlier 0.8.1 run was faster, but does
not replace the current frozen-code results. Two accidentally overlapping private
runs are retained and explicitly excluded by `performance_audit.py`; their serial
reruns are used instead. Early raw helper reports included wider brush/Undo bands;
the audit evaluates all raw timings against the actual limits stated above.
Archived foliage sample renders (1000×600, fixed seed/camera/lighting) have zero
pixel difference for both 0.7.4 URBAN and 0.7.5 PAINTERLY. These are bounded sample
regressions, not a claim that every historical design or custom asset is covered.

Scale measurements do not establish that the first scene is complete. Performance
failures remain open, and the other seven region generators stay disabled.

The 0.8.3 validation completed 54 Blender integration tests and 15 focused pure
environment tests. The native starter journey passed 27 checks. A separate saved
477-component material-edit scene was reopened in a fresh Blender process; its
geometry, object material bindings, plan hashes and failure rollback matched.
MCP verified the installed build in an isolated scene and restored the original
17 scenes. Existing browser two-pane/folder/multi-selection/input regressions are
recorded separately; these browser paths were unchanged by the material fix.

Fresh rendered-triangle contact checks covered 265 plant points, 700 road samples,
1053 access-path samples and 12 building corners. Maximum plant gap was 0.000012m
and building-ground error 0.000004m. Road/access samples did not penetrate their
decks. The grey structural render explicitly hides scatter cards; it is not a
claim that opaque grey cards validate leaf alpha silhouettes. The separate
scene-lit day/night and realistic renders retain the foliage comparison.

Local evidence:

- `.local/environment-v1/performance/audit-c066d23dff6d-20261021T113756Z-1de076.json`
  evaluates immutable raw runs against the actual approved limits.
- `.local/environment-v1/continuous-renders-083/structural-grey.png`,
  `material-applied.png` and `contacts.json` verify structure and the new binding
  path. Day/night/expression images remain in `continuous-renders-082/`; that
  resource/shader code is unchanged in 0.8.3.
- `.local/environment-v1/starter-input-083-final/result.json`,
  `appearance-083.json`, `foliage-regression-083.json`,
  `installation-0.8.3.json` and `mcp-0.8.3-result.json` record the other checks.
The connected water system, other region generators, environment/look browser
providers, editable external terrain, detailed road control tools and VFX split
compositing remain outside the enabled first-scene implementation. Unsupported
operations are not silently substituted. Resource revisions preserve archived
environment/foliage geometry; expression replacement is an explicit operation.

## 0.8.4 — approved plan stage A foundation

See [village ownership, frames, editable bundles and managed cache](villages-and-cache.md)
for the implemented slice, version compatibility, actual tests and remaining A–D
work. The final two-village demonstration and installed/MCP evidence are recorded
there. The facility-complete hillside gate remains open and the other seven
environment generators remain disabled. Earlier large-scene failures above are
not relabeled as passes.
