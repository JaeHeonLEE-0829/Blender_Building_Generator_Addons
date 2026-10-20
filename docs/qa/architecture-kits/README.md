# Architectural kit acceptance evidence

Blender MCP launched fresh Blender 5.2.2 LTS processes, leaving the interactive
user scenes intact. Images use Cycles, 16 samples, 1500×1050. Grey images use one
material override and the same lighting.

- `nine-grey.png`, `nine-color.png`: Seoul / Tokyo / Civic kits × rectangle / L / U.
- `street-grey.png`, `street-color.png`: collection instances of those nine designs.
- `u-corner-grey.png`: inward-facing walls, balconies and open U roof.
- `setback-grey.png`: lower wing and upper setback, with exposed roof guards.
- `report.json`: gallery, original timings, transaction checks and saved design hashes.
- `reopen-report.json`: fresh-process reload of ten designs, undo and redo.
- `sharing-report.json`: later separate-process timing and mesh sharing measurements.

The gallery predates the final UI-only single-window button and mesh-sharing
optimization. Geometry is unchanged; those paths were subsequently checked by
`test_architecture_ui.py`, `architecture_sharing.py`, and the installed ZIP test.
The saved gallery also exposed stale transforms in inactive scenes; the later
reopen test passes after the adapter observation fix.

Reproduce from the repository root with a **separate** Blender:

```sh
blender --background --factory-startup --python-exit-code 1 --python tests/integration/architecture_gallery.py -- OUT
blender --background --factory-startup --python-exit-code 1 --python tests/integration/architecture_reopen.py -- OUT
blender --background --factory-startup --python-exit-code 1 --python tests/integration/architecture_sharing.py -- OUT
blender --background --factory-startup --python-exit-code 1 --python tests/integration/test_architecture_ui.py
blender --background --factory-startup --python-exit-code 1 --python tests/integration/test_architecture_city.py
```

The generated `.blend` is intentionally a local test artifact, not a committed
scene replacement. See the [development guide](../../development/architecture-kits.md)
for evidence scope, measured performance, reference sources and limitations.
