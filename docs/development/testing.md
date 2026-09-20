# Testing Policy

## Test layers
- Core unit tests: IDs, value objects, profile resolution, rules, distributions, Stage DAG, dirty propagation, hashing, diff logic.
- Generator unit tests: input context -> deterministic `GenerationPlan`, without Blender.
- Blender integration tests: bindings, adapters, transactions, persistence, undo/redo, handlers, Geometry Nodes contracts.
- Golden tests: small Apartment, House, and Factory reference buildings.
- Stress tests: high-rise, MEP, vegetation, destruction, and other heavy workloads.

## Principles
- Test contracts, not incidental object names.
- Prefer logical/manifest comparisons over binary mesh equality for determinism.
- Every fixed regression should gain a focused regression test where feasible.
- Blender-facing changes require Blender-facing verification; pure-core tests alone are insufficient.


## Diagnostics and observability tests
v0.7-D2 diagnostics are tested as behavior, not merely as log output.

Required coverage where applicable:
- pure contract tests for DiagnosticContext, TraceEvent, DiagnosticRecord, Incident, ExecutionReceipt, and bundle manifests
- context propagation across Application jobs and Blender main-thread handoff
- precondition/postcondition and final-reconciliation detection of silent mismatches
- transaction journal begin/commit/rollback and unclean-session recovery detection
- causal/root-diagnostic grouping and duplicate-storm aggregation
- fail-safe sink behavior when file persistence fails
- privacy/redaction defaults for exported bundles
- observer non-interference: diagnostics on/off must not alter deterministic logical output

Tests may use explicit fault-injection hooks to simulate a missing binding, partial apply, duplicate stable ID, asset-resolution failure, rollback failure, or diagnostic-sink failure. Fault injection is test infrastructure and must not become an uncontrolled production feature.

Golden Blueprint inputs and expected canonical hashes remain independent of runtime diagnostics. Do not change Golden hashes merely because observability was added.
