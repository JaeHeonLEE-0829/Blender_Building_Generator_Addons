# Codex Operating Instructions

## Purpose
These instructions define how Codex should work inside the Building Creator repository.
They are implementation-process rules, not a replacement for product requirements or the v0.7 architecture.

## 1. Session bootstrap
Before the first edit in a substantial task:
1. inspect `git status --short` and the current branch;
2. read root/local `AGENTS.md`, `ARCHITECTURE.md`, relevant planning/contracts, and any active execution plan;
3. inspect existing code before inventing a new interface;
4. run lightweight baseline verification when the environment permits;
5. record any pre-existing failure in the active plan before changing code.

Preserve unrelated user work; never assume a clean working tree.

## 2. Authority and conflict resolution
Priority: explicit current user instruction -> approved architecture/contracts -> active execution plan -> nearest local `AGENTS.md` -> repository agent/skill guidance -> existing convention.
A feature request is not implicit authorization to bypass architecture.
If the user explicitly changes architecture, update contracts/docs/tests/migration implications together.
Ask only when authoritative requirements truly conflict or a decision materially changes product/persisted behavior; choose and record reversible implementation details yourself.

## 3. Planning threshold
Use a checked-in execution plan for multi-module, long-horizon, migration-sensitive, or one-shot work.
Copy `docs/exec-plans/TEMPLATE.md` into `docs/exec-plans/active/` and keep goal, scope, workstreams, decisions, progress, validation, and coverage current.

## 4. Implementation discipline
- Prefer end-to-end vertical slices over disconnected broad scaffolding.
- Reuse approved contracts instead of inventing parallel interfaces.
- Keep pure Core/Generator logic runnable outside Blender.
- Keep `bpy` mutation behind the Blender/Application boundary.
- Preserve deterministic IDs/seeds/canonical serialization and incremental regeneration.
- Preserve committed overrides/detached content and user-owned Blender data.
- Never use object names as persistent identity.
- Never make preview/cache/runtime state into Blueprint source-of-truth state.
- Do not weaken schemas/checks merely to make code pass.
- Treat v0.7-D2 diagnostics as foundation infrastructure: establish operation context, trace propagation, transaction journaling, invariant hooks, and reconciliation before broad feature expansion.
- Do not add ad-hoc global loggers to Core/Generators; use approved diagnostic contracts and Application-owned collection.
- Instrumentation must be observational: it must not alter canonical Blueprint data, deterministic GenerationPlans, stable IDs, random-seed progression, ChangeSets, or generated geometry.

## 5. Dependencies
Prefer the standard library and Blender-provided APIs when practical.
Do not add runtime dependencies merely for convenience.
New runtime dependencies require a clear reason plus packaging/licensing/security consideration recorded in the active plan; if they materially change distribution/security, treat that as a product-level decision.

## 6. Error handling
Expected user/configuration failures should become structured diagnostics/results.
Programming invariant violations may raise exceptions.
Capture exceptions only at appropriate Application/Operator/Transaction boundaries, preserve traceback/root cause, journal rollback outcome, and avoid turning a programming failure into an opaque success.
Detect silent failures through preconditions, postconditions, execution receipts, and final reconciliation rather than relying only on exceptions.
Group causal/downstream diagnostics so one root cause does not become an unreadable diagnostic storm.
Never hide broken state with broad exception catches or recovery that silently discards Blueprint/override/extension/user data.

## 7. Tests are implementation
Update/add tests in the same workstream as behavior changes; regression fixes should gain regression coverage where feasible.

Baseline checks:
- `python tools/verify_repo.py`
- `python tools/verify_schemas.py`
- `python tools/verify_fixtures.py`
- `python -m unittest discover -s tests/unit -p "test_*.py"`
- diagnostic contract/fault-injection tests relevant to the changed path

Before final completion also run `python tools/verify_repo.py --strict`, require full fixture/schema validation when available, and run Blender integration/golden/stress checks relevant to touched subsystems.
Never report an unrun check as passing; distinguish environment limitations explicitly.

## 8. Contract changes
Public/persisted contract changes require synchronized docs, schema/version decisions, migration/compatibility handling, tests, and intentional Golden updates when applicable.
Do not edit Golden hashes merely to silence a regression.

## 9. Completion truthfulness
Import success, visible UI, or a large file count is not completion.
Search for accidental stubs/placeholders and classify every planned item as `IMPLEMENTED`, `SCAFFOLDED`, `DEFERRED-BY-SPEC`, or `MISSING`.
An unexplained `MISSING` means incomplete; `SCAFFOLDED` is not implemented.

## 10. Communication and handoff
Use the active execution plan as the durable progress record.
Report architecture conflicts, material failures, and intentional deferrals without narrating every trivial edit.
Use `GIT_AND_HANDOFF.md` whenever another model/session may need to continue the work.
