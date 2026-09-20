# Codex Review Checklist

Use for `/review`, subagent review, or final root audit.

## Architecture
- [ ] Core has no Blender/UI leakage.
- [ ] Generators return plans rather than mutating Blender.
- [ ] Application/Blender boundary is respected.
- [ ] Stage graph remains a DAG; global order is not hard-coded.
- [ ] Universal Core is not accidentally Apartment-only.

## Blueprint / identity / persistence
- [ ] Blueprint remains authoritative.
- [ ] Stable IDs, slot keys, semantics are not conflated.
- [ ] Object names are not identity.
- [ ] load/undo/redo can rebuild bindings without stale long-lived bpy IDs.
- [ ] compatible operations preserve unknown extension data.

## Generation / transaction
- [ ] deterministic logical plans remain deterministic where required.
- [ ] diff/change sets are incremental and reasonable.
- [ ] cancel/failure leaves no partial canonical state.
- [ ] preview does not become canonical accidentally.
- [ ] override/detach/external-edit paths preserve user work.

## Blender integration
- [ ] main-thread mutation constraints are respected.
- [ ] handlers/msgbus/timers register and clean up correctly.
- [ ] unrelated user modifiers/nodes/data are not overwritten.
- [ ] GN contract keys are distinct from Blender socket identifiers.
- [ ] linked/read-only data is handled deliberately.

## Assets / plugins
- [ ] hard compatibility precedes soft scoring.
- [ ] exact asset bindings/version/content hashes behave coherently.
- [ ] Data Packs execute no arbitrary Python.
- [ ] plugins use public SDK; missing-plugin fallback preserves data/geometry.

## UX / diagnostics / localization
- [ ] user-facing strings follow localization contracts.
- [ ] disabled/failed actions can explain why.
- [ ] predictable failures are diagnostics, not opaque tracebacks.
- [ ] Session -> Operation -> Job/Span -> Transaction causal context survives asynchronous/main-thread boundaries.
- [ ] preconditions/postconditions and final reconciliation can detect silent or partial failures.
- [ ] execution receipts distinguish requested/applied/skipped/failed changes and rollback outcome.
- [ ] primary/root diagnostics remain identifiable when downstream errors fan out.
- [ ] repeated diagnostics are bounded/aggregated without suppressing ERROR/CRITICAL or transaction-boundary evidence.
- [ ] manual problem capture can preserve the recent black-box context.
- [ ] diagnostic sinks/export are fail-safe and privacy/redaction defaults do not leak project assets or absolute paths unnecessarily.
- [ ] enabling/disabling diagnostics does not change Blueprint hashes, deterministic plans, IDs, seeds, ChangeSets, or generated results.

## Versioning / tests / completeness
- [ ] persisted changes have migration/compatibility decisions.
- [ ] regressions gain focused coverage where feasible.
- [ ] Golden changes are intentional and explained.
- [ ] strict verifier passes.
- [ ] no accidental stub/placeholder remains.
- [ ] coverage audit has no unexplained `MISSING`.
- [ ] final report distinguishes executed from unexecuted checks.
