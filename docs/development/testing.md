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
