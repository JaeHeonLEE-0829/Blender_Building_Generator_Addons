# Verification Policy

Canonical lightweight repository check:
`python tools/verify_repo.py`

Strict incomplete-work audit:
`python tools/verify_repo.py --strict`

Verification is a gate, not a substitute for task-specific tests.
Before a substantial completion report, run relevant unit/integration/golden tests in addition to this structural check.

The verifier checks repository harness presence and architecture import boundaries.
Strict mode additionally flags common incomplete-work markers under `src/`.
