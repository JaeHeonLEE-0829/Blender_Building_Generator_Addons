"""Minimum actual-surface checks for applied-village transitions."""
from test_terrain_application import TerrainApplicationTests
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.terrain_application import proposal,relink_applied_proposal
import bpy


class TerrainTransitionNative(TerrainApplicationTests):
    def test_applied_village_can_explicitly_relink_to_another_surface(self):
        source,_,target,gid,merged,town,designs,vid=self.setup_application()
        desired,town,bindings,_=proposal(self.scene,merged,town,vid,target)
        self.import_commit(desired,town,designs,bindings)
        before_target=target.data.as_pointer();old=load_environment(self.scene);city=load_city(self.scene)
        new=self.source(x=100,z=0);new.rotation_euler.z=0;new.scale=(1,1,1);self.scene.view_layers[0].update()
        before=self.state();ids=inventory();proposed,town,bound,report=relink_applied_proposal(self.scene,old,city,vid,new)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual('RELINK',report['transition'])
        self.assertNotEqual(gid,report['new_ground_id']);self.assertEqual('LINK',proposed.data['villages'][vid]['ground_mode'])
        def fail(phase):
            if phase=='PRECOMMIT':raise RuntimeError('relink failure')
        with self.assertRaisesRegex(Exception,'relink failure'):self.publish({'environment':proposed,'city':town},external_bindings=bound,fault=fail)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(before_target,target.data.as_pointer())
        self.scene.bc_environment.ground=new
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='LINK',village_id=vid))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
        current=load_environment(self.scene);self.assertEqual('LINK',current.data['villages'][vid]['ground_mode']);self.assertNotIn('applications',current.data['grounds'][gid])
        self.assertTrue(all(abs(v.co.z+2)<1e-6 for v in target.data.vertices))

    def test_applied_village_can_reapply_with_explicit_blend(self):
        source,_,target,gid,merged,town,designs,vid=self.setup_application()
        desired,town,bindings,_=proposal(self.scene,merged,town,vid,target)
        self.import_commit(desired,town,designs,bindings)
        old=load_environment(self.scene);city=load_city(self.scene);before=self.state();ids=inventory()
        result,new_city,_,report=proposal(self.scene,old,city,vid,target,6.)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual('REAPPLY',report['transition'])
        source_gid=report['ground_pairs'][0][1]
        self.assertEqual(6.,result.data['grounds'][gid]['applications'][source_gid]['blend'])
        self.scene.bc_environment.ground=target;self.scene.bc_environment.terrain_blend=6.
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='TERRAIN',village_id=vid))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
        current=load_environment(self.scene);self.assertEqual(6.,current.data['grounds'][gid]['applications'][source_gid]['blend'])
        self.assertEqual(city.dumps(),load_city(self.scene).dumps())

