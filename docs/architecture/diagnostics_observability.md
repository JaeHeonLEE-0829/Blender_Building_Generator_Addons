# Diagnostics & Observability Architecture — v0.7-D2

Status: Approved architecture freeze for the v0.7 implementation baseline.

## 1. Purpose

Building Creator must diagnose more than Python exceptions. A user-visible operation can return without an exception while producing a logically incomplete GenerationPlan, an incorrect ChangeSet, a partial Blender apply, a missing binding, stale realized data, or a reconciliation mismatch.

The diagnostics system therefore exists to answer:
- what user operation was running
- which Blueprint/building/stage/component/job/transaction was involved
- which boundaries completed successfully
- what was expected at each boundary
- what actually happened
- where the first/root failure occurred
- which later diagnostics were consequences
- whether rollback/recovery completed
- whether realized Blender state still agrees with authoritative state

The system is cross-cutting foundation infrastructure, not a late logging panel.

## 2. Non-negotiable invariants

1. BuildingBlueprint remains the authoritative persistent domain state.
2. Diagnostic, trace, incident, journal, health-check, and export data are observational/runtime state. They must not become competing Blueprint truth.
3. Instrumentation must not alter Blueprint hashes, deterministic GenerationPlans, stable IDs, seed progression, ChangeSets, asset choice, or realized geometry.
4. Core and Generators remain Blender-independent. They do not import bpy or concrete file/UI diagnostic sinks.
5. Expected user/configuration failures become structured diagnostics/results. Programming invariant violations may raise exceptions; boundary code records them but must not silently swallow them.
6. User-visible generation paths require sufficient preconditions, postconditions, receipts, and reconciliation to detect silent partial failure.
7. Diagnostic sink failure must not normally cause generation failure. Persistence is best-effort with bounded in-memory fallback.
8. ERROR/CRITICAL evidence, transaction boundaries, rollback outcome, and crash-recovery evidence must not be silently sampled away.
9. Runtime logs are stored outside the repository and outside canonical project data.
10. Export defaults are sanitized and privacy-aware.

## 3. Layer ownership

### core/contracts
Owns Blender-independent value contracts such as DiagnosticContext, TraceEvent, DiagnosticRecord, Incident, ExecutionReceipt, manifest references, outcomes, and identifiers.

Core must not know how diagnostics are rendered, stored on disk, or collected from Blender.

### application
Owns Session/Operation/Job/Span lifecycle, context propagation, diagnostic collection, causal grouping, incident lifecycle, health-check orchestration, and export orchestration.

Application is the continuity layer when pure/background work later crosses to Blender main-thread mutation.

### validation
Owns preconditions, postconditions, invariants, manifest construction, logical-versus-realized reconciliation, silent-failure detection, health rules, and diagnostic classification.

Validation reports facts through structured contracts. It does not directly mutate Blender to make a failure disappear.

### blender
Owns bpy-specific state observation: binding manifests, object/modifier/GN inspection, environment capture, session storage adapter, transaction journal persistence, load/undo/redo recovery checks, and sanitized Blender-state snapshots.

### operators
Establish user-visible Operation boundaries and convert structured results into appropriate Blender operator outcomes without hiding failure.

### ui/inspectors
Presents system status, incidents, root causes, manual problem capture, health checks, copyable reports, and export controls.

## 4. Causal hierarchy

The runtime hierarchy is:

    Session
      -> Operation
          -> Job
              -> Span
                  -> Transaction

Building ID, Stage ID, Component ID, Asset ID and other stable domain identifiers may be attached to any relevant context.

A DiagnosticContext must be explicitly transferable across background/pure work and the Blender main-thread boundary. Thread-local or global logger state alone is insufficient.

## 5. Event ordering and timing

Each persisted trace/journal event records:
- session-local monotonic sequence number
- UTC wall-clock timestamp for humans/export
- monotonic time for duration/order measurement
- causal context IDs
- event kind
- structured details

Sequence order is authoritative within a session. Monotonic timing is used for durations and relative execution order. Wall-clock time is not used as the sole ordering mechanism.

## 6. Three diagnostic data classes

### Trace
Records what the pipeline did and in what causal order. Trace is the black box.

### Diagnostic
Records a structured fact or validation result: code, severity, expected/actual evidence, affected context, and optional causal parent.

### Incident
Groups one primary/root problem and its consequences into a user/developer-facing case. An incident prevents one root cause from becoming dozens of indistinguishable top-level errors.

