"""Blender --background --factory-startup --python this_file."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.scene_clear import SceneClearAdapter,targets
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.property_groups.settings import synchronize
from building_creator.application.commands.scene_clear import clear_plans
from building_creator.application.services.transaction import BuildingTransaction,TransactionFailure
from building_creator.core.values import new_id
from building_creator.core.city import CityDocument,placement
from building_creator.operators.city_jobs import commit_city
from building_creator.blender.adapters.city import load_city,source_collection
from building_creator.profiles.authoring import create_blueprint

class ClearLandscapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):building_creator.register()
    @classmethod
    def tearDownClass(cls):building_creator.unregister()

    def setUp(self):
        self.scene=bpy.data.scenes.new('Reset test')
        bpy.context.window.scene=self.scene
        with runtime.MutationGuard():
            self.bp,self.plan,_=runtime.service(self.scene).generate(create_blueprint('HOUSE',parameters={
                'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
        synchronize(self.scene.bc_settings,self.bp)

    def transaction(self,adapter,cancelled=lambda:False):
        owner=new_id('bldg');doc,old,new,changes=clear_plans(owner,adapter.members)
        with runtime.MutationGuard():
            return BuildingTransaction(adapter,runtime.diagnostics()).execute(doc,old,new,changes,
                runtime.diagnostics().operation(owner),cancelled=cancelled)

    def test_reset_is_scene_local_and_preserves_user_and_detached_data(self):
        scene=self.scene
        ordinary=bpy.data.objects.new('User object',None);scene.collection.objects.link(ordinary)
        detached=next(iter(scene.objects));detached['bc_detached']=True
        other=bpy.data.scenes.new('Other scene')
        shared=next(o for o in scene.objects if o!=ordinary and o!=detached)
        other.collection.objects.link(shared)
        blueprint_hash=self.bp.hash;count=len(targets(scene))
        self.assertGreater(count,0)
        self.transaction(SceneClearAdapter(scene))
        self.assertEqual({ordinary,detached},set(scene.objects))
        self.assertIn(shared.name,other.objects)
        self.assertEqual(blueprint_hash,load_blueprint(self.bp.building_id).hash)
        self.assertEqual('',scene.bc_settings.building_id)

    def test_failure_restores_objects_settings_and_links(self):
        class Failing(SceneClearAdapter):
            def persist(self,*args):
                super().persist(*args)
                raise RuntimeError('injected reset persist failure')
        self.scene.bc_settings.width=27
        adapter=Failing(self.scene);before=adapter.snapshot_signature('')
        with self.assertRaises(TransactionFailure) as failure:self.transaction(adapter)
        self.assertTrue(failure.exception.receipt['rollback']['succeeded'])
        self.assertEqual(before,adapter.snapshot_signature(''))
        self.assertEqual(27,self.scene.bc_settings.width)

    def test_cancellation_rolls_back_partial_unlink(self):
        class Counting(SceneClearAdapter):
            count=0
            def apply(self,*args):
                super().apply(*args);self.count+=1
        adapter=Counting(self.scene);before=adapter.snapshot_signature('')
        with self.assertRaises(TransactionFailure) as failure:self.transaction(adapter,lambda:adapter.count>=3)
        self.assertEqual('CANCELLED',failure.exception.receipt['outcome'])
        self.assertEqual(before,adapter.snapshot_signature(''))

    def test_clear_undo_redo_and_save_reopen(self):
        import tempfile
        bpy.context.preferences.edit.use_global_undo=True
        scene_name=self.scene.name;bid=self.bp.building_id
        ordinary=bpy.data.objects.new('User undo sentinel',None)
        self.scene.collection.objects.link(ordinary)
        expected={o.get('bc_component_id') for o in targets(self.scene)}
        bpy.ops.ed.undo_push(message='Before scene reset')
        self.transaction(SceneClearAdapter(self.scene))
        self.assertFalse(targets(self.scene))
        bpy.ops.ed.undo_push(message='After scene reset')
        self.assertEqual({'FINISHED'},bpy.ops.ed.undo())
        self.scene=bpy.data.scenes[scene_name]
        self.assertEqual(expected,{o.get('bc_component_id') for o in targets(self.scene)})
        self.assertEqual(bid,self.scene.bc_settings.building_id)
        self.assertFalse(runtime.service(self.scene).health(load_blueprint(bid),load_plan(bid)))
        self.assertEqual({'FINISHED'},bpy.ops.ed.redo())
        self.scene=bpy.data.scenes[scene_name]
        self.assertFalse(targets(self.scene))
        self.assertEqual('',self.scene.bc_settings.building_id)
        self.assertTrue(runtime.retained_without_realization(bid))
        self.assertEqual(['User undo sentinel'],[o.name for o in self.scene.objects])
        with tempfile.TemporaryDirectory() as folder:
            path=str(Path(folder)/'reset.blend')
            bpy.ops.wm.save_as_mainfile(filepath=path)
            bpy.ops.wm.open_mainfile(filepath=path)
            self.scene=bpy.data.scenes[scene_name]
            self.assertFalse(targets(self.scene))
            self.assertEqual(['User undo sentinel'],[o.name for o in self.scene.objects])
            self.assertTrue(runtime.retained_without_realization(bid))
            with runtime.MutationGuard():
                runtime.service(self.scene).generate(load_blueprint(bid))
            self.assertFalse(runtime.retained_without_realization(bid))

    def test_shared_collection_cannot_be_mutated_by_scene_reset(self):
        shared=bpy.data.collections.new('Shared collection')
        self.scene.collection.children.link(shared)
        other=bpy.data.scenes.new('Shared collection owner');other.collection.children.link(shared)
        shared.objects.link(next(iter(self.scene.objects)))
        with self.assertRaisesRegex(ValueError,'single-user'):SceneClearAdapter(self.scene)

    def test_city_reset_preserves_shared_source_and_unknown_city_extensions(self):
        did=self.bp.building_id;p=placement(did)
        city=CityDocument().edited(lambda d:(d['designs'].update({did:{'design_id':did,'name':'House'}}),
            d['placements'].update({p['placement_id']:p}),d['extensions'].update({'future.data':{'x':7}})))
        commit_city(self.scene,None,city)
        collection=source_collection(did);members=set(collection.objects)
        other=bpy.data.scenes.new('Other city')
        second=CityDocument().edited(lambda d:(d['designs'].update(city.data['designs']),d['placements'].update(city.data['placements'])))
        commit_city(other,None,second)
        self.transaction(SceneClearAdapter(self.scene))
        self.assertFalse(list(self.scene.objects))
        self.assertEqual({},load_city(self.scene).data['placements'])
        self.assertEqual({'future.data':{'x':7}},load_city(self.scene).data['extensions'])
        self.assertEqual(members,set(collection.objects))
        self.assertEqual(second.hash,load_city(other).hash)

    def test_tokyo_plant_controls_realize_and_reload_settings(self):
        with runtime.MutationGuard():
            bp,plan,_=runtime.service(self.scene).generate(create_blueprint(parameters={
                'building.style':'TOKYO_SHOWA','building.archetype':'L','vegetation.count':5,
                'vegetation.style':'URBAN','vegetation.kind':'TREE','vegetation.tree_height':1.5,
                'vegetation.planters':False,'vegetation.side':'FRONT'}))
        synchronize(self.scene.bc_settings,bp)
        plants=[o for o in self.scene.objects if o.get('bc_building_id')==bp.building_id and o.get('bc_semantic')=='VEGETATION.TREE']
        self.assertTrue(plants)
        self.assertEqual(1.5,self.scene.bc_settings.vegetation_tree_height)
        self.assertFalse(self.scene.bc_settings.vegetation_planters)
        self.assertFalse(runtime.service(self.scene).health(bp,plan))

    def test_reset_releases_plot_occupancy_and_preserves_environment_geometry(self):
        from building_creator.generators.environment import hillside,EnvironmentGenerator
        from building_creator.application.commands.environment import connect_placement
        from building_creator.application.services.environment import EnvironmentService
        from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
        did=self.bp.building_id;p=placement(did,(0,14,1))
        city=CityDocument().edited(lambda d:(d['designs'].update({did:{'design_id':did,'name':'House'}}),
            d['placements'].update({p['placement_id']:p})))
        env=hillside(size=64);gid=next(iter(env.data['grounds']))
        env,city=connect_placement(env,city,p['placement_id'],{'width':10,'depth':8},gid)
        with runtime.MutationGuard():
            for _ in EnvironmentService(EnvironmentAdapter(self.scene),runtime.diagnostics()).execute_steps(None,env):pass
        commit_city(self.scene,None,city)
        original={o.as_pointer():o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_id')}
        self.transaction(SceneClearAdapter(self.scene))
        after=load_environment(self.scene)
        self.assertEqual(set(env.data['sites']),set(after.data['sites']))
        self.assertTrue(all(s['placement_id'] is None for s in after.data['sites'].values()))
        self.assertEqual(original,{o.as_pointer():o.data.as_pointer() for o in self.scene.objects if o.get('bc_environment_id')})
        self.assertEqual(EnvironmentGenerator().generate(after).hash,load_environment_plan(self.scene).hash)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ClearLandscapeTests))
    if not result.wasSuccessful():raise SystemExit(1)
