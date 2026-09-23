# Parameter, profile, rule, and distribution resolution

Runtime implementation is pure standard-library code in `core.profile`,
`core.rules`, and `core.distribution`. Application boundaries validate persisted
documents using the packaged runtime formats before calling these functions. Core also
checks semantic invariants and bounded evaluation constraints. Failures raise
`ValueError` (`RuleError` / `DistributionError` subclasses) for Application to
convert into contextual diagnostics. None of these functions mutates its input.

## Profiles and metadata

`resolve_profiles(profiles, *, stack=None, parameters=None,
component_overrides=None, property_overrides=None, definitions=())` returns
`ResolvedProfile`. Full profile documents can be an iterable or dictionary.
An explicit Blueprint profile stack resolves exact ID/version pairs; missing
versions are errors. Multiple available versions require explicit selection.

Architectural layer order is Universal, Building Type, Region, Era,
Architectural Style, Project, Custom, User. Custom is a project-level extension
layer before User. Within a layer increasing priority wins; profile ID breaks
ties deterministically. Stack priority overrides the document priority. Disabled
profiles do not contribute. Explicit Blueprint parameters then component
overrides then property overrides win over profile defaults. This is a runtime
resolution policy; resolution does not mutate its input documents.

Capabilities compose by union. Stage configuration composes by stage type, with
later explicit fields replacing earlier fields; `enabled: false` suppresses a
stage. Stage order remains a presentation hint, never a replacement for DAG
edges. Rule and distribution references compose in first-occurrence order.
Asset preferences compose by preference key. Parameter keys are flat dotted
strings; object-valued parameters are atomic values rather than deep merges.

`resolve_parameters(definitions, layers)` accepts ordered `(source_id, mapping)`
layers. It preserves metadata and complete assignment histories as
`ParameterSource(source, value)` tuples under `.provenance`. Definitions supply
the DEFAULT layer. Type, finite number, range, enum, vector, color, and reference
checks reject invalid values without coercion. Unknown parameter keys survive
for extension providers. ResolvedProfile exposes `.parameters`, `.provenance`,
`.metadata`, `.capabilities`, `.stage_configuration`, `.profile_ids`,
`.rule_refs`, `.distribution_refs`, and `.asset_preferences`.

## Rules

`evaluate_condition(expression, context)` implements all frozen condition
operators; `apply_rules(rules, context)` returns `RuleResult(values,
applied_rules, provenance)`. Increasing rule priority wins; stable ID breaks
ties. Rules observe earlier assignments. Every action in the schema is
implemented. Arithmetic requires existing finite numeric targets. Tag actions
require an existing list of strings. SET/SELECT_VARIANT and ENABLE/DISABLE may
introduce targets. Collection operands use references as required by schema.

References first resolve exact dotted keys, then nested dictionaries. Returned
assignments are flat dotted keys and therefore override any nested defaults.
Missing evaluated references are errors. Unvisited expression branches still
receive structural validation. Default budgets are depth 32, 4096 expression
nodes, 4096 rules and 16384 actions. Rules cannot execute Python or access
attributes, builtins, files, imports, or Blender.

## Distributions

`evaluate_curve(curve, x, *, seed=0)` implements every schema curve kind.
Inputs default to [0,1], with `domain_min`, `domain_max`, and `clamp` parameters.
`output_min`/`output_max` scale the resulting value. CONSTANT uses `value`;
EASE_IN/OUT use positive `exponent`; BELL uses `center` and positive `width`;
STEP uses `threshold`, `low`, and `high`; PERIODIC uses `frequency` and `phase`
in turns. S_CURVE is smoothstep; U_CURVE is squared distance from the midpoint.

NOISE is smooth deterministic lattice noise with `frequency`, 1–16 `octaves`,
and `persistence` in [0,1]. CLUSTER is the maximum Gaussian weight around seeded
centers, with positive `radius`, 1–1024 `count`, and optional explicit `centers`.
Both use independent `seed_for` paths, never global random state.

CUSTOM_BEZIER evaluates cubic handles by bounded bisection of monotonic x;
missing handles produce linear slopes. Point interpolation selects CONSTANT,
LINEAR, or BEZIER for the following segment. Non-monotonic handles are rejected
as ambiguous function curves. PAINTED_MASK linearly interpolates explicit points
or evenly spaced numeric `parameters.samples`. Missing samples are errors.
Point arrays contain at most 65536 unique x coordinates. Outside the point
range the closest endpoint value is used.

`evaluate_distribution(distribution, context, *, seed=0, mask_rules=None)`
requires existing numeric input/output references. Distribution ID derives an
independent seed. A mask is a resolved rule document; its enabled flag and
condition select application, without executing its actions. Unresolved masks
are errors. ADD/MULTIPLY/MIN/MAX/REPLACE compute a target and strength weights
the delta from the original value to that target: zero strength is identity.
`apply_distributions(distributions, context, ...)` applies the explicit sequence
to a copied context. Duplicate IDs are rejected. No schema priority is invented
for distributions.
