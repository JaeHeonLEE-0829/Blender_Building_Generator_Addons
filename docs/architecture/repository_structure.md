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
application: Commands, services, events, and job orchestration.
generators: Produce GenerationPlan data and do not directly mutate Blender scenes.
assets: Asset schema, registry, resolver, and built-in providers.
profiles: Building-profile composition. Apartment is a reference implementation, not a core scope limit.
blender: All bpy-specific adapters, persistence, handlers, Geometry Nodes mapping, and runtime proxies.
ui: Panels, wizard presentation, gizmos, inspectors, localization, and guided help.
operators: Blender operators that delegate to application commands/services.
validation: Validation and diagnostic implementations.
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

## Repository-level directories

schemas: Concrete schema files are deferred to the schema phase.
tests/unit: Pure core and generator tests.
tests/integration: Blender adapter, transaction, save/load, and undo/redo tests.
tests/golden: Apartment, House, and Factory deterministic reference fixtures.
tests/stress: High-rise, MEP, vegetation, and destruction stress scenarios.
tools: Development-only utilities; runtime packages must not import from tools.

## Current scope

This step establishes boundaries only. Harnesses, JSON schemas, fixtures, Codex instructions, and functional code are intentionally deferred.
