"""Minimum native validation for deleting an applied village."""
from test_terrain_application import TerrainApplicationTests
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.terrain_application import proposal
from building_creator.application.commands.village import remove
import bpy


class TerrainDeleteNative(TerrainApplicationTests):
    def test_explicit_delete_previews_and_restores_target_transactionally(self):
        source,_,target,gid,merged,town,designs,vid=self.setup_application()
        desired,town,bindings,_=proposal(self.scene,merged,town,vid,target)
        self.import_commit(desired,town,designs,bindings)
        old=load_environment(self.scene);city=load_city(self.scene);before=self.state();ids=inventory();pointer=target.data.as_pointer()
        app=next(iter(old.data['grounds'][gid]['applications'].values()));linked=old.data['grounds'][app['source_ground_id']]
        current={'ground':linked.get('template'),'sites':[s for s in old.data['sites'].values() if s['ground_id']==app['source_ground_id']],'roads':[r for r in old.data['roads'].values() if r['ground_id']==app['source_ground_id']],'strokes':linked.get('source_strokes',[])}
        for key in current:
            if current[key]!=app['source'][key]:print('SOURCE_MISMATCH',key,repr(app['source'][key])[:3000],repr(current[key])[:3000],flush=True)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True))
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        result,new_city,_=remove(old,city,vid,True)
        def fail(phase):
            if phase=='PRECOMMIT':raise RuntimeError('delete failure')
        with self.assertRaisesRegex(Exception,'delete failure'):self.publish({'environment':result,'city':new_city},fault=fail)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(pointer,target.data.as_pointer())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
        current=load_environment(self.scene);self.assertNotIn(vid,current.data['villages']);self.assertNotIn('applications',current.data['grounds'][gid])
        self.assertTrue(all(abs(v.co.z+2)<1e-6 for v in target.data.vertices))