Stable diagnostic codes use the BC namespace, for example:
- BC.BLUEPRINT.INVALID_REFERENCE
- BC.GEN.POSTCONDITION_FAILED
- BC.GEN.NON_DETERMINISTIC_PLAN
- BC.DIFF.UNEXPECTED_EMPTY_CHANGESET
- BC.TXN.PARTIAL_APPLY
- BC.TXN.ROLLBACK_FAILED
- BC.BINDING.MISSING
- BC.BINDING.DUPLICATE
- BC.BINDING.OUTPUT_COUNT_MISMATCH
- BC.GN.CONTRACT_MISMATCH
- BC.LIFECYCLE.STALE_BINDING
- BC.EXTERNAL_EDIT.CONFLICT

Localized/display messages may change. Diagnostic codes are stable machine-facing contracts.

## 7. Pipeline observation points

The canonical generation pipeline remains:

    Blueprint/Profile/Rules/Distribution
      -> Generator
      -> GenerationPlan
      -> PlanDiffService
      -> ChangeSet
      -> BuildingTransaction
      -> BlenderExecutionAdapter
      -> Preview/Validation
      -> Atomic Commit or Rollback

Diagnostics observes the boundaries; it does not replace them.

Important boundary checks include:
- authoritative input/schema/precondition checks before generation
- Generator postconditions and deterministic logical manifest
- GenerationPlan -> ChangeSet expectation checks
- transaction requested/applied/skipped/failed accounting
- Blender realization/binding inspection
- final reconciliation between authoritative/logical/applied/realized manifests

## 8. Silent-failure detection

A successful function return is not sufficient evidence of success.

Examples that must be detectable where relevant:
- Plan expects ten components but realizes nine
- ChangeSet is unexpectedly empty despite dirty inputs
- transaction reports success but a requested mutation is absent
- binding exists twice for one stable component ID
- a managed object disappears without corresponding authoritative change
- detached content is mutated by regeneration
- rollback reports completion but residue remains
- same deterministic input/seed produces a different logical plan
- load/undo/redo leaves stale bindings

Each subsystem exposes compact manifests and invariants rather than dumping full mesh data.

## 9. Preconditions, postconditions and reconciliation

Major boundaries support:

    Precondition -> Execute -> Postcondition

Final reconciliation compares compact facts from:
- Blueprint manifest
- GenerationPlan manifest
- ChangeSet manifest
- ExecutionReceipt
- Blender/Binding manifest

Manifest comparison prioritizes stable IDs, semantic identity, counts, hashes, stage/output relationships, binding ownership and contract state rather than Blender object names or binary mesh equality.

## 10. ExecutionReceipt

Each BuildingTransaction produces an observational receipt containing enough evidence to reconstruct what it attempted:
- transaction/session/operation identifiers
- Blueprint revision/hash before and after when applicable
- requested/applied/skipped/failed change counts
- representative affected stable IDs
- rollback attempted/succeeded state
- outcome
- duration
- linked diagnostics/incidents

Recommended outcomes are SUCCESS, NO_CHANGE, DEGRADED, FAILED, CANCELLED, ROLLED_BACK and RECOVERED.

NO_CHANGE is distinct from an unexpected empty ChangeSet.

## 11. Transaction journal and crash recovery

A transaction journal records durable boundary facts such as:

    TXN_BEGIN
    TXN_COMMIT

or:

    TXN_BEGIN
    TXN_ROLLBACK

Critical transaction/journal events are flushed promptly. On the next session, an earlier TXN_BEGIN without terminal COMMIT/ROLLBACK evidence is reported as an unclean/incomplete prior transaction.

The journal is diagnostic/recovery evidence, not a replacement for Blueprint snapshots or transaction rollback logic.

## 12. Root cause and diagnostic storms

Diagnostics may link to a cause diagnostic. Incidents identify the primary/root diagnostic and downstream effects.

Repeated equivalent diagnostics are aggregated by a stable fingerprint using code plus relevant causal/context dimensions. Aggregation records total affected count, a bounded sample of affected IDs, and suppressed duplicate count.

Never discard ERROR/CRITICAL root evidence, transaction boundaries, rollback failures or crash-recovery evidence through sampling.

## 13. Black-box buffering and persistence

A bounded in-memory ring buffer retains recent trace events. A runtime storage adapter appends structured records, preferably JSONL, under a user-runtime diagnostics location selected by the Blender adapter.

