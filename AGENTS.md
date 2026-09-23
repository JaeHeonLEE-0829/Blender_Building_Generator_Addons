# Building Creator

Source: `src/building_creator/`. Tests: `tests/`.
Blueprint is authoritative; Core/Generators are Blender-independent.
Contracts: `ARCHITECTURE.md`, `docs/architecture/`, `schemas/`, `tests/golden/`.

Checks from the repository root:
```sh
python tools/verify_repo.py --strict
python -m unittest discover -s tests/unit -p "test_*.py"
```
Additional checks: `docs/development/verification.md`.
