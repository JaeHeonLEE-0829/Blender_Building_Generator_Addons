# Verification Policy

Canonical lightweight repository check:

`python tools/verify_repo.py`

Strict incomplete-work audit:

`python tools/verify_repo.py --strict`

JSON Schema contract check:

`python tools/verify_schemas.py`

Golden Fixture semantic/hash check:

`python tools/verify_fixtures.py`

Require full Draft 2020-12 instance validation when `jsonschema` is installed:

`python tools/verify_fixtures.py --require-jsonschema`

Unit regression tests for fixture semantics:

`python -m unittest tests.unit.test_golden_fixtures`

Verification is a gate, not a substitute for task-specific tests.
Before a substantial completion report, run relevant unit/integration/golden tests in addition to these structural checks.


v0.7-D2 diagnostic contract check is part of the unit suite:

`python -m unittest tests.unit.test_diagnostic_contracts`

When diagnostics implementation begins, task-specific verification must also cover silent-failure detection, transaction journal closure/recovery, context propagation, and observer non-interference. Runtime diagnostic files are not repository artifacts and must not be required for ordinary source-tree verification.
