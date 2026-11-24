"""Factory-startup regressions for undo, missing bindings and transaction recovery."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import bpy
import building_creator
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint, load_plan
from building_creator.blender.geometry_nodes.contracts import ensure_modifier
from building_creator.core.values import stable_id
from building_creator.profiles.authoring import create_blueprint


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        runtime._diagnostics = Diagnostics()
        building_creator.register()
        bpy.context.preferences.edit.use_global_undo = True

    def tearDown(self):
        building_creator.unregister()
        for obj in list(bpy.data.objects):
            if obj.get('bc_building_id'):
                bpy.data.objects.remove(obj, do_unlink=True)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id'):
                bpy.data.texts.remove(text)

    def build(self):
        blueprint = create_blueprint('HOUSE', parameters={
            'building.floor_count': 1, 'facade.bays': 1, 'vegetation.count': 0,
            'balcony.enabled': False})
        with runtime.MutationGuard():
            result = runtime.service().generate(blueprint)
        bpy.context.scene.bc_settings.building_id = blueprint.building_id
        return result

    def test_undo_redo_rebinds_canonical_blueprint_and_scene(self):
        bpy.ops.ed.undo_push(message='Before building')
        blueprint, plan, _ = self.build()
        bid = blueprint.building_id
        before_hash, before_plan = blueprint.hash, plan.hash
        bpy.ops.ed.undo_push(message='Building generated')
        edited = blueprint.edited(lambda d: d['parameters'].update({'lighting.energy': 137}))
        with runtime.MutationGuard():
            changed, changed_plan, _ = runtime.service().generate(edited, plan)
        self.assertNotEqual(before_hash, changed.hash)
        after_hash, after_plan = changed.hash, changed_plan.hash
        bpy.ops.ed.undo_push(message='Lighting changed')
        runtime._pending.clear()
        self.assertEqual({'FINISHED'}, bpy.ops.ed.undo())
        self.assertIn(bid, runtime._pending, 'Actual undo handler must queue reconciliation')
        self.assertEqual(before_hash, load_blueprint(bid).hash)
        self.assertEqual(before_plan, load_plan(bid).hash)
        self.assertEqual([], runtime.service().health(load_blueprint(bid), load_plan(bid)))
        runtime.inspect_pending()
        self.assertNotIn(bid, runtime._pending)
        self.assertEqual({'FINISHED'}, bpy.ops.ed.redo())
        self.assertIn(bid, runtime._pending, 'Actual redo handler must queue reconciliation')
        self.assertEqual(after_hash, load_blueprint(bid).hash)
        self.assertEqual(after_plan, load_plan(bid).hash)
        self.assertEqual([], runtime.service().health(load_blueprint(bid), load_plan(bid)))

    def test_lifecycle_detects_all_bindings_missing_without_selection(self):
        blueprint, plan, _ = self.build()
        bid = blueprint.building_id
        for obj in list(bpy.context.scene.objects):
            if obj.get('bc_building_id') == bid:
                bpy.data.objects.remove(obj, do_unlink=True)
        bpy.context.scene.bc_settings.building_id = ''
        runtime._pending.clear()
        runtime.lifecycle()
        self.assertIn(bid, runtime._pending, 'Persisted Blueprint must recover the candidate ID')
        seen = []
        diag=runtime.diagnostics();original=diag.report
        def observe(code,context,**kwargs):
            seen.append((code,context.component_id))
            return original(code,context,**kwargs)
        diag.report=observe
        try:
            for _ in range(2000):
                runtime.inspect_pending()
                if not runtime._pending and not runtime._pending_cities and runtime._inspection is None:break
            else:self.fail('Deferred checks did not drain')
        finally:
            diag.report=original
        self.assertEqual(set(plan.by_id), {issue[1] for issue in seen if issue[0] == 'BC.BINDING.MISSING'})
        self.assertEqual(blueprint.hash, load_blueprint(bid).hash)
        self.assertFalse(runtime.service().adapter.bindings(bid), 'Observation must not silently recreate objects')

    def test_partial_apply_removes_new_managed_modifier_and_rigidbody(self):
        blueprint, plan, _ = self.build()
        service = runtime.service()
        adapter = service.adapter
        bid = blueprint.building_id
        before = adapter.snapshot_signature(bid)
        collection_ids = {c.as_pointer() for c in bpy.data.collections}
        original = adapter.apply
        injected = []
        def fail_after_apply(change, context):
            original(change, context)
            obj = next(o for o in adapter.objects(bid) if o['bc_component_id'] == change.component_id)
            if obj.type != 'MESH':
                return
            ensure_modifier(obj, stable_id('component', bid, 'recovery-test-secondary'))
            with bpy.context.temp_override(object=obj, active_object=obj,
                                           selected_objects=[obj], selected_editable_objects=[obj]):
                bpy.ops.rigidbody.object_add()
            obj.rigid_body.mass = 27
            injected.append(change.component_id)
            raise RuntimeError('Injected failure after managed modifier and rigid-body creation')
        adapter.apply = fail_after_apply
        edited = blueprint.edited(lambda d: d['parameters'].update({'aging.strength': .45}))
        with runtime.MutationGuard(), self.assertRaises(TransactionFailure) as failure:
            service.generate(edited, plan)
        self.assertEqual(1, len(injected), 'The test must reach real Blender mutation')
        self.assertEqual('ROLLED_BACK', failure.exception.receipt['outcome'])
        self.assertEqual(before, adapter.snapshot_signature(bid))
        self.assertIsNone(bpy.context.scene.rigidbody_world)
        self.assertEqual(collection_ids, {c.as_pointer() for c in bpy.data.collections})
        self.assertEqual([], service.health(blueprint, plan))

    def test_deferred_observation_is_interrupted_at_lifecycle_boundary(self):
        bp,plan,_=self.build();bid=bp.building_id
        runtime.lifecycle()
        with patch.object(runtime,'service',side_effect=AssertionError('Health must not snapshot generation assets')):
            runtime.inspect_pending()
            self.assertIsNotNone(runtime._inspection)
            runtime.before_load()
            self.assertIsNone(runtime._inspection)
            runtime.lifecycle()
            for _ in range(2000):
                runtime.inspect_pending()
                if runtime._inspection is None and not runtime._pending:break
            else:self.fail('Observation requeued its own depsgraph updates')
        self.assertEqual(bp.hash,load_blueprint(bid).hash)
        self.assertEqual(plan.hash,load_plan(bid).hash)


if __name__ == '__main__':
    suite = (unittest.defaultTestLoader.loadTestsFromName(sys.argv[-1], sys.modules[__name__])
             if '--' in sys.argv else unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
