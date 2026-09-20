# ARCHITECTURE.md — v0.7 Frozen Invariants

This is the concise implementation-facing summary of the approved v0.7 architecture.
Detailed planning remains under `docs/`; this file defines the invariants code must preserve.

## 1. Layers

```text
UI / Operators
      ↓
Application (commands/services/events/jobs)
      ↓
Core domain

Application → Blender adapters → Blender data
Generators → Core contracts
```

Forbidden dependencies include `core -> bpy`, `core -> ui`, generator -> panels/operators, and direct geometry mutation from UI callbacks.

## 2. Source of truth
`BuildingBlueprint` is authoritative persistent domain state.
Blender objects/collections/modifiers are realized bindings of Blueprint components.
PropertyGroups are UI/runtime proxies, not a competing source of truth.

## 3. Generation pipeline
```text
Blueprint/Profile/Rules/Distribution
→ Generator
→ GenerationPlan
→ PlanDiffService
→ ChangeSet
→ BuildingTransaction
→ BlenderExecutionAdapter
→ Preview/Validation
→ Atomic Commit or Rollback
```

Regeneration must be incremental when possible; delete-all/rebuild-all is not the default.

## 4. Identity and coordinates
- Core length unit: meters.
- Building local: +X right, -Y front, +Z up.
- Facade local: U left-to-right as viewed from outside, V bottom-to-top, N outward.
- Persistent entities use stable IDs; object names are not identity.
- Core transforms are Blender-independent value objects.

## 5. Profiles
Profiles compose rather than forming a deep inheritance hierarchy:
`Universal -> Building Type -> Region -> Era -> Architectural Style -> Project -> User`.
Building Type and Architectural Style remain separate concepts.
Stages are represented internally as a DAG, not a globally fixed 00..15 chain.

## 6. Overrides and external edits
Externally modified managed objects must be detected and reconciled.
Supported resolution includes accepting an override, detaching from generation, or restoring the generated result.
Detached content must no longer be changed by generators.

## 7. Blender lifetime
Do not store long-lived `bpy` ID references as domain identity.
Bindings are rebuilt/reconciled after load and undo/redo.
Heavy pure computation may run outside Blender mutation paths; actual Blender data mutation occurs through the main-thread adapter/scheduler boundary.

## 8. Geometry Nodes
Managed Geometry Nodes groups use versioned interface contracts.
Contract keys are stable public names; Blender socket identifiers are adapter-level mappings.
Managed modifiers must not overwrite unrelated user modifiers.

## 9. Assets and extensions
Assets are versioned, validated, and content-hashed.
Prefer declarative Data Packs for profiles/rules/assets; Python Code Plugins are reserved for new algorithms/integrations.
Data Packs never execute arbitrary Python.
External code uses the public SDK only; internal modules are not compatibility promises.

## 10. Undo and transactions
A successful user-visible Building transaction should correspond to one coherent Blender Undo step where practical.
Cancellation/rollback is implemented by the Building transaction itself rather than relying on Blender Undo as an internal recovery mechanism.

## 11. Compatibility
Schema, generator API, asset schema, GN contract, and SDK versions evolve independently.
Future/unknown incompatible documents should be preserved rather than destructively rewritten; read-only compatibility is preferred when safe migration is unavailable.

## 12. Diagnostics and observability
Diagnostics are a cross-cutting architecture contract, not a late UI feature.
Runtime diagnostics, traces, incident data, manifests, and transaction journals are observational state and must not become competing Blueprint source-of-truth state.
Observability must not alter Blueprint hashes, deterministic GenerationPlans, stable IDs, random-seed progression, ChangeSets, or realized geometry.
Expected user/configuration failures become structured diagnostics/results; programming invariant violations may raise exceptions but must not be silently swallowed.
User-visible operations must preserve causal trace context across Application jobs and the Blender main-thread boundary.
Generation and transaction boundaries must support preconditions, postconditions, reconciliation, and execution receipts sufficient to detect silent/partial failures.
Transaction begin/commit/rollback state must be journalable so an unclean prior session can be detected after restart.
Diagnostics storage/export must be fail-safe, bounded, privacy-aware, and independent of canonical project data.
The detailed frozen contract is documented in docs/architecture/diagnostics_observability.md.

## 13. Architecture freeze
Changes to these invariants require an explicit architecture decision, documentation update, migration/compatibility review where relevant, and matching tests.
