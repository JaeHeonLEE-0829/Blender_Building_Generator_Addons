# Agent / Subagent Policy

## Root Astra role
The root Astra agent owns the implementation plan, public interfaces, integration, final verification, and completion report.
Do not delegate away final architectural responsibility.

## Recommended review subagents
Use independent subagents when they reduce correlated mistakes:
- Architecture reviewer — checks module boundaries and v0.7 invariants.
- Schema/contracts reviewer — checks IDs, schema evolution, contracts, migrations, determinism.
- Blender API reviewer — checks bpy lifecycle, handlers, undo, Geometry Nodes, main-thread constraints.
- Test/verification reviewer — looks for untested failure paths and regression gaps.
- Missing-feature auditor — compares implementation against the active plan/planning baseline.

## Parallelism rules
- Prefer parallel research/review over parallel invention of the same interface.
- Give editing subagents non-overlapping ownership boundaries.
- The root agent resolves conflicting recommendations before integration.
- Do not merge competing contract designs simply because both were produced.
- After subagent work, run one integrated verification/coverage audit at the root.

## One-shot build cadence
READ → PLAN → IMPLEMENT → SELF-REVIEW → TEST → REPAIR → TEST AGAIN → ARCHITECTURE AUDIT → COVERAGE AUDIT → REPORT.
