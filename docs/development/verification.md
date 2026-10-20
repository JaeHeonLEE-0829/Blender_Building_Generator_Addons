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
