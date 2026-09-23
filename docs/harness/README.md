# Harness reduction record

Baseline: `e25092acda0f7a0b97f825b373ca0c5151788991`.
The sole agent entrypoint is the 413-byte root `AGENTS.md` (formerly 4,573).
All five previous `AGENTS.md` files totalled 6,468 bytes; only the root remains.
Root reduction: 90.97%; all agent entrypoints: 93.61% (UTF-8 bytes, not tokens).

Deleted, not commented out or relocated: `.codex/` guidance, `docs/codex/`
one-shot/bootstrap/review/handoff prompts, local agent rules, and the execution
plan template. Existing execution records and product specifications remain.
No replacement compaction skill, model routing, or mandatory planning loop.

The verifier no longer requires retired process documents. Its import-boundary
and strict-marker logic is unchanged; eight regression tests cover the change.
The `Verify` workflow runs repository, schema, fixture, unit, and compile checks.
Runtime code, schemas, golden fixtures, and existing product tests are unchanged.

These are input-size and regression checks, NOT Astra/Sol performance evidence.
No controlled model A/B run, billed-token measurement, latency measurement, or
success-rate comparison was available. No model-specific performance claim is
made; the remaining map contains repository facts and executable check commands.
