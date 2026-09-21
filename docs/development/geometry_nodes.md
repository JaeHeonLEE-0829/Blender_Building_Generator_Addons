# Managed Geometry Nodes contracts

`blender.geometry_nodes.contracts` owns the Blender-specific implementation.
Application transactions call its modifier mutation helpers on the Blender main
thread. No registry retains Blender references across load/undo; callers resolve
objects through stable bindings each time.

`SEMANTIC_CONTRACT` is the built-in version 1.0.0 useful geometry modifier. Its
graph transforms incoming geometry and stores FACE integer attributes
`bc_component_index` and `bc_semantic_index`. Scale defaults to identity and
translation to zero. `semantic_id_map(stable_ids)` provides a sorted,
collision-free integer-to-full-ID sidecar for export/attribute interpretation.
Persist the sidecar beside the geometry; object names never act as IDs.

Socket categories are REQUIRED, OPTIONAL, ADVANCED, INTERNAL and OUTPUT.
`geometry_in` is required, `scale` optional, `translation` advanced, integer
semantic indexes internal, and `geometry_out` output. Stable machine keys map
to Blender's generated socket identifiers through a JSON `bc_socket_map`.
Display names can be translated or changed without changing identity.

`GeometryNodesContract` and `SocketContract` are immutable value definitions.
`ContractRegistry.register` rejects conflicting registrations at the same
ID/version. Contract fingerprint excludes display labels and includes socket
keys, categories, types, defaults and generator/version metadata. Persisted
metadata includes ownership, contract ID/version, generator ID/version and
generator API version.

`ensure_group(contract=SEMANTIC_CONTRACT, builder=None)` searches by ownership
and contract identity. Existing damaged or duplicate groups cause a contract
error; they are never silently rewritten. Custom contracts provide a builder
receiving `(group, stable_key_to_identifier_mapping)`. Construction validates
the interface and connected active outputs before publishing a usable group;
failure removes only the newly created group.

`validate_group(group, contract)` returns the stable-key mapping after checking
ownership, all versions/fingerprints, unique mappings, actual socket types and
directions, and connected geometry output. Application can convert
`GNContractError` to the stable `BC.GN.CONTRACT_MISMATCH` diagnostic with context.

`ensure_modifier(obj, owner_key, values=None, contract=..., group=None)` creates
or updates only the owned modifier matching a stable component/stage key. It
preserves unrelated modifiers and refuses detached objects, duplicate ownership,
or silent group replacement. The containing transaction owns rollback and
reconciliation; callers must not invoke this directly from panel callbacks.

Blender 5.2 exposes inputs as `modifier.properties.inputs.<identifier>.value`;
the helper also supports the earlier modifier input-property API. Ownership
resides in the object's `bc_gn_modifiers` JSON sidecar, mapping a stable domain
owner key to the Blender modifier's `persistent_uid` locator. Modifier names
are never identity. Missing locators require reconciliation, and do not silently
create duplicate output. `read_input(modifier, identifier)` reads either API.

`migrate_modifier(modifier, old_contract, new_contract, new_group=...,
key_aliases=None)` preserves input values across compatible same-major versions
using stable keys or explicit aliases. Missing inputs, socket type changes,
different contract identities, and major-version changes require an explicit
adapter instead of silent coercion or data loss. Migration retains old groups
and preserves named-attribute field settings as well as scalar values. It
restores the old group/properties on assignment failure. Existing arbitrary
user modifiers cannot be migrated by this helper.

Run real Blender tests with:

```
blender --background --factory-startup --python-exit-code 1 --python tests/integration/test_gn.py
```

Tests inspect evaluated geometry, transformed vertices, semantic attributes,
display-name independence, malformed socket detection, compatible migration,
registration conflicts, detached content, and main-thread guards.
