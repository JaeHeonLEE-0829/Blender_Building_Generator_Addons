# Responsive generation and previews

The normal Generate/Apply operator, scene preview (`SANDBOX`) and change-count
preview (`PREVIEW`) use the same modal job runner and task monitor. Pure planning
receives copied inputs in a worker. All Blender reads and scene changes stay on
the main thread.

Scene changes still follow prepared Blueprint/Plan → PlanDiff → ChangeSet →
Transaction → Blender adapter. The modal timer runs at 16 ms; adapter batches use
a best-effort 12 ms budget. Snapshot capture, restoration, restoration verification
and commit cleanup yield between batches. A single native Blender operation or
one very large object's fingerprint can exceed that budget.

Cancellation during input preparation or snapshot capture discards temporary
copies before scene mutations begin. Cancellation after mutation starts restores
the snapshot and verifies its signature before reporting completion. Commit
cleanup finishes even if a cancellation arrives after the commit point.

## Preview isolation

A preview uses the same prepared geometry and protected components as Apply.
Only the disposable building identity and input hash are replaced; component
identities, asset references and prepared geometry remain intact.

The preview adapter overrides both persistence entry points. It writes a manifest
hash on the temporary scene and never writes canonical Blueprint/Plan Text
datablocks. Failed or cancelled previews remove only the new temporary scene.
The previous preview is replaced only after the new result has been reconciled
and committed. Unmanaged context objects remain shared references.

The synchronous `build_preview()` API remains available for scripts. Interactive
buttons dispatch through the modal runner instead. Legacy `action(PREVIEW)` and
`action(SANDBOX)` calls return `FINISHED` after dispatch; the child job owns its
modal handler and the task monitor reports its actual completion.

## Reuse and scope

Runtime services and modal planning share a bounded pure `PlanCache`. Load,
Undo/Redo and unregister replace its instance, so a cancelled worker cannot
repopulate the new lifecycle's cache. Generator extensions retain their existing
cache bypass. Changed input or asset geometry invalidates the plan key.

This is whole-plan reuse: authoring compilation and validation still run, and
changed geometry still requires planning. It does not add a partial dependency
compiler. Applying an appearance-only change copies the existing mesh and updates
its material slots, retaining topology, UVs, attributes and face material indices.
The original data remains available to rollback.

Snapshot fingerprints are private transaction evidence. Their implementation
hashes one object's facts at a time; persistent Blueprint/Plan hashes, IDs, seeds
and generated output are unchanged.

## Reproducing measurements

Run from the repository root with the same Blender executable, display settings
and script on both source revisions:

```sh
blender --factory-startup --python tests/integration/responsiveness_gui.py -- /absolute/output/directory
```

This uses an actual GUI event loop with a 20 ms observation timer. It exercises
first Apartment generation, a wall-color edit, a window-width edit, scene preview,
repeated preview, update cancellation and preview cancellation. It writes
`result.json` and screenshots. Validation, scene fingerprint comparisons and
screenshots run outside each measured operation.

`wall_seconds` measures dispatch through observed completion;
`max_event_gap_seconds` measures the longest observation timer interval during
that operation, including Blender redraw and scheduling. It is a responsiveness
proxy, not a guarantee about input latency. Task timings and slow main-thread
calls are recorded separately. Baseline synchronous previews cannot accept a
cancel request; the report records that explicitly.

Focused runtime regressions live in `test_job_monitor.py`, `test_workflows.py`,
`test_authoring_ui.py`, `test_recovery.py` and `run_blender.py`. Pure cache and
preview-plan checks are in `tests/unit/test_plan_cache_preview.py`.

## Local comparison — 2026-10-20

Blender 5.2.2 LTS, factory-startup default Apartment, seed 1, same machine.
Baseline source: `0a24182`. After: this working-tree implementation. These are
individual sequential runs, not averaged benchmarks or universal speed claims.
Each entry gives **total wall time; longest observed event interval**, in seconds.

- First generation: **8.721; 0.451 → 6.297; 0.361**.
- Wall-color edit: **13.428; 1.727 → 9.784; 0.375**.
- Window-width edit: **10.489; 1.725 → 10.613; 0.436**.
- Scene preview: **5.290; 5.290 → 8.307; 0.156**.
- Repeated preview: **5.391; 5.391 → 8.923; 0.234**.
- Update cancelled at EVALUATE: **8.516; 1.853 → 8.433; 0.346**.
- Preview cancellation: previously unavailable during synchronous execution;
  now reached CANCELLED with **9.620 total; 0.425 maximum interval**. Total time
  includes all work before the cancellation request, not just restoration.

Preview completion is slower: it now also checks the source and yields for
interaction throughout realization. The long uninterrupted block is removed;
faster preview completion remains follow-up work. Window-edit total time is
essentially unchanged in these samples. Large individual native calls remain
possible; one final rollback call took 0.313 s.

Both successful previews left **zero** canonical Text datablocks for their
disposable identity (baseline: three each). Source fingerprints matched after
preview and cancellation. Final GUI validation and clean Blender shutdown passed.
The repeated-preview task skipped PLAN through runtime cache reuse.

Local raw evidence, excluded from Git:

- `dist/responsiveness-20261020/before/result.json`
- `dist/responsiveness-20261020/verified/result.json`
- Screenshots and process logs in the same directories.

Verification passed: 143 unit tests; 37 focused Blender integration tests across
jobs, workflows, authoring UI, recovery, pipeline, vegetation and materials;
repository boundary checks; actual GUI lifecycle and timing checks.
