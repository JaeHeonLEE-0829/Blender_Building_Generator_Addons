# Development tools

- `verify_repo.py`: source layout/import checks; `--strict` adds marker scanning.
- `verify_runtime.py` runs isolated Blender integration scripts. Use `--only` with the affected script names for development, and `--list` to inspect the selection without launching Blender. For example, `--only test_shared_fences_native test_intervillage_shared_terminal_native` selects both in one command. Omitting `--only` preserves the full suite.
- `stress_runtime.py`: runtime stress scenarios.
- `package_addon.py`: release ZIP packaging.

Runtime packages do not import from `tools`.
