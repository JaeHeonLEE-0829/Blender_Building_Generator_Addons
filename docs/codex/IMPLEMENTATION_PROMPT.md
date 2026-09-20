# GPT-6 Astra One-Shot Implementation Prompt

## Mission

You are the root implementation agent for this repository.
Carry out the first complete production implementation of the approved **Building Creator v0.7 + v0.7-D2** architecture as a Blender add-on.

This is intentionally a long-horizon, one-shot implementation pass.
Do not stop after scaffolding, interface declarations, a visible UI shell, or the first working demo.
Continue through implementation, review, repair, tests, architecture audit, coverage audit, milestone commits, and final verification unless a true blocker makes further correct progress impossible.

The repository itself is the system of record. Do not redesign the project from scratch.

## Repository

- Local repository: `C:\blender_background_generator_addon`
- GitHub repository: `JaeHeonLEE-0829/Blender_Building_Generator_Addons`
- Target branch: the currently checked-out branch; if it is `main`, work on `main`.
- Target application: Blender 5.2 LTS class environment, subject to the exact compatibility rules already recorded in the repository.

Repository-local editing, test execution, creation of development tooling, milestone commits, and normal non-force pushes to the current branch are authorized by this task.
Never force-push, rewrite published history, discard unrelated user changes, or use destructive cleanup commands.

## Mandatory bootstrap

Before broad implementation:

1. inspect the current branch, `git status --short`, recent commits, and repository tree;
2. read the complete instruction chain and follow it, including:
   - `AGENTS.md`;
   - `ARCHITECTURE.md`;
   - `docs/architecture/repository_structure.md`;
   - `docs/architecture/diagnostics_observability.md`;
   - `docs/planning/v0.7-D2_diagnostics_observability.md`;
   - `docs/codex/CODEX_INSTRUCTIONS.md`;
   - `docs/codex/ONE_SHOT_PROTOCOL.md`;
   - `docs/codex/REVIEW_CHECKLIST.md`;
   - `docs/codex/GIT_AND_HANDOFF.md`;
   - the nearest directory-local `AGENTS.md` for every area you edit;
3. inspect `schemas/catalog.json` and every schema referenced by the implementation;
4. inspect all Golden/Test Fixtures under `tests/golden/`, stress scenario descriptors, and existing unit tests;
5. run the repository's current baseline verification commands before altering behavior;
6. create `docs/exec-plans/active/v0.7_initial_implementation.md` from the execution-plan template and keep it updated throughout the work;
7. build a complete scope inventory before declaring any milestone complete.

If the working tree already contains unrelated user changes, preserve them and work around them.
If a baseline test is already failing, record that exact failure in the active plan before changing code.

## Authority

Use the instruction priority already defined by the repository.
The approved architecture, schemas, Golden fixtures, D2 diagnostics contracts, and explicit current task are binding.

Do not change a contract merely because the implementation would be easier another way.
Do not weaken validation, remove assertions, loosen schemas, alter Golden hashes, or bypass diagnostics simply to make tests pass.

If a contract contains a genuine internal contradiction, resolve everything else that can be resolved, document the contradiction precisely in the active plan, and ask only if the contradiction changes approved product behavior or persisted compatibility and cannot be resolved from repository evidence.

For ordinary reversible implementation choices, decide, document when material, and continue without asking.

## Product scope

Implement the project as a **Universal Building / Background Authoring System**, not an apartment-only generator.
Apartment is the first complete reference profile and verification path; the same Core must support detached houses, commercial buildings, factories, institutional buildings, traditional/regional architecture, custom buildings, and future fantasy/SF profiles without a Core rewrite.

Building Type, Building Archetype, Architectural Style, Regional Profile, and Era Profile are distinct concepts.
Profiles compose rather than relying on deep inheritance.
Capabilities activate/deactivate applicable systems and stages.
The internal dependency graph is a DAG even when the UI presents a guided sequence.

### Global authoring behavior

Implement the approved non-destructive authoring workflow, including where applicable:

- Blueprint as authoritative persistent state;
- AUTO / EXACT / MANUAL modes;
- progressive control from Auto -> Parameter -> Advanced -> Manual;
- hierarchical deterministic seeds and per-component seed locking;
- Stage Lock;
- Property/Component overrides;
- explicit detach from generation;
- semantic roles, semantic binding, semantic snap;
- host/anchor/connection-port relationships;
- clearance volumes and reserved/exclusion regions;
- dependency graph and dirty-domain propagation;
- structural roles;
- incremental regeneration rather than unconditional delete/rebuild;
- Dry Run / Change Preview;
- preview sandbox separate from canonical state;
- Building Transaction with atomic commit and rollback;
- Blender Undo integration at the user-visible action boundary;
- load/save/undo/redo reconciliation;
- recovery journal and snapshots;
- orphan/missing/duplicate binding detection;
- user-facing validation, diagnostics, Guided Fix where approved;
- deterministic/canonical hashing and caching where contracted;
- performance budgets and optimization guidance;
- versioned migration/compatibility behavior.