Logical layout:

    BuildingCreator/
      diagnostics/
        current/
        sessions/
          <session>/
            session.json
            events.jsonl
            incidents.jsonl
            manifest.json

This logical layout is not a repository path contract.

Persistence uses bounded retention/rotation. If file persistence fails, collection falls back to memory and, where safe, a minimal Blender-console notification. Diagnostic code must guard against recursive self-logging failure.

## 14. Manual problem capture

The Diagnostics Inspector provides a Capture Problem Now action.

Manual capture creates a USER_REPORTED incident and freezes relevant recent black-box context plus compact current manifests. It exists for visual/semantic problems the automatic rules cannot yet recognize.

Manual capture may record selected/active managed identifiers and sanitized object facts, but does not silently package the entire .blend or user assets.

## 15. Health check

Health Check inspects current state even when no operation has thrown an error.

Potential checks include:
- Blueprint/schema/reference coherence
- Stage DAG validity
- duplicate stable IDs
- missing/duplicate/orphan bindings
- stale load/undo/redo bindings
- external-edit conflict state
- override/detach invariants
- asset version/content-hash coherence
- Geometry Nodes interface contracts
- managed modifier ownership
- unresolved transaction residue

Health Check reports structured diagnostics and may open an Incident. It must not silently repair authoritative state unless a separately defined recovery command explicitly authorizes that mutation.

## 16. Privacy and diagnostic export

Default export is sanitized.

Do not include by default:
- full .blend files
- textures or binary source assets
- arbitrary plugin private payloads
- user home-directory paths or unnecessary absolute paths
- complete Blueprint payloads when a compact manifest suffices

Preferred evidence includes stable IDs, basenames/sanitized paths, hashes, versions, counts, manifests and structured diagnostics.

A Diagnostic Bundle may contain session metadata, event/incident extracts, environment metadata, operation context, Blueprint/Plan/ChangeSet manifests, ExecutionReceipt, Blender binding manifest and a human-readable report.

Detailed sanitized Blueprint/scene data is explicit opt-in.

## 17. Diagnostic UX

The inspector should expose at minimum:
- system health
- current session
- last operation and outcome
- warning/error counts
- last/root incident
- Inspect Incident
- Capture Problem Now
- Run Health Check
- Copy Report
- Export Diagnostic Bundle
- Open Log Folder when supported

The Incident view prioritizes the root cause and collapses downstream consequences.

## 18. Fault injection and verification

Tests may use explicit fault-injection ports/hooks to prove observability behavior. Example injected failures:
- omit one expected binding
- fail a selected Blender apply step
- duplicate one stable ID
- fail asset resolution
- fail rollback
- fail diagnostic file persistence

Fault injection is test infrastructure. Production UI must not expose uncontrolled injection.

Observer non-interference is a required regression test: identical authoritative input/seed with diagnostics enabled or disabled must produce identical logical/canonical outputs.

## 19. Golden fixtures

Golden Apartment/House/Factory fixtures remain test oracles for Universal Core behavior. Runtime diagnostics must not be stored inside those Blueprint inputs or force canonical hash changes.

Golden/integration execution may additionally assert:
- no unexpected ERROR/CRITICAL diagnostics
- final reconciliation success
- closed transaction journal
- deterministic logical result

Golden hashes are never changed merely to accommodate instrumentation.

## 20. Implementation order

Foundation phase:
- ID/value contracts
- DiagnosticContext
- Session/Operation/Job/Span propagation
- structured Diagnostic/Incident/Receipt contracts
- transaction journal
- invariant/pre-postcondition framework
- compact manifests and reconciliation foundation
- fail-safe sinks

First vertical slice uses these facilities from the beginning.

Later expansion completes:
- Diagnostics Inspector
- Health Check
- manual capture
- export bundle
- advanced aggregation/reporting

Diagnostics is therefore present while the system is being built, rather than added after the system is already difficult to debug.

## 21. Versioning

Diagnostic schema/bundle format versions evolve independently from:
- add-on version
- Blueprint schema version
- generator API version
- asset schema version
- GN contract version
- SDK version

Incompatible future diagnostic bundles should be rejected or read in a compatibility mode rather than destructively rewritten.

## 22. Change control

Changes to the invariants in this document require an explicit architecture decision and matching updates to affected schemas, tests, Codex instructions, verification policy and migration/compatibility notes where relevant.
