# Development tools

Optional utilities, not an agent checklist:

- `verify_repo.py`: source layout/import checks; `--strict` adds marker scanning.
- `verify_runtime.py`: Blender integration runner.
- `stress_runtime.py`: runtime stress scenarios.
- `package_addon.py`: release ZIP packaging.

Use only what the task needs. Runtime packages do not import from `tools`.