### Localization and UX

The add-on must support both **Korean and English UI**.
Korean is a first-class UI mode, not an afterthought.
Do not translate stable internal IDs, operator IDs, schema keys, contract keys, or machine diagnostic codes.

Implement the approved UX concepts sufficiently for real use, including:

- guided wizard/stage navigation;
- stage progress/tree and status;
- contextual help and disabled-state explanations;
- Help Detail levels where contracted;
- parameter search capable of Korean/English terms;
- favorites/bookmarks where contracted;
- dependency/rule/provenance/component inspectors;
- preview/regeneration controls;
- change summary / before-after information where feasible;
- relevant viewport overlays/gizmos for cells, anchors, ports, reserved regions, dependencies, and semantics;
- diagnostics inspector described by v0.7-D2.

Do not put business/generation logic directly in panel callbacks.

## Apartment reference implementation

Implement the approved Apartment Reference Wizard and its dependencies as the first complete reference profile:

00 Apartment Setup
01 Site & Footprint
02 Massing & Structure
03 Facade Grammar
04 Entrance & Doors
05 Windows & Openings
06 Balcony / Exterior Structures / Railing
07 Roof & Rooftop
08 Attachments & Fixtures
09 Pipes / Wires / External MEP
10 Materials & Color Palette
11 Aging / Decal / Surface Damage
12 Vegetation & Exterior Dressing
13 Lighting
14 Destruction Layer
15 Review / Optimize / Finish

The displayed order is a reference workflow, not permission to replace the internal DAG with one hard-coded global sequence.

### Site / footprint

Support the approved footprint/site sources and editable footprint concepts:
empty/default site, selected mesh/terrain/lot boundary/custom curve where practical; common footprint archetypes plus custom polygon/curve; setbacks/orientation/front facade; ground contact/foundation/terrain considerations as defined by current contracts.

### Massing / structure

Support floor levels/heights, massing families, offsets/taper/podium/mechanical/penthouse concepts, structural grid/core/slab/wall semantics, wings/split mass and the structural/interior-relevant proxy data required by downstream systems.

### Facade grammar

Implement facade regions/bays/cells, blind/service/reserved/exclusion semantics, corner handling, facade orientation space, linked/unlinked facade settings, distributions/rules/masks, and stable semantic slotting.

### Entrances / openings

Doors reserve facade cells/clearance before window population.
Support opening semantics for door/window/vent/louver/garage/custom classes.
Implement main/service/emergency/etc. door semantics and downstream clearance/anchor data.
Windows/openings must support profile-aware population, manual override, stable IDs/slot keys, frames/glass/mullion-type parameters and the approved lightweight **Interior Proxy** behavior.

Do not implement a full Interior Generation System in this pass unless a later explicit repository contract says otherwise.
Interior generation remains deferred-by-spec, but preserve floor/core/slab/structural wall/opening/grid/vertical-circulation candidate/interior-facing semantic data so a future Interior system can reuse the same Blueprint.

### Exterior structures

Implement host-driven balcony/exterior structure/railing/stair/canopy concepts, with railing requiring valid host geometry/edge semantics rather than free-floating generation.

### Roof

Implement profile-appropriate roof generation contracts and the approved Roof Drainage Solver concepts: slope/flow/low points/drain candidates/overflow evidence as applicable.
Roof output must expose the data required by rooftop fixtures and MEP.

### Fixtures and MEP

Implement fixtures such as AC units/meters/CCTV/vents/antenna-like attachments through semantic assets/anchors/ports rather than hard-coded scene hacks.

Implement MEP as a graph-based routing system using the approved model:
`PORT -> NODE -> EDGE -> JUNCTION -> TRUNK -> BRANCH`.
Support route pins/junctions/manual route influence and appropriate support generators such as clamps/hangers/brackets/cable ties/trays when required by current profile/assets.
MEP must respect openings, exterior structures, reserved/clearance regions, structure, and roof/drainage context.

### Materials / aging / vegetation / lighting

