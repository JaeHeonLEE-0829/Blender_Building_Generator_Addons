# AGENTS.md — Repository Map for Coding Agents

## Mission
Implement the approved v0.7 Universal Building / Background Authoring architecture without weakening its contracts.
Apartment is the first reference implementation; the core is universal and must remain reusable for House, Factory, Traditional, and Custom profiles.

## Read first
Before changing code, read in this order:
1. `ARCHITECTURE.md`
2. `docs/architecture/repository_structure.md`
3. `docs/architecture/diagnostics_observability.md` when implementing runtime behavior, validation, transactions, jobs, adapters, or diagnostics
4. `docs/codex/CODEX_INSTRUCTIONS.md` for substantial implementation work
5. the relevant approved planning/architecture document for the task
6. `docs/exec-plans/active/` for an active execution plan
7. the nearest directory-local `AGENTS.md` for files you will edit

## Binding architecture invariants
- Blueprint is the source of truth; Blender Scene data is a realized result.
- `core` must not import `bpy`, UI, operators, or Blender adapters.
- Generators produce `GenerationPlan`; they do not mutate Blender data directly.
- Scene changes flow through PlanDiff -> ChangeSet -> Transaction -> Blender Adapter.
- Committed user overrides, detached objects, and stable IDs must not be silently destroyed.
- Deterministic inputs must produce deterministic logical plans where the contract requires it.
- Object names are locators/display values, never persistent identity.
- Runtime Blender references must not be treated as long-lived domain identity.
- Diagnostics/trace state is observational and must never become Blueprint source-of-truth state.
- Instrumentation must not change deterministic plans, IDs, random-seed progression, ChangeSets, or realized output.
- Preserve causal diagnostic context across jobs, transactions, and Blender main-thread execution.
- User-visible generation paths require enough validation/reconciliation to detect silent partial failures, not only thrown exceptions.

## Instruction priority inside this repository
Apply repository instructions in this order:
1. explicit current user task
2. approved architecture/contracts
3. active execution plan
4. nearest directory-local `AGENTS.md`
5. repository skills/agent guidance
6. existing implementation conventions

An implementation request is not permission to weaken an approved architecture contract.
If the user explicitly changes an architecture decision, update the relevant contract/document together with the code.

## Autonomous execution policy
- Bias toward action and carry the authorized task through to completion.
- Infer routine implementation details from contracts, tests, and repository conventions.
- Do not stop for reversible repository-local choices that can be resolved safely.
- Ask only when authoritative requirements truly conflict, a product decision changes, an irreversible/destructive external action is required, or essential information cannot be recovered from repository context.
- Do not reduce scope merely to save time or tokens.
- Do not silently omit planned functionality.

## Working method
- Inspect before inventing a new interface.
- Prefer small coherent commits and explicit module ownership.
- Keep Blender-specific code behind the Blender boundary.
- Keep data/schema/contract evolution versioned and migration-aware.
- Add or update tests when behavior changes.
- Update docs when a public contract changes.
- Record meaningful deviations or unresolved debt in the active execution plan / tech-debt ledger.

## Validation before completion
Run the repository verification command and all task-relevant tests.
At minimum audit:
- architecture/import boundaries
- deterministic behavior where applicable
- schema/contract consistency when relevant
- Blender integration when Blender-facing code changed
- TODO/FIXME/stub/placeholder/NotImplementedError leakage
- approved-scope coverage
- diagnostic/reconciliation coverage for changed user-visible generation paths

## Completion audit
Before declaring a substantial task complete, classify planned items as:
`IMPLEMENTED`, `SCAFFOLDED`, `DEFERRED-BY-SPEC`, or `MISSING`.
Any unexplained `MISSING` item is a defect, not a successful completion.

## One-shot Astra policy
The root agent owns integration and final decisions.
Use subagents primarily for independent research/review/auditing rather than letting multiple agents invent competing core interfaces.
For a one-shot build, also read `docs/codex/ONE_SHOT_PROTOCOL.md`.
See `.codex/agents/README.md` and `.codex/skills/README.md`.
