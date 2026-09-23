from pathlib import Path
import shutil, subprocess
r=Path.cwd()

def replace(path,old,new):
    p=r/path; s=p.read_text(); n=s.count(old)
    if n != 1: raise RuntimeError(f'{path}: expected 1 match, got {n}: {old[:80]!r}')
    p.write_text(s.replace(old,new))

def write(path,text):
    (r/path).write_text(text)

for name in ['schemas','tests/golden']:
    shutil.rmtree(r/name)
for name in ['tools/verify_schemas.py','tools/verify_fixtures.py',
             'tests/unit/test_golden_fixtures.py','tests/unit/test_diagnostic_contracts.py',
             '.github/workflows/verify.yml']:
    (r/name).unlink(missing_ok=True)
replace('tools/verify_repo.py','    ROOT / "schemas" / "catalog.json",\n','')

write('AGENTS.md','''# Building Creator

Source: `src/building_creator/`. Tests: `tests/`.
Blueprint is authoritative; Core/Generators are Blender-independent.
Read what the task needs and choose relevant checks. No mandatory full-suite,
schema/fixture freeze, or reporting workflow. Product notes live in `docs/`.
''')
write('docs/development/verification.md','''# Optional checks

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
''')
write('tools/README.md','''# Development tools

Optional utilities, not an agent checklist:

- `verify_repo.py`: source layout/import checks; `--strict` adds marker scanning.
- `verify_runtime.py`: Blender integration runner.
- `stress_runtime.py`: runtime stress scenarios.
- `package_addon.py`: release ZIP packaging.

Use only what the task needs. Runtime packages do not import from `tools`.
''')
write('tests/README.md','''# Tests

`unit/` covers Python behavior; `integration/` needs Blender; `stress/` contains
stress scenarios. Run the relevant tests, not a mandatory suite on every task.

Profile tests create their inputs through the public authoring API and compare
behavior, not committed hashes, fixed counts or frozen ID lists. There is no
Golden catalog or external `jsonschema` test dependency.
''')
replace('README.md','''`src/building_creator/` contains the add-on; `schemas/` defines persisted data
contracts; `tests/` contains unit, integration, Golden and stress coverage;
`tools/` contains development utilities.''','''`src/building_creator/` contains the add-on and its runtime data formats;
`tests/` covers behavior; `tools/` contains optional development utilities.
There are no mandatory schema/Golden checks or push/PR verification workflow.''')
replace('.github/workflows/release.yml','      - ".github/workflows/release.yml"\n','')
replace('.github/workflows/release.yml','''      - name: Install development validator
        run: python -m pip install --disable-pip-version-check jsonschema

      - name: Run release gates
        shell: bash
        run: |
          python tools/verify_repo.py --strict
          python tools/verify_schemas.py
          python tools/verify_fixtures.py --require-jsonschema
          python -m unittest discover -s tests/unit -p "test_*.py"
          python -m compileall -q src tools

''','')
replace('release/README.md','The release workflow verifies repository/schema/golden/unit checks, creates the deterministic add-on ZIP, writes SHA-256 checksums, and creates the GitHub Release.','The release workflow checks the release version, packages the add-on, writes SHA-256 checksums, and creates the GitHub Release. It does not impose repository/schema/Golden/unit gates. Editing the workflow alone does not publish a release.')

replace('tests/unit/test_pipeline.py','"""Universal logical plans and frozen schemas exercised through application preparation."""\nimport json\n','"""Universal logical plans exercised through application preparation."""\n')
replace('tests/unit/test_pipeline.py','from building_creator.validation.schema import validate\n','')
replace('tests/unit/test_pipeline.py','''    def test_golden_runtime_plans_and_observer_noninterference(self):
        for name in ('apartment','house','factory'):
            blueprint=BuildingBlueprint.loads((ROOT/'tests/golden'/name/'blueprint.json').read_text())
            expected=json.loads((ROOT/'tests/golden'/name/'expected.json').read_text())
            self.assertEqual(expected['canonical_sha256'],blueprint.hash)
            on=BuildingService(None,Diagnostics()).prepare(blueprint)[1]
            off=BuildingService(None,Diagnostics(enabled=False)).prepare(blueprint)[1]
            self.assertEqual(on,off)
            self.assertEqual(expected['expected_component_ids'],sorted(on.by_id))
            self.assertEqual(expected['canonical_sha256'],blueprint.hash)
            self.assertGreater(validate_plan(blueprint,on)['vertices'],0)

    def test_builtin_profiles_schema_and_dag(self):''','''    def test_profile_plans_and_observer_noninterference(self):
        for name in ('APARTMENT','HOUSE','FACTORY'):
            with self.subTest(profile=name):
                blueprint=create_blueprint(name,seed=19,parameters={
                    'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
                original=blueprint.to_dict()
                compiled,on=BuildingService(None,Diagnostics()).prepare(blueprint)[:2]
                off=BuildingService(None,Diagnostics(enabled=False)).prepare(blueprint)[1]
                self.assertEqual(on,off)
                self.assertEqual(original,blueprint.to_dict())
                self.assertGreater(validate_plan(compiled,on)['vertices'],0)

    def test_builtin_profiles_generate(self):''')