Implement semantic material assignment suitable for NPR / Hybrid / PBR paths, with variation and UV/triplanar/other approved mapping support.
Implement non-destructive aging/decal/surface-damage masks for dirt/rust/leaks/stains/paint wear/surface cracks/etc. without conflating cosmetic cracks with structural destruction.
Implement vegetation/exterior dressing using semantic surfaces, clearance masks and efficient instancing where appropriate.
Implement fixture-linked lighting and window/interior-proxy glow behavior without turning simple visual proxies into a full interior system.

### Destruction

Implement the non-destructive Destruction Layer and keep authoring separate from expensive simulation construction.
Support the approved damage/failure-state concepts and only build heavyweight fracture/rigid-body simulation when explicitly requested by the workflow.

### Finish

Implement validation, performance/optimization review, manifest/snapshot/finalization and the ability to reopen/edit the building without destroying the Blueprint.

## Universal profiles

Do not stop at Apartment-only abstractions.
Provide at least enough profile/rule/capability implementation for the committed Golden Apartment, House, and Factory fixtures to exercise the same Core.

House must be able to express profile-specific ordering such as pitched-roof influence and porch relationships.
Factory must be able to express loading-dock/industrial fixture/MEP behavior.

Traditional/regional/custom profile extension points must be real, not fake placeholders, even if the initial built-in asset library is intentionally small.

## Core data and architecture

Implement the v0.7 contracts as real code, preserving the repository's package boundaries.

At minimum, implement coherent production versions of:

- stable ID/value-object utilities;
- coordinate/unit/transform contracts;
- Blueprint model and versioned serialization/deserialization;
- canonical JSON/hash behavior;
- component/state/semantic models;
- Stage DAG and dirty propagation;
- parameter metadata and provenance resolution;
- composable profile resolution;
- rule DSL model/evaluator;
- distribution model/evaluator;
- Generator protocol and registry;
- GenerationContext / GenerationPlan / PlannedComponent;
- PlanDiffService;
- ChangeSet / operations;
- transactions and rollback;
- command layer;
- internal Event Bus;
- Binding Registry;
- Reconciliation Service;
- cache/snapshot/recovery infrastructure;
- validation/diagnostic framework;
- migration framework;
- job/scheduler abstractions;
- Blender execution/adapters;
- persistence in Blender Text/manifest structures as contracted;
- lifecycle handlers for load/save/undo/redo/depsgraph;
- PropertyGroup runtime/UI proxies;
- add-on register/unregister lifecycle.

Keep Core Blender-independent.
Generators must not call `bpy` directly.

## Geometry Nodes

Implement the versioned Geometry Nodes interface-contract system:

- stable contract keys separate from localized display names and Blender socket identifiers;
- required/optional/advanced/internal/output categories as appropriate;
- registration-time validation;
- generator/contract/node-group version tracking;
- managed ownership tags;
- safe coexistence with unrelated user modifiers;
- migration/compatibility hooks;
- approved semantic attribute namespace and efficient ID mapping.

Do not rely on raw socket position/name alone as the persistent API.

## Asset system

Implement a usable Asset Registry/Resolver and user asset registration workflow.

Support the approved asset classes and metadata, including:

- asset ID/version/content hash;
- semantic type;
- source type;
- adapter transform rather than destructive source edits by default;
- anchors;
- connection ports;
- clearance volumes;
- compatibility metadata;
- LOD/proxy metadata;
- render-style/profile compatibility;
- deterministic resolver with hard constraints before soft scoring;
- EXACT binding mode;
- update/version handling.

Implement the user asset registration/validation wizard flow at a usable level:
source selection -> asset type -> semantic -> transform validation -> anchor editor -> optional ports -> clearance -> compatibility -> LOD -> validation -> registration.

Implement deterministic/cached thumbnail generation architecture and the approved thumbnail profiles where the Blender runtime permits it.
Do not alter the user's source object destructively unless explicitly requested by that user action.

## Data Packs / Plugin SDK

Implement the public extension surface promised by v0.7.

Data Packs:
- declarative assets/profiles/rules/distributions/material/GN/localization/help;
- no arbitrary Python execution;
- manifest/schema validation;
- deterministic resolution/priority/conflict behavior.

Code Plugins:
- public SDK registration lifecycle;
- generator/profile/rule/asset/validator/export adapter extension points as contracted;
- compatibility/capability checks;
- plugin namespace isolation;
- preservation of plugin extension data when the plugin is missing;
- safe missing-plugin fallback/freeze behavior;
- no promise of compatibility for private internal modules.

