# Assets and public extension contracts

The public imports are `building_creator.assets` and `building_creator.sdk`.
Metadata is validated against the frozen schema family. Registry documents are
canonical immutable values; returned dictionaries are copies. Registering a changed
asset under an existing ID/version is an error: publish a new version. Bindings can
pin asset ID, version and content hash with EXACT; resolution never substitutes a
different asset when that pin is unavailable. AUTO applies semantic/type, profile,
host, render, dimensions and capability constraints before preference scores. Equal
scores use a seed-derived stable hash independent of registration order.

`RegistrationDraft` accepts copied source metadata, invalidates validation after
every edit, and requires validation before registration. The Blender UI owns source
selection, copying its geometry manifest, anchor interaction and actual preview
rendering. `thumbnail_cache_key` includes content/version, adapter transform,
thumbnail profile/version and render settings. It does not render an image itself.

`PluginRegistry.register(manifest, plugin, granted_permissions=())` checks versions,
capabilities and permission grants before invoking the explicitly supplied plugin
object. Plugins implement `register(context)` and `unregister(context)`; context
registration names must begin with the manifest ID plus a dot. Public contracts:

- GENERATOR implements `generate`.
- PROFILE_PROVIDER implements `profiles`.
- RULE_PROVIDER implements `rules`.
- ASSET_PROVIDER implements `assets`.
- VALIDATOR implements `validate`.
- EXPORT_ADAPTER implements `export`.

Failed registration removes partial registry entries; unregister removes ownership
even if plugin cleanup raises. Python code plugins are trusted executable code, not
a sandbox. Permission declarations are admission checks. They do not restrict
Python once a caller has explicitly loaded code. The SDK never imports a manifest
entrypoint implicitly. Missing-provider lookup fails with a freeze instruction;
`missing_extensions` reports namespaces without deleting or rewriting their data.
The application must preserve affected output and Blueprint extension payloads.

Version requirements support exact SemVer, comparators, conjunctions separated by
spaces or commas, `||`, caret, tilde and `*`. Unsupported grammar fails closed.

`load_data_pack(directory)` reads `bc_pack.json` and only declared JSON documents.
Paths are relative POSIX paths confined to the pack root, including after symlink
resolution. Profile/rule/distribution/asset documents receive schema validation;
localization/help are JSON objects. External .blend sources must exist inside the
pack. They are metadata here and are never opened or executed by the loader.
MATERIAL and GEOMETRY_NODES use asset metadata entries because the frozen manifest
has no separate path categories for them. Data Packs cannot import Python.

`DataPackRegistry` installs all asset entries atomically and unregisters by owner.
Colliding asset ID/versions from different owners fail instead of silently changing
bindings. For declarative profile/rule/distribution selection, higher integer
`extensions.org.buildingcreator.priority` wins, with pack ID as a stable tie breaker.
Removing the winning pack reveals the remaining definition. The final profile/rule
resolver remains responsible for combining the returned document values.

The contract tests exercise failed registration rollback, ownership, immutable
versions, exact pins, hard filters, deterministic resolution, permission admission,
preservation of missing plugin data, and malicious pack paths.
