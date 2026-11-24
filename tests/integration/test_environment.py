"""Run in a separate Blender process, never the user's open scene."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'src'))
import bpy
from building_creator.generators.environment import hillside, EnvironmentGenerator
from building_creator.application.commands.environment import height_stroke
from building_creator.blender.adapters.environment import EnvironmentAdapter, load_environment, load_environment_plan
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.scene = bpy.data.scenes.new('Environment integration')
        bpy.context.window.scene = self.scene
        self.document = hillside(size=32)
        self.gid = next(iter(self.document.data['grounds']))
        self.adapter = EnvironmentAdapter(self.scene)
        self.service = EnvironmentService(self.adapter, Diagnostics())

    def execute(self, previous=None, desired=None, old_plan=None, cancelled=lambda:False):
        steps = self.service.execute_steps(previous, desired or self.document, old_plan, cancelled=cancelled)
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value

    def test_realization_persistence_and_scatter_batch(self):
        plan = self.execute()
        self.assertEqual(self.document.hash, load_environment(self.scene).hash)
        self.assertEqual(plan.hash, load_environment_plan(self.scene).hash)
        self.assertLess(len(self.scene.objects), 20)
        self.assertTrue(any(o.modifiers for o in self.scene.objects))
        from building_creator.validation.reconciliation import reconcile
        self.assertEqual([], reconcile(plan, self.adapter.bindings(self.document.building_id)))

    def test_noop_restore_keeps_documents_meshes_and_unknown_properties(self):
        from building_creator.core.contracts.generation import ChangeSet
        plan=self.execute();self.adapter.configure_changes(ChangeSet(self.document.building_id,plan.hash,plan.hash,()))
        self.scene['future_unknown']={'values':[1,2,3]}
        snapshot=self.adapter.snapshot(self.document.building_id)
        self.adapter.restore(snapshot,None)
        self.assertEqual(0,self.adapter.restore_work['mesh_writes'])
        self.assertEqual(0,self.adapter.restore_work['document_writes'])
        self.assertEqual(self.adapter.signature(snapshot),self.adapter.snapshot_signature(self.document.building_id))

    def test_exact_document_equality_hash_reuse_does_not_hide_later_edits(self):
        from building_creator.core.contracts.generation import ChangeSet
        plan=self.execute();self.adapter.configure_changes(ChangeSet(self.document.building_id,plan.hash,plan.hash,()))
        snapshot=self.adapter.snapshot(self.document.building_id)
        original=self.scene['bc_environment_plan'];self.scene['bc_environment_plan']=original+' '
        self.assertNotEqual(self.adapter.signature(snapshot),self.adapter.snapshot_signature(self.document.building_id))
        self.scene['bc_environment_plan']=original;self.adapter.restore(snapshot,None)

    def test_snapshot_allocates_no_ids_and_freezes_nested_properties(self):
        from building_creator.blender.village_runtime import inventory
        self.execute();obj=next(iter(self.scene.objects))
        obj['future_unknown']={'values':[1,2,3]}
        before=inventory();mesh=obj.data
        snapshot=self.adapter.snapshot(self.document.building_id)
        self.assertEqual(before,inventory(),'Snapshot must not dirty the graph with backup Object IDs')
        obj['future_unknown']['values'][0]=99
        obj['uncommitted']=True;obj.location.x+=2
        self.adapter.restore(snapshot,None)
        self.assertEqual([1,2,3],list(obj['future_unknown']['values']))
        self.assertNotIn('uncommitted',obj)
        self.assertEqual(mesh,obj.data)
        self.assertEqual(before,inventory())
        self.assertEqual(self.adapter.signature(snapshot),self.adapter.snapshot_signature(self.document.building_id))

    def test_new_cards_are_lit_without_editing_legacy_materials(self):
        from building_creator.blender.adapters.execution import material_fingerprint
        legacy=self.adapter.material('leaf_card','ANIME',version=3)
        before=material_fingerprint(legacy)
        current=self.adapter.material('leaf_card','ANIME',version=4)
        self.assertIsNot(legacy,current)
        self.assertEqual(before,material_fingerprint(legacy))
        self.assertTrue(any(n.type=='EMISSION' for n in legacy.node_tree.nodes))
        self.assertFalse(any(n.type=='EMISSION' for n in current.node_tree.nodes))
        self.assertTrue(any(n.type=='BSDF_DIFFUSE' for n in current.node_tree.nodes))
        self.assertEqual(current,self.adapter.material('leaf_card','ANIME',version=4))

    def test_plan_storage_reopen_legacy_and_future(self):
        import json
        from building_creator.blender.adapters.environment import _plan_cache,PLAN
        plan=self.execute();raw=self.scene[PLAN]
        self.assertEqual(2,json.loads(raw)['plan_storage'])
        _plan_cache.clear();self.assertEqual(plan.hash,load_environment_plan(self.scene).hash)
        old=json.loads(raw);old.pop('plan_storage');self.scene[PLAN]=json.dumps(old)
        _plan_cache.clear();self.assertEqual(plan.hash,load_environment_plan(self.scene).hash)
        old['plan_storage']=999;self.scene[PLAN]=json.dumps(old)
        with self.assertRaisesRegex(ValueError,'read-only'):load_environment_plan(self.scene)

    def test_cancel_after_mutation_restores_original_scene(self):
        self.execute()
        before = EnvironmentAdapter(self.scene).snapshot_signature(self.document.building_id)
        changed = height_stroke(self.document, self.gid, (8,8), 6, 2)
        adapter = EnvironmentAdapter(self.scene)
        self.service = EnvironmentService(adapter, Diagnostics())
        with self.assertRaises(TransactionFailure) as exc:
            self.execute(self.document, changed, load_environment_plan(self.scene), lambda:len(adapter.touched)>0)
        self.assertEqual('CANCELLED', exc.exception.receipt['outcome'])
        self.assertEqual(before, EnvironmentAdapter(self.scene).snapshot_signature(self.document.building_id))

    def test_external_edit_is_not_overwritten(self):
        plan = self.execute()
        obj = next(o for o in self.scene.objects if o.name.startswith('terrain:'))
        obj.data.vertices[0].co.z += 3
        before = EnvironmentAdapter(self.scene).snapshot_signature(self.document.building_id)
        with self.assertRaises(TransactionFailure):
            self.execute(self.document, height_stroke(self.document, self.gid, (0,0), 30, 1), plan)
        self.assertEqual(before, EnvironmentAdapter(self.scene).snapshot_signature(self.document.building_id))

    def test_direct_terrain_shader_edit_is_not_overwritten(self):
        plan=self.execute()
        obj=next(o for o in self.scene.objects if o.name.startswith('terrain:') and
                 any(v.co.x>0 and v.co.y>0 for v in o.data.vertices))
        material=obj.data.materials[0]
        shader=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        shader.inputs['Roughness'].default_value=.123
        with self.assertRaises(TransactionFailure):
            self.execute(self.document,height_stroke(self.document,self.gid,(8,8),6,1),plan)
        self.assertAlmostEqual(.123,shader.inputs['Roughness'].default_value)
        self.assertEqual(self.document.hash,load_environment(self.scene).hash)

    def test_scoped_evidence_invalidates_on_mesh_update(self):
        from building_creator.blender import environment_observations as observations
        from types import SimpleNamespace
        self.execute();observations.clear();self.adapter.bindings(self.document.building_id)
        obj=next(o for o in self.scene.objects if o.name.startswith('terrain:'))
        self.assertTrue(observations.trusted(self.document.building_id,obj))
        obj.data.vertices[0].co.z+=3;obj.data.update()
        observations.updates(SimpleNamespace(updates=[SimpleNamespace(id=obj.data)]))
        self.assertFalse(observations.trusted(self.document.building_id,obj))
        # Even an untouched ID is read again after dependency invalidation.
        self.adapter.changed_ids=set()
        steps=self.adapter.bindings_steps(self.document.building_id)
        while True:
            try:next(steps)
            except StopIteration as done:bindings=done.value;break
        row=next(b for b in bindings if b['component_id']==obj['bc_environment_component'])
        self.assertNotEqual(row['actual_hash'],row['realized_hash'])

    def test_external_ground_keeps_mesh_materials_transform_and_collection(self):
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.values import new_id
        mesh=bpy.data.meshes.new('User ground')
        mesh.from_pydata([(-20,-20,0),(20,-20,0),(20,20,0),(-20,20,0)],[],[(0,1,2,3)])
        obj=bpy.data.objects.new('User ground',mesh);self.scene.collection.objects.link(obj)
        obj.location.z=2
        self.scene.view_layers[0].update()
        gid,reference=new_id('gnd'),new_id('groundref')
        doc=EnvironmentDocument().edited(lambda d:d['grounds'].__setitem__(gid,
            {'kind':'EXTERNAL','object_id':reference,'bounds':[-20,-20,20,20]}))
        self.adapter.external_bindings[reference]=obj
        self.execute(desired=doc)
        self.assertEqual(mesh,obj.data)
        self.assertEqual(2,obj.location.z)
        self.assertEqual([self.scene.collection],list(obj.users_collection))
        self.assertFalse(obj.get('bc_environment_id'))
        self.assertEqual(obj,self.scene['bc_external_grounds'][reference])
        self.assertEqual(1,len(self.scene.objects))

    def test_explicit_surface_hole_is_reported_without_creating_a_floor(self):
        from building_creator.blender.ground import decide
        mesh=bpy.data.meshes.new('Ground with courtyard')
        vertices=[(x,y,0) for x,y in ((-20,-20),(20,-20),(20,20),(-20,20),(-4,-4),(4,-4),(4,4),(-4,4))]
        mesh.from_pydata(vertices,[],[(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
        mesh.update()
        obj=bpy.data.objects.new('Ground with courtyard',mesh);self.scene.collection.objects.link(obj)
        self.scene.view_layers[0].update()
        before=len(self.scene.objects)
        decision,_=decide(self.scene,[(-10,-10),(10,-10),(10,10),(-10,10)],obj)
        self.assertEqual('OUTSIDE',decision['action'])
        self.assertTrue(decision['coverage']['missing'])
        self.assertEqual(before,len(self.scene.objects))

    def test_two_existing_surfaces_require_choice_and_explicit_one_has_priority(self):
        from building_creator.blender.ground import decide
        objects=[]
        for z in (0,3):
            mesh=bpy.data.meshes.new('Ground')
            mesh.from_pydata([(-20,-20,z),(20,-20,z),(20,20,z),(-20,20,z)],[],[(0,1,2,3)]);mesh.update()
            obj=bpy.data.objects.new('Ground',mesh);self.scene.collection.objects.link(obj);objects.append(obj)
        self.scene.view_layers[0].update()
        polygon=[(-10,-10),(10,-10),(10,10),(-10,10)]
        decision,_=decide(self.scene,polygon)
        self.assertEqual('CONNECT',decision['action']);self.assertEqual(2,len(decision['candidates']))
        decision,_=decide(self.scene,polygon,objects[1])
        self.assertEqual('USE',decision['action']);self.assertTrue(decision['coverage']['covered'])


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EnvironmentTests))
    if not result.wasSuccessful():
        raise SystemExit(1)