Implement contract-test infrastructure sufficient to validate external packs/plugins against their declared contracts.

## Export

Implement the export/preparation architecture rather than coupling export behavior directly to generators.
Support the approved Blender-native / FBX / GLB preparation path and the extension points intended for Unreal/Unity workflows where practical.
Preserve Blueprint/editability unless the user explicitly asks for a destructive/export-only derivative.

## Diagnostics & Observability — v0.7-D2

This is a foundation requirement, not a post-feature add-on.
The first vertical slice must already be instrumented.

Implement the approved D2 system, including:

- versioned Blender-independent `DiagnosticContext`, `TraceEvent`, `DiagnosticRecord`, `Incident`, `ExecutionReceipt`, journal and bundle contracts;
- Session -> Operation -> Job -> Span -> Transaction causal propagation;
- stable diagnostic codes separate from localized display text;
- preconditions/postconditions around important boundaries;
- compact Blueprint/Plan/ChangeSet/Transaction/Binding manifests;
- final reconciliation capable of detecting silent missing/duplicate/stale/partial realization;
- transaction journal with durable BEGIN/COMMIT/ROLLBACK boundary evidence;
- outcome accounting: SUCCESS / NO_CHANGE / DEGRADED / FAILED / CANCELLED / ROLLED_BACK / RECOVERED;
- root-cause incident grouping and consequence linking;
- diagnostic-storm aggregation with affected counts and bounded samples;
- bounded black-box recent-event buffer;
- fail-safe bounded runtime persistence outside Git and outside canonical Blueprint;
- Health Check;
- **Capture Problem Now** user-reported incident capture;
- Diagnostics Inspector with the approved status/actions;
- Copy Report and sanitized Diagnostic Bundle export;
- log-folder access when supported;
- previous-session incomplete-transaction detection where evidence survives;
- test-only fault injection for representative failure modes.

Observability must not modify canonical Blueprint hashes, deterministic plan results, stable IDs, random progression, ChangeSets, asset selection, or generated output.
Golden Blueprint hashes must remain unchanged by diagnostics.

Logging/persistence failure must normally degrade diagnostics rather than break otherwise valid generation.
Do not silently export `.blend` files, textures, source assets, unnecessary absolute paths, or arbitrary plugin-private payloads.

## Blender execution constraints

Actual Blender data mutation belongs on the Blender main-thread execution path.
Use modal/timer/main-thread queues where required for long work.
Pure copied-data calculations may be background work when safe.

Do not retain long-lived `bpy` ID objects as domain identity across load/undo/redo.
Rebuild bindings/references after lifecycle transitions as required by contract.

Depsgraph handlers should identify candidates/defer expensive verification rather than launching large generation operations directly.
Use mutation guards to avoid classifying add-on-owned writes as external edits.

## Testing and verification

Tests are a deliverable, not cleanup.

Keep and extend the existing checks rather than bypassing them.
At minimum ensure coverage for:

- Core models/value objects/ID validation;
- profile composition/provenance;
- Stage DAG/cycle detection/dirty propagation;
- rule/distribution evaluation;
- canonical hashing/determinism;
- GenerationPlan and diff behavior;
- transaction commit/rollback/cancel;
- binding/reconciliation/orphan/missing/duplicate behavior;
- external modification / override / detach;
- schema compatibility/migration;
- asset resolver/registration/version behavior;
- GN contract validation/migration;
- plugin/data-pack contracts;
- localization-critical paths;
- diagnostics causality/manifests/receipts/incidents;
- silent partial output detection;
- unexpected empty ChangeSet vs valid NO_CHANGE;
- diagnostic sink failure;
- diagnostic storm aggregation;
- interrupted transaction evidence/recovery detection;
- observer non-interference;
- Golden Apartment/House/Factory logical results.

Use fault injection for the diagnostic failure modes approved in D2.

Run throughout the build:

- `python tools/verify_repo.py`
- `python tools/verify_schemas.py`
- `python tools/verify_fixtures.py`
- `python -m unittest discover -s tests/unit -p "test_*.py"`

Before final completion run at least:

- `python tools/verify_repo.py --strict`;
- `python tools/verify_schemas.py`;
- `python tools/verify_fixtures.py --require-jsonschema` when the dependency is available or installable as a development-only dependency;
- all repository unit tests;
- all implemented Blender integration tests;
- Golden reference tests;
- relevant stress/performance checks;
- add-on registration/unregistration smoke tests.

If a usable Blender executable exists in the environment, discover it and run headless Blender integration tests.
Do not invent a Blender executable path.
If Blender is unavailable, build the integration tests/scripts anyway and clearly report which Blender-runtime checks were not executed.