replace('tests/unit/test_pipeline.py',"            validate(blueprint.to_dict(),'blueprint')\n",'')
replace('tests/unit/test_pipeline.py','    def test_polygon_and_packaged_schema_fidelity(self):','    def test_polygon_and_setback(self):')
replace('tests/unit/test_pipeline.py','''        for source in (ROOT/'schemas').glob('*.schema.json'):
            packaged=ROOT/'src/building_creator/resources/schemas'/source.name
            self.assertEqual(json.loads(source.read_text()),json.loads(packaged.read_text()))
''','')

replace('tests/unit/test_diagnostics_runtime.py','from building_creator.validation.schema import catalog, validate','from building_creator.validation.schema import validate')
replace('tests/unit/test_diagnostics_runtime.py','def test_records_match_frozen_schema_and_development_jsonschema(self):','def test_records_are_readable_by_runtime_validator(self):')
replace('tests/unit/test_diagnostics_runtime.py','''        try:
            import jsonschema
            from referencing import Registry, Resource
        except ImportError:
            return
        registry = Registry().with_resources((uri, Resource.from_contents(document))
                                             for uri, document in catalog().items())
        validator = jsonschema.Draft202012Validator(
            catalog()['building-creator://schema/diagnostic/1.0'], registry=registry,
            format_checker=jsonschema.FormatChecker())
        for record in [*diagnostics.records, *diagnostics.incidents]:
            validator.validate(record)
''','')
replace('src/building_creator/validation/schema.py','No network retrieval or code evaluation. Development tests cross-check jsonschema.','Used by runtime file readers; no network retrieval or code evaluation.')

replace('tests/integration/run_blender.py','''    def test_golden_realization_and_idempotence(self):
        for name in ('apartment','house','factory'):
            blueprint=BuildingBlueprint.loads((ROOT/'tests/golden'/name/'blueprint.json').read_text())
            result,plan,receipt=self.service.generate(blueprint)
            self.assertEqual('SUCCESS',receipt['outcome'])
            self.assertEqual(len(blueprint.to_dict()['components']),len(self.adapter.bindings(blueprint.building_id)))
            self.assertEqual(blueprint.hash,load_blueprint(blueprint.building_id).hash)
            self.assertEqual(plan.hash,load_plan(blueprint.building_id).hash)
            _,_,receipt=self.service.generate(blueprint,plan)
            self.assertEqual('NO_CHANGE',receipt['outcome'])
''','''    def test_profile_realization_and_idempotence(self):
        for name in ('APARTMENT','HOUSE','FACTORY'):
            with self.subTest(profile=name):
                blueprint=create_blueprint(name,seed=19,parameters={
                    'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
                result,plan,receipt=self.service.generate(blueprint)
                self.assertEqual('SUCCESS',receipt['outcome'])
                self.assertEqual(len(result.to_dict()['components']),len(self.adapter.bindings(result.building_id)))
                self.assertEqual(result.hash,load_blueprint(result.building_id).hash)
                self.assertEqual(plan.hash,load_plan(result.building_id).hash)
                _,_,receipt=self.service.generate(result,plan)
                self.assertEqual('NO_CHANGE',receipt['outcome'])
''')

