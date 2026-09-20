# JSON Schemas

The v0.7 data contracts are implemented as JSON Schema Draft 2020-12 documents.

## Schema family

- `common.schema.json` — stable IDs, coordinates, transforms, shared references, extensions
- `blueprint.schema.json` — Building Blueprint source-of-truth document
- `component.schema.json` — generated/overridden building components
- `stage.schema.json` — Stage DAG node state
- `profile.schema.json` — composable building/profile data
- `parameter.schema.json` — parameter metadata and dirty-domain contract
- `rule.schema.json` — declarative Rule DSL AST
- `distribution.schema.json` — distribution curve/stack definitions
- `asset.schema.json` — user/built-in asset metadata
- `bc_pack.schema.json` — code-free Data Pack manifest
- `bc_plugin.schema.json` — Code Plugin manifest
- `diagnostic.schema.json` — v0.7-D2 trace, diagnostic, incident, transaction-journal, and execution-receipt records
- `diagnostic_bundle.schema.json` — sanitized diagnostic export bundle manifest
- `catalog.json` — local file ↔ canonical `$id` catalog

Canonical IDs use the logical `building-creator://schema/.../1.0` namespace and do not depend on repository URLs.

## Version policy

Schema versions evolve independently from the add-on version. The initial frozen contract family is **1.0** and individual documents carry semantic document versions where appropriate.

Core-owned objects default to `additionalProperties: false`. Extensibility is explicit through the `extensions` namespace or intentional parameter/value maps.

Unknown incompatible future core fields must not be silently discarded. A future loader should prefer migration or read-only compatibility.

## Validation

Run:

```bash
python tools/verify_schemas.py
```

This zero-dependency check validates JSON parsing, catalog identity, Draft 2020-12 markers, unique `$id` values, and Building Creator `$ref` targets.

Full instance validation against example/fixture documents will be added with the Golden/Test Fixture phase.


Diagnostic formats are observational contracts and version independently from Blueprint, generator API, asset schema, GN contracts, SDK, and the add-on version. Runtime diagnostic records must not be embedded into Blueprint merely for persistence.
