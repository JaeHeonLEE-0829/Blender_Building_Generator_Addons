# Development Tools

Repository and development utilities belong here.
Runtime add-on packages must not import from `tools`.

## Repository verifier
- `python tools/verify_repo.py` — harness/architecture boundary check
- `python tools/verify_repo.py --strict` — additionally flags common incomplete-work markers under `src/`

Future harness automation may be added here, but runtime add-on code must remain independent of this directory.
