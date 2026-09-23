# Verification commands

From the repository root; choose checks relevant to the change.

```sh
python tools/verify_repo.py
python tools/verify_repo.py --strict
python tools/verify_schemas.py
python tools/verify_fixtures.py --require-jsonschema
python -m unittest discover -s tests/unit -p "test_*.py"
python -m compileall -q src tools
python tools/package_addon.py
```

`jsonschema` is a development-only dependency. Blender checks live in
`tests/integration/`; use an available supported Blender executable. Unit/static
checks alone do not demonstrate Blender runtime behavior. Strict mode also scans
source for incomplete-work markers; it does not enforce agent paperwork.
