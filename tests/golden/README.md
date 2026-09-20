# Golden Reference Buildings

These are small, deterministic v0.7 reference Blueprints used to detect architecture and behavior regressions before large scenes exist.

## Fixtures

- `apartment/` — `BC_GOLDEN_APARTMENT_SMALL`: Site → Massing → Facade → Openings, with a main door and repeated residential windows.
- `house/` — `BC_GOLDEN_HOUSE_SMALL`: pitched roof participates before facade/openings and a Porch depends on the main entrance.
- `factory/` — `BC_GOLDEN_FACTORY_SMALL`: loading dock, roof fixture, and an MEP exhaust route exercise industrial dependencies.

Each directory contains:

- `blueprint.json` — authoritative fixture input.
- `expected.json` — canonical hash plus stable IDs/counts/semantic expectations.

The fixtures intentionally stay small. They test the **Universal Core**, not visual quality.

## Verify

```bash
python tools/verify_fixtures.py
python -m unittest tests.unit.test_golden_fixtures
```

If the fixture contract changes intentionally, update the Blueprint and expected manifest together and treat it as a reviewed contract change.


## Diagnostics independence

v0.7-D2 runtime diagnostics are observational and are not stored in these Blueprint fixtures. Adding instrumentation must not change the fixture Blueprint canonical hashes. Blender integration/golden execution may later assert reconciliation success and absence of unexpected ERROR/CRITICAL diagnostics without rewriting the authoritative fixture inputs merely for logging.
