# Astra One-Shot Build Protocol

This protocol governs the initial high-capability, long-horizon implementation pass. The later Implementation Prompt defines product scope; this file defines execution behavior.

## Phase 0 — Establish evidence
- read instruction chain, architecture, planning, schemas, fixtures;
- inspect branch/status and current implementation;
- run baseline checks;
- create an active execution plan and scope inventory.

## Phase 1 — Foundation
Confirm/implement IDs/value objects, canonical serialization, Blueprint/domain models, Stage DAG/profile/rule/distribution contracts, Generator/Plan/ChangeSet protocols, transaction/event/binding abstractions, and Blender lifecycle foundation.
In the same foundation phase implement the v0.7-D2 diagnostic core: DiagnosticContext, Session/Operation/Job/Span propagation, structured diagnostic contracts, transaction journal, invariant/pre-postcondition hooks, execution receipts, manifest/reconciliation foundation, and fail-safe in-memory/file sinks.
Treat v0.7 Schemas/Golden fixtures and diagnostic contracts as executable constraints, not obstacles to rewrite around.

## Phase 2 — First vertical slice
Prove `Apartment -> Footprint -> Massing -> Facade -> Single Window` end-to-end through Blueprint -> Generator -> GenerationPlan -> Diff -> ChangeSet -> Transaction -> Blender Adapter -> Binding/persistence/verification before broad expansion.

## Phase 3 — Dependency-safe expansion
Then expand by dependency groups:
1. Door / Window / Balcony / Railing;
2. Roof / Fixtures / Ports / MEP;
3. Materials / Aging / Vegetation / Lighting;
4. Destruction / Optimization / Finish;
5. Asset registration, migration, diagnostic UX/Health Check/manual capture/export bundle, localization/help, Data Pack/SDK as required by scope.
After each group run tests, update the plan, record decisions, and repair regressions before proceeding.

## Phase 4 — Independent review
Use reviewers/subagents to challenge the integrated implementation: architecture, schema/contracts/migration, Blender API/lifecycle, tests/failure paths, and missing-feature coverage.
The root agent owns integration and resolves conflicting recommendations.

## Phase 5 — Repair loop
For each finding: reproduce/prove -> fix root cause -> add/update regression coverage -> rerun verification -> update plan. Do not mask checks.

## Phase 6 — Architecture audit
Verify no `bpy` leaks into Core/Generators, no direct generator scene mutation, Blueprint remains source of truth, identity is not object-name based, regeneration is not unconditional rebuild-all, transaction/rollback/undo are coherent, detach/external-edit semantics survive, version domains stay separate, and Universal Core remains valid for Apartment/House/Factory.
Also verify diagnostics do not mutate canonical/deterministic state, trace context survives job/main-thread transitions, transaction journals close coherently, silent partial failures are detectable, root causes are not buried by downstream storms, and diagnostic sink failure cannot break normal generation.

## Phase 7 — Coverage audit
Compare implementation against the active plan/planning baseline.
Classify all scope as `IMPLEMENTED`, `SCAFFOLDED`, `DEFERRED-BY-SPEC`, or `MISSING` with evidence.
Search for TODO/FIXME/placeholders, unfinished `pass`, `NotImplementedError`, fake returns, disabled tests, unreachable mocks, and UI actions with no backing behavior.

## Phase 8 — Final verification
Run strict repository checks and all applicable unit/integration/golden tests.
If Blender/runtime tooling is unavailable, separate executed-pass, static-review, and not-executed-runtime checks explicitly.

## Phase 9 — Completion record
If complete, mark/move the execution plan to `completed/`, record accepted debt, and give a concise evidence-based report.
If truly blocked, leave the plan active with exact blocker and restart point. Never fake completion.
