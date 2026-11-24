"""Actual native lifecycle/rollback checks; not interactive UI acceptance."""
from pathlib import Path
import unittest
import bpy

from building_creator.application.commands.village import transform,capture,merge,remove
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,roots,root_facts
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.blender.village_runtime import commit_steps,inventory
from building_creator.blender.bridge_runtime import contacts

SAMPLE=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\bridge-foundation-bundle\ui-final-222-verified\Bridges.blend')


def consume(iterator):
    while True:
        try:next(iterator)
        except StopIteration as done:return done.value


class BridgeVillageNative(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.open_mainfile(filepath=str(SAMPLE),load_ui=False)
        self.scene=bpy.data.scenes['BC Bridge UI test']
        for window in bpy.context.window_manager.windows:window.scene=self.scene
        self.env=load_environment(self.scene);self.city=load_city(self.scene);self.vid=next(iter(self.env.data['villages']))

    def raw(self):return tuple(self.scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))

    def test_decimal_rotated_move_native_mesh_reuse_and_post_mutation_cancel(self):
        before=self.raw();ids=inventory();objects={o.as_pointer():(o.matrix_world.copy(),o.data.as_pointer() if o.data else None) for o in self.scene.objects};root_before={o['bc_city_placement_id']:root_facts(o) for o in roots(self.scene)}
        moved=transform(self.env,self.vid,[125.125,40.375,5.3],.37)
        mutations=[]
        def changed():
            value=any(o.as_pointer() in objects and o.matrix_world!=objects[o.as_pointer()][0] for o in self.scene.objects)
            if value:mutations.append(True)
            return value
        from building_creator.application.services.transaction import TransactionFailure
        with self.assertRaises(TransactionFailure) as cancelled:consume(commit_steps(self.scene,self.env,moved,self.city,self.city,cancelled=changed))
        self.assertTrue(mutations);self.assertEqual('CANCELLED',cancelled.exception.receipt['outcome']);self.assertTrue(cancelled.exception.receipt['rollback']['succeeded'])
        self.assertEqual(before,self.raw());self.assertEqual(ids,inventory());self.assertEqual(root_before,{o['bc_city_placement_id']:root_facts(o) for o in roots(self.scene)})
        self.assertTrue(all(o.matrix_world==objects[o.as_pointer()][0] and (o.data.as_pointer() if o.data else None)==objects[o.as_pointer()][1] for o in self.scene.objects))
        plan=consume(commit_steps(self.scene,self.env,moved,self.city,self.city));contacts(self.scene,moved,plan)
        self.assertEqual(moved.dumps(),self.scene['bc_environment_document']);self.assertEqual(self.city.dumps(),self.scene['bc_city_document'])
        self.assertTrue(all(o.data.as_pointer()==objects[o.as_pointer()][1] for o in self.scene.objects if o.get('bc_environment_component')))
        from building_creator.core.frames import point
        for obj in roots(self.scene):
            placement=self.city.data['placements'][obj['bc_city_placement_id']];expected=point(moved.data['frames'][placement['frame_id']],placement['position'])
            self.assertLess((obj.matrix_world.translation-__import__('mathutils').Vector(expected)).length,.001)

    def test_independent_copy_source_failure_cleans_all_ids_then_preserves_originals_on_publish(self):
        blueprints={did:load_blueprint(did) for did in self.city.data['designs']};preset=capture(self.env,self.city,self.vid,blueprints);env,city,copies,vid=merge(self.env,self.city,preset,[150.125,0,2.5],.37)
        raw=self.raw();before=inventory();old_meshes={o['bc_environment_component']:o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_component')};originals={o['bc_city_placement_id']:root_facts(o) for o in roots(self.scene)}
        def fault(phase):
            if phase=='SOURCE':raise RuntimeError('injected bridge village source-stage failure')
        with self.assertRaisesRegex(RuntimeError,'injected'):consume(commit_steps(self.scene,self.env,env,self.city,city,copies,fault=fault))
        self.assertEqual(raw,self.raw());self.assertEqual(before,inventory())
        plan=consume(commit_steps(self.scene,self.env,env,self.city,city,copies));contacts(self.scene,env,plan)
        self.assertEqual(4,len(env.data['bridges']));self.assertEqual(6,len(roots(self.scene)));self.assertEqual(4,len(city.data['designs']))
        for obj in self.scene.objects:
            cid=obj.get('bc_environment_component')
            if cid in old_meshes:self.assertEqual(old_meshes[cid],obj.data.as_pointer())
        self.assertEqual(originals,{o['bc_city_placement_id']:root_facts(o) for o in roots(self.scene) if o['bc_city_placement_id'] in originals})
        self.assertEqual(env.dumps(),self.scene['bc_environment_document']);self.assertTrue(set(blueprints).isdisjoint(copies))

    def test_explicit_village_remove_removes_bridge_resources_through_existing_transaction(self):
        env,city,removed=remove(self.env,self.city,self.vid,remove_terrain=True);self.assertEqual(set(self.city.data['designs']),removed)
        consume(commit_steps(self.scene,self.env,env,self.city,city));self.assertEqual(env.dumps(),self.scene['bc_environment_document']);self.assertEqual(city.dumps(),self.scene['bc_city_document'])
        self.assertFalse(env.data.get('bridges'));self.assertFalse(roots(self.scene));self.assertFalse(EnvironmentAdapter(self.scene).objects(self.env.building_id));self.assertTrue(all(load_blueprint(did) is None for did in removed))
