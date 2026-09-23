# Tests

`unit/` covers Python behavior; `integration/` needs Blender; `stress/` contains
stress scenarios. Run the relevant tests, not a mandatory suite on every task.

Profile tests create their inputs through the public authoring API and compare
behavior, not committed hashes, fixed counts or frozen ID lists. There is no
Golden catalog or external `jsonschema` test dependency.
