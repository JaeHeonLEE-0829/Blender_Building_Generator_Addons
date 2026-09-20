# Verification Policy

Canonical lightweight repository check:

`python tools/verify_repo.py`

Strict incomplete-work audit:

`python tools/verify_repo.py --strict`

JSON Schema contract check:

`python tools/verify_schemas.py`

Verification is a gate, not a substitute for task-specific tests.
Before a substantial completion report, run relevant unit/integration/golden tests in addition to these structural checks.

The repository verifier checks harness presence and architecture import boundaries.
Strict mode additionally flags common incomplete-work markers under `src/`.
The schema verifier checks schema JSON, canonical `$id` identity, Draft 2020-12 markers, and Building Creator `$ref` resolution.
