# Repository Structure — v0.7

This repository layout implements the approved v0.7 Implementation Architecture Freeze.

## Top-level layout

- src/building_creator/ — runtime add-on source
- docs/ — planning and architecture documents
- schemas/ — versioned JSON Schemas
- tests/ — test suites and fixtures
- tools/ — development-only utilities

## Source package boundaries

core: Pure domain model and contracts. Must not import bpy or UI modules.
application: Commands, services, events, job orchestration, operation/trace context propagation, diagnostic collection, incident grouping, and diagnostic export orchestration.
generators: Produce GenerationPlan data and do not directly mutate Blender scenes. Generators expose deterministic inputs/outputs suitable for boundary validation; they do not own persistence sinks.
assets: Asset schema, registry, resolver, and built-in providers.
profiles: Building-profile composition. Apartment is a reference implementation, not a core scope limit.
blender: All bpy-specific adapters, persistence, handlers, Geometry Nodes mapping, runtime proxies, Blender-state diagnostic snapshots, and runtime diagnostic storage adapters.
ui: Panels, wizard presentation, gizmos, inspectors, localization, guided help, and diagnostic inspection surfaces.
operators: Blender operators that delegate to application commands/services and establish user-operation diagnostic boundaries.
validation: Validation, invariants, manifest comparison/reconciliation, silent-failure detection, and diagnostic classification.
migration: Versioned Blueprint and asset migrations.
sdk: Stable public extension surface.

## Dependency direction

Allowed:
UI / Operators -> Application -> Core
Application -> Blender adapters
Generators -> Core contracts

Forbidden:
core -> bpy
core -> ui
generators -> panels/operators
direct geometry mutation from UI callbacks
direct scene mutation from core generators
diagnostic persistence or Blender-state reads from Core/Generators
diagnostics changing canonical Blueprint/plan/random state

## Repository-level directories

schemas: Concrete schema files are deferred to the schema phase.
tests/unit: Pure core and generator tests.
tests/integration: Blender adapter, transaction, save/load, and undo/redo tests.
tests/golden: Apartment, House, and Factory deterministic reference fixtures.
tests/stress: High-rise, MEP, vegetation, and destruction stress scenarios.
tools: Development-only utilities; runtime packages must not import from tools.

## Diagnostics ownership

The frozen v0.7-D2 observability design is in docs/architecture/diagnostics_observability.md.

- core/contracts owns Blender-independent DiagnosticContext, trace/diagnostic/incident/receipt contracts.
- application owns Session/Operation/Job/Span propagation, collection, incident lifecycle, health/export orchestration.
- validation owns invariant checks, pre/postconditions, manifests, reconciliation, silent-failure detection, and incident classification.
- blender owns bpy-specific state capture, transaction-journal storage, session persistence, redaction-aware environment capture, and main-thread observation.
- operators establish user-visible operation boundaries.
- ui/inspectors presents status, incidents, manual capture, health checks, and export controls.
- tests may use explicit fault-injection hooks; production behavior must not expose uncontrolled failure injection.

## Current scope

This step establishes boundaries only. Harnesses, JSON schemas, fixtures, Codex instructions, and functional code are intentionally deferred.
