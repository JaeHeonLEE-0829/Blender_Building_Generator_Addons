"""Real shader bindings, cancellation, and frame-bounded observation caches."""
from pathlib import Path
import sys,unittest,json
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
import bpy
from building_creator.profiles.authoring import create_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.appearance import prepare_values
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import BuildingTransaction,TransactionFailure
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,object_facts,load_blueprint,load_plan
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import digest

class AppearanceTests(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.data.scenes.new('Material regression');bpy.context.window.scene=self.scene
        self.adapter=BlenderExecutionAdapter(self.scene);self.diag=Diagnostics()
        self.bp,self.plan,_=BuildingService(self.adapter,self.diag).generate(create_blueprint('HOUSE',parameters={
            'building.style':'TOKYO_SHOWA','building.floor_count':1,'vegetation.count':0}))

    def test_color_refresh_preserves_unaffected_meshes_and_reconciles(self):
        target,plan,changes=prepare_values(self.bp,self.plan,{'material.color':[.82,.23,.17,1]})
        untouched={c.component_id for c in changes.changes if self.adapter._color_metadata_only(c.before.payload,c.after.payload)}
        objects={o['bc_component_id']:o for o in self.scene.objects}
        pointers={cid:objects[cid].data.as_pointer() for cid in untouched}
        all_meshes={cid:o.data for cid,o in objects.items() if o.type=='MESH'}
        bindings={cid:[s.material for s in o.material_slots] for cid,o in objects.items() if o.type=='MESH'}
        orphan=bpy.data.meshes.new('Unrelated retained orphan');orphan['bc_owned']=True
        BuildingTransaction(self.adapter,self.diag).execute(target,self.plan,plan,changes,self.diag.operation(self.bp.building_id))
        self.assertTrue(untouched)
        self.assertEqual(pointers,{cid:objects[cid].data.as_pointer() for cid in untouched})
        self.assertEqual(all_meshes,{cid:objects[cid].data for cid in all_meshes})
        self.assertTrue(any(bindings[cid]!=[s.material for s in objects[cid].material_slots] for cid in all_meshes))
        self.assertEqual([],reconcile(plan,self.adapter.bindings(self.bp.building_id)))
        self.assertEqual(target.hash,load_blueprint(target.building_id).hash)
        self.assertIsNotNone(bpy.data.meshes.get(orphan.name))

    def test_cancel_restores_materials_metadata_and_resources(self):
        target,plan,changes=prepare_values(self.bp,self.plan,{'material.color':[.82,.23,.17,1]})
        before=self.adapter.snapshot_signature(self.bp.building_id)
        meshes=set(bpy.data.meshes);applied=[];original=self.adapter.apply
        def apply(change,context):original(change,context);applied.append(change)
        self.adapter.apply=apply
        with self.assertRaises(TransactionFailure) as exc:
            BuildingTransaction(self.adapter,self.diag).execute(target,self.plan,plan,changes,self.diag.operation(self.bp.building_id),
                cancelled=lambda:len(applied)>=8)
        self.assertTrue(exc.exception.receipt['rollback']['succeeded'])
        self.assertEqual(before,self.adapter.snapshot_signature(self.bp.building_id))
        self.assertEqual(meshes,set(bpy.data.meshes))

    def test_geometry_edit_after_object_material_binding_uses_new_plan(self):
        target,plan,changes=prepare_values(self.bp,self.plan,{'material.color':[.82,.23,.17,1]})
        BuildingTransaction(self.adapter,self.diag).execute(target,self.plan,plan,changes,self.diag.operation(self.bp.building_id))
        self.assertTrue(any(s.link=='OBJECT' for o in self.adapter.objects(self.bp.building_id) for s in o.material_slots))
        desired=target.edited(lambda d:d['parameters'].update({'site.width':18,'material.color':[.2,.4,.6,1]}))
        generated,new_plan,_=BuildingService(self.adapter,self.diag).generate(desired,plan)
        self.assertEqual([],reconcile(new_plan,self.adapter.bindings(self.bp.building_id)))
        wall=next(o for o in self.adapter.objects(self.bp.building_id) if
                  'wall' in new_plan.by_id[o['bc_component_id']].payload['geometry'].get('materials',[]))
        geometry=new_plan.by_id[wall['bc_component_id']].payload['geometry']
        slot=wall.material_slots[geometry['materials'].index('wall')]
        expected=self.adapter.material('wall',geometry['appearance'])
        self.assertEqual(expected,slot.material)
        self.assertEqual('DATA',slot.link)

    def test_persisted_overlay_and_plan_reload_without_process_cache(self):
        from building_creator.blender.adapters.execution import _saved_documents,text_for
        from building_creator.core.contracts.generation import PlannedComponent
        target,plan,changes=prepare_values(self.bp,self.plan,{'material.color':[.82,.23,.17,1]})
        BuildingTransaction(self.adapter,self.diag).execute(target,self.plan,plan,changes,self.diag.operation(self.bp.building_id))
        overlay=text_for(self.bp.building_id,'binding_overlay');self.assertIsNotNone(overlay)
        saved=json.loads(overlay.as_string());saved['extensions']={'opaque':[1,2]}
        cid=next(iter(saved['components']));saved['components'][cid]['extension']='kept'
        overlay.from_string(json.dumps(saved))
        _saved_documents.clear();fresh=load_plan(self.bp.building_id)
        self.assertEqual(plan.hash,fresh.hash);self.assertEqual(plan.components,fresh.components)
        adapter=BlenderExecutionAdapter(self.scene)
        self.assertEqual([],reconcile(fresh,adapter.bindings(self.bp.building_id)))
        target2,plan2,changes2=prepare_values(target,fresh,{'material.color':[.4,.5,.6,1]})
        BuildingTransaction(adapter,self.diag).execute(target2,fresh,plan2,changes2,self.diag.operation(target.building_id))
        saved2=json.loads(overlay.as_string());self.assertEqual(saved['extensions'],saved2['extensions'])
        self.assertEqual('kept',saved2['components'][cid]['extension'])
        # Archived storage 1 remains readable, with the same canonical plan hash.
        text=text_for(self.bp.building_id,'plan')
        text.from_string(json.dumps({'input_hash':plan2.input_hash,'components':[
            {'component_id':c.component_id,'payload_json':c.payload_json} for c in plan2.components]}))
        _saved_documents.clear();self.assertEqual(plan2.hash,load_plan(self.bp.building_id).hash)
        saved2['version']=999;overlay.from_string(json.dumps(saved2))
        with self.assertRaisesRegex(ValueError,'read-only'):BlenderExecutionAdapter(self.scene).bindings(self.bp.building_id)

    def test_overlay_does_not_hide_duplicate_component_identity(self):
        target,plan,changes=prepare_values(self.bp,self.plan,{'material.color':[.82,.23,.17,1]})
        BuildingTransaction(self.adapter,self.diag).execute(target,self.plan,plan,changes,self.diag.operation(self.bp.building_id))
        obj=self.adapter.objects(self.bp.building_id)[0];copy=obj.copy();self.scene.collection.objects.link(copy)
        self.assertTrue(reconcile(plan,BlenderExecutionAdapter(self.scene).bindings(self.bp.building_id)))

    def test_shared_material_observation_cache_expires_at_yield(self):
        objects=self.adapter.objects(self.bp.building_id)
        a,b=objects[:2]
        mat=bpy.data.materials.new('Shared mutable material');mat.use_nodes=True
        for obj in (a,b):obj.data=obj.data.copy();obj.data.materials.clear();obj.data.materials.append(mat)
        cache={}
        self.assertEqual(object_facts(a),object_facts(a,materials=cache))
        self.assertEqual(object_facts(b),object_facts(b,materials=cache))
        steps=self.adapter.bindings_steps(self.bp.building_id,time_budget=-1)
        next(steps);next(steps) # Initial evaluation then first object's facts.
        mat.diffuse_color=(.1,.2,.3,1)
        while True:
            try:next(steps)
            except StopIteration as done:bindings=done.value;break
        actual=next(v for v in bindings if v['component_id']==b['bc_component_id'])
        from building_creator.blender.observation import fingerprint
        self.assertEqual(fingerprint(b),actual['actual_hash'])

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AppearanceTests))
    if not result.wasSuccessful():raise SystemExit(1)
