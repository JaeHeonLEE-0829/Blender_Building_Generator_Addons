# Optional checks

Choose checks for the changed behavior; no prescribed sequence or full-suite gate.
From the repository root, for example:

```sh
python -m unittest discover -s tests/unit -p "test_pipeline.py"
```

The full unit suite is available with `-p "test_*.py"`. Blender checks are in
`tests/integration/`; unit tests do not establish Blender runtime behavior.
`tools/verify_repo.py` is an optional architecture check; `tools/package_addon.py`
builds the release ZIP. Development schema/Golden gates and duplicate schema
copies have been removed. Runtime file readers use their packaged formats.