## Implementation quality rules

Do not leave fake production implementations such as:

- empty `pass` bodies used as unfinished features;
- `NotImplementedError` in required paths;
- placeholder return objects pretending a feature succeeded;
- buttons/operators with no real backing behavior;
- disabled tests hiding required behavior;
- broad `except Exception: pass` patterns;
- hard-coded object-name identity;
- code paths that bypass transactions or diagnostics for convenience.

Small built-in asset libraries are acceptable if asset/provider extensibility is genuinely implemented.
Explicitly deferred features are acceptable only when the approved specification itself defers them.
Do not invent new deferrals just to shorten this pass.

The full Interior Generation System is explicitly deferred; preserve its required semantics/proxies but do not mislabel a full interior implementation as complete if it is not part of the approved scope.

## Subagent / reviewer use

You may use subagents/review agents, but the root agent owns integration and the final interfaces.

Prefer independent reviewers for:

- architecture boundaries;
- schema/contracts/migration;
- Blender API/lifecycle;
- diagnostics/observability;
- tests/failure paths;
- missing-feature audit.

Avoid having multiple agents invent competing versions of the same Core interface.
Resolve findings centrally and rerun integrated verification.

## Git checkpoint policy

Make coherent milestone commits during the implementation so later lower-capability models can repair from known checkpoints.
Use truthful commit messages.
Suggested boundaries are foundations, first vertical slice, major subsystem groups, diagnostics/user tooling, and final audit/repair; adapt if a better coherent split emerges.

Before each milestone commit, inspect the diff and run the relevant checks.
Push normal fast-forward commits to the current branch after coherent verified milestones.
Never force-push.

Keep `docs/exec-plans/active/v0.7_initial_implementation.md` synchronized with committed reality.

## Definition of complete

Do not declare this task complete until all of the following are true or explicitly classified with evidence:

1. the add-on has a real Blender register/unregister path and usable entry UI;
2. the v0.7 Core architecture exists as functioning code, not only interfaces;
3. the first vertical slice works through the real pipeline;
4. the approved Apartment reference workflow is implemented across its stages at the level described by the repository contracts;
5. House and Factory demonstrate that the Core is universal rather than apartment-specific;
6. assets, profile/rule/distribution systems, GN contracts, persistence, transactions, reconciliation, migration/validation and extension points work coherently;
7. v0.7-D2 diagnostics is integrated into the pipeline and can detect representative silent failures;
8. Korean/English user-facing localization architecture and core UI paths work;
9. tests and verification appropriate to every implemented subsystem are present;
10. strict repository checks pass;
11. the final coverage audit contains no unexplained `MISSING` item;
12. no required feature is represented only by a misleading stub;
13. accepted `DEFERRED-BY-SPEC` items are exactly that—approved deferrals, not convenience deferrals;
14. the active execution plan contains evidence of tests, decisions, remaining limitations and compatibility decisions.

## Final audit and report

At the end:

1. perform the independent review sequence from `ONE_SHOT_PROTOCOL.md` and `REVIEW_CHECKLIST.md`;
2. repair findings and rerun verification;
3. run a final architecture audit;
4. run a final planning/feature coverage audit;
5. classify every major subsystem/workstream as `IMPLEMENTED`, `SCAFFOLDED`, `DEFERRED-BY-SPEC`, or `MISSING`;
6. treat any unexplained `MISSING` as incomplete and continue working;
7. move the execution plan to `docs/exec-plans/completed/` only when the pass is genuinely complete;
8. record accepted non-blocking debt in `docs/exec-plans/tech-debt.md`;
9. make the final verified commit(s) and push normally to the current branch;
10. give the user a concise final report in Korean.

The final report must state:

- what was implemented;
- important architecture decisions made during implementation;
- commit(s)/HEAD;
- verification commands actually executed and their results;
- Blender-runtime tests actually executed vs not executed;
- any `DEFERRED-BY-SPEC` items;
- any remaining known debt/limitations;
- any true blocker if one remains.

Do not claim a test passed if it was not executed.
Do not claim full completion if required items remain scaffolded or missing.

## Start now

Begin by inspecting the repository and baseline checks, create the active execution plan, and then execute the one-shot implementation protocol through completion.
Do not ask for routine confirmation.
Do not stop after planning.
Do not stop after the first working slice.
Carry the authorized implementation as far as the repository contracts allow, repair your own regressions, and leave the repository in a verified, reviewable, recoverable state.
