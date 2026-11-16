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


## Selecting isolated Blender checks

`tools/verify_runtime.py` requires `--test FILE`, `--all`, or `--list`.
A command without a selector now stops with usage instead of launching the full suite.
Use the changed behavior to choose files; the full suite remains optional.
Update active callers to provide a selector; historical command records stay unchanged.

```sh
python tools/verify_runtime.py --list
python tools/verify_runtime.py --blender /path/to/blender --test test_city.py --report /tmp/city-check.json
python tools/verify_runtime.py --blender /path/to/blender --test run_blender.py --test test_architecture_city.py
python tools/verify_runtime.py --blender /path/to/blender --all --keep-going --timeout 600
```

`--test` accepts listed basenames or paths to those files and removes duplicates.
`--all` requires `tests/integration/run_blender.py` and adds discovered `test_*.py` files;
it does not include GUI, gallery, or performance helpers. Run those separately when needed.
Every file uses a separate factory-startup Blender process. The default is to stop
on the first failed file. The 300-second per-file timeout is a configurable operational
default, not a measured performance target. Set a positive finite `--timeout` as needed;
`--keep-going` continues the selected list after failures.
Timeouts fail the run and add `timed_out: true` with exit code `124` to the JSON list
report. Successful output stays summarized; reports retain each executed file's output.

Output uses a temporary file, avoiding a wait for descendant-held output pipes.
Timeout cleanup targets the launched POSIX process group, or on Windows its PID tree
using bounded `taskkill /PID ... /T /F`, with bounded parent-kill fallback. Cleanup
errors stop further tests even with `--keep-going`. Children that escape the process
group/tree are outside this cleanup guarantee. The Windows branch has command-shape
mock coverage only; it has not been validated on a live Windows host.
Cleanup adds bounded waits after the configured timeout; it is not an exact wall-clock
deadline. Ctrl+C requests the same cleanup, records `cancelled: true` and exit code 130,
and stops the selection even with `--keep-going`.

Execution commands print one `RUN_ID`. After argument parsing, `--report` is cleared
to `[]` before target validation or launch; `--list --report` is rejected. Each result
retains the existing fields and adds `run_id` and the deduplicated `selected_count`.
Accept a report only with the current invocation's exit code 0, matching `RUN_ID`,
and exactly `selected_count` entries, all successful. Empty, truncated, mixed-run, or
incomplete reports are not successful verification. Early argument-parse errors create
no current results: never treat an existing report from an earlier command as current.

For actual GUI timing, cancellation and preview measurements, see
[responsive jobs](responsive_jobs.md) and `tests/integration/responsiveness_gui.py`.

For entrances, painterly planting, whole presets and profile switching, see
[design transitions](design-transitions.md). The dedicated GUI harness checks
the save/cancel dialog with Blender's real event loop.

For the versioned surface system, image channels, trim sharing and revised foliage,
see [surfaces](surfaces.md), `test_surfaces.py` in both test suites, and the isolated
`tests/integration/surface_gallery.py` rendering harness.

For editable, shared-design city placement, see [city layout](city-layout.md).
`test_city.py` checks transactions and persistence, `city_gui.py` runs real UI
events in an isolated Blender, and `city_performance.py` measures repeated and
mixed-design placement separately.

For opt-in architectural kits, footprint icons, tiered L/U envelopes and module overrides,
see [architecture kits](architecture-kits.md). `architecture_gallery.py` writes a 3×3
render matrix and a saved test blend; `architecture_reopen.py` verifies it in a fresh
Blender and exercises undo/redo. `architecture_sharing.py` measures update scopes.
`test_architecture_ui.py` and `test_architecture_city.py` exercise the native operators
and existing city edit flow. Always run these in a separate Blender process.
