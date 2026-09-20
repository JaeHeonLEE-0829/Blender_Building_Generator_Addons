# Tests

Test suites are separated by responsibility:

- `unit/` — pure core and generator tests; Blender not required
- `integration/` — Blender adapter, transaction, save/load, undo/redo tests
- `golden/` — deterministic Apartment, House, and Factory reference Blueprints
- `stress/` — stable scenario descriptors for future performance/stress execution

Current executable fixture checks:

```bash
python tools/verify_fixtures.py
python -m unittest tests.unit.test_golden_fixtures
```

If `jsonschema` is available, the fixture verifier also performs full Draft 2020-12 Blueprint validation. Use `--require-jsonschema` when full Schema validation must be mandatory.
