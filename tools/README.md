# Development Tools

Repository and development utilities belong here.
Runtime add-on packages must not import from `tools`.

## Verification

- `python tools/verify_repo.py` — harness/architecture boundary check
- `python tools/verify_repo.py --strict` — additionally flags common incomplete-work markers under `src/`
- `python tools/verify_schemas.py` — JSON Schema catalog/ref verification
- `python tools/verify_fixtures.py` — Golden Fixture semantics/hash verification
- `python tools/verify_fixtures.py --require-jsonschema` — require full JSON Schema instance validation

Future repository automation may be added here, but runtime add-on code must remain independent of this directory.