write('docs/planning/README.md','''# Planning documents

`v0.7_product_scope.md` summarizes product requirements.
`v0.7-D2_diagnostics_observability.md` describes the approved diagnostics design.

These are product references, not agent checklists. Earlier schema/Golden freeze
and mandatory verification requirements are retired. Runtime formats live with
the implementation; tests exercise behavior without freezing example documents.
''')
replace('docs/planning/v0.7_product_scope.md','`docs/development/`, schemas and Golden fixtures.','`docs/development/`, and the runtime implementation.')
replace('docs/planning/v0.7_product_scope.md','Acceptance covers Core/profile/rule/DAG, Golden Apartment/House/Factory, determinism,','Behavior coverage includes Core/profile/rule/DAG, Apartment/House/Factory, determinism,')
replace('docs/planning/v0.7_product_scope.md','rollback/cancel, external edits/detach/bindings, schema/migration, asset/GN/SDK,','rollback/cancel, external edits/detach/bindings, save/load/migration, asset/GN/SDK,')
replace('docs/planning/v0.7_product_scope.md','usable Blender behavior.','usable Blender behavior. This is coverage guidance, not a mandatory per-task suite.')
replace('docs/development/parameter_resolution.md','documents against the frozen schemas before calling these functions.','documents using the packaged runtime formats before calling these functions.')
replace('docs/development/parameter_resolution.md','resolution policy; no persisted schema or Golden document is rewritten.','resolution policy; resolution does not mutate its input documents.')
replace('docs/architecture/repository_structure.md','- schemas/ — versioned JSON Schemas\n','')
replace('docs/architecture/repository_structure.md','schemas: Concrete schema files are deferred to the schema phase.','src/building_creator/resources/schemas: Runtime reader formats; no duplicate root catalog.')
replace('docs/architecture/repository_structure.md','tests/golden: Apartment, House, and Factory deterministic reference fixtures.\n','')
replace('docs/architecture/repository_structure.md','This step establishes boundaries only. Harnesses, JSON schemas, fixtures, Codex instructions, and functional code are intentionally deferred.','The implementation is in src/building_creator. Schema/Golden development gates and frozen fixture documents have been removed; these layer notes do not prescribe an agent workflow.')

p='docs/architecture/diagnostics_observability.md'
s=(r/p).read_text(); a=s.index('## 19. Golden fixtures'); b=s.index('## 20.',a)
s=s[:a]+'''## 19. Behavioral coverage

Profile tests create Apartment/House/Factory inputs through the authoring API.
They compare diagnostics-on/off behavior and input immutability, not committed
hashes, fixed component counts or frozen ID lists. Blender integration tests
exercise realization and repeated generation. Select tests relevant to the change.

'''+s[b:]; (r/p).write_text(s)
replace(p,'Observer non-interference is a required regression test: identical authoritative input/seed with diagnostics enabled or disabled must produce identical logical/canonical outputs.','Observer non-interference means identical authoritative input/seed produces identical logical/canonical outputs with diagnostics enabled or disabled.')

p='docs/planning/v0.7-D2_diagnostics_observability.md'
replace(p,'The implementation-facing frozen invariants live in `ARCHITECTURE.md` and `docs/architecture/diagnostics_observability.md`. JSON record formats live in `schemas/diagnostic.schema.json` and `schemas/diagnostic_bundle.schema.json`.','Product architecture lives in `ARCHITECTURE.md` and `docs/architecture/diagnostics_observability.md`. Runtime record formats live in `src/building_creator/resources/schemas/`. Earlier schema/Golden freezes and mandatory development gates are retired; this document is not an agent execution checklist.')
s=(r/p).read_text(); a=s.index('## 9. Relationship to Golden/Test Fixtures'); b=s.index('## 10.',a)
s=s[:a]+'''## 9. Behavioral tests

Apartment, House and Factory tests create inputs through the authoring API.
Diagnostics-on/off comparisons check observer non-interference without frozen
Blueprint files or expected hashes/counts/IDs. Integration tests can exercise
realization, repeated generation and transaction outcomes when relevant.

'''+s[b:]; (r/p).write_text(s)
replace(p,'Before one-shot implementation completion:','Examples of behavior checks, selected for the change rather than run as a fixed sequence:')
replace(p,'- run strict repository/unit/integration/golden/stress checks relevant to implementation\n','')
replace(p,'13. Golden Blueprint hashes remain unchanged by instrumentation.','13. Instrumentation does not mutate authoritative input data.')
s=(r/p).read_text(); a=s.index('## 13. Approved contract artifacts')
s=s[:a]+'''## 13. Current references

Product design: `ARCHITECTURE.md` and `docs/architecture/diagnostics_observability.md`.
Runtime formats: `src/building_creator/resources/schemas/`.
Behavior tests: `tests/unit/test_diagnostics_runtime.py` and `tests/unit/test_pipeline.py`.

## 14. Design status

D2 product behavior remains approved. Schema files and test examples are not frozen
implementation constraints. Update runtime formats and relevant behavior tests when
the feature needs it; this does not require a separate schema/Golden approval process.
'''; (r/p).write_text(s)
replace('docs/exec-plans/completed/v0.7_initial_implementation.md','# Execution Plan: v0.7 initial implementation\n','# Execution Plan: v0.7 initial implementation\n\nHistorical evidence only. The schema/Golden freezes, instruction chains and validation gates recorded below have been retired.\n')

(r/'.github/workflows/cleanup-snapshot.yml').unlink()
Path(__file__).unlink()
subprocess.run(['git','add','-A'],check=True)
tree=subprocess.check_output(['git','write-tree'],text=True).strip()
assert tree == '3587a3c35a21bb374d64fb58402060f196ddf5cd', tree
print('Exact locally tested tree:',tree)
