"""Existing VillagePreset authority used by the empty-building environment view."""
from pathlib import Path
from unittest.mock import patch
import bpy,unittest,tempfile,hashlib,json
from building_creator.blender import preset_browser_index as index,thumbnail_jobs as jobs,runtime
from building_creator.blender.persistence import villages
from building_creator.blender.village_runtime import inventory
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
class EnvironmentProviderNative(unittest.TestCase):
    def test_environment_builtin_and_saved_empty_bundle_use_existing_atomic_import(self):
        old=bpy.context.window.scene;before=inventory();sc=bpy.data.scenes.new('Private environment provider');bpy.context.window.scene=sc;sc.cursor.location=(400,0,0)
        try:
            root=Path(tempfile.mkdtemp(prefix='owned-environment-library-',dir=tempfile.gettempdir()))
            builtin=Path(villages.__file__).parents[2]/'resources/environments/residential-environment.bcvillage.json';original=builtin.read_bytes();preset,_=villages.read(builtin);villages.write(root/'saved-environment.bcvillage.json',preset)
            from building_creator.application.commands.village import capture
            from test_village import VillageTests
            case=VillageTests();case.setUp();e,c,owner=case.group();with_building=villages.write(root/'building-must-not-be-in-ENV.bcvillage.json',capture(e,c,owner,{case.bp.building_id:case.bp}))
            with patch.object(villages,'directory',return_value=root),patch.object(jobs,'village'):
                lib=index.get_library('ENVIRONMENT',sc);lib.poll();self.assertEqual(2,len(lib.items));self.assertTrue(all(v['type']=='ENVIRONMENT' for v in lib.items.values()));item=next(v for v in lib.items.values() if v['key'].startswith('builtin:'));ids=inventory();index.activate(lib,item,bpy.context)
            from building_creator.operators.village import _drafts
            self.assertIsNone(load_environment(sc));self.assertEqual(ids,inventory());draft=_drafts[sc.as_pointer()];planned=[draft['result'][0].dumps(),draft['result'][1].dumps()]
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(planned,[load_environment(sc).dumps(),load_city(sc).dumps()]);self.assertFalse(load_city(sc).data['placements']);self.assertTrue(load_environment(sc).data['vegetation']);self.assertTrue(load_environment(sc).data['roads']);self.assertIsNone(sc.world)
            _,binding=villages.read(with_building)
            with self.assertRaisesRegex(ValueError,'마을'):index.activate(lib,{'path':str(with_building),'hash':binding['sha256'],'missing':[]},bpy.context)
            self.assertEqual(original,builtin.read_bytes())
        finally:
            from building_creator.operators.environment import cancel_all
            from building_creator.operators.village import cancel_all as cancel_village
            cancel_village();cancel_all();jobs.cancel_all();index.shutdown();bpy.context.window.scene=old
            added=[v for kind,known in before.items() for v in getattr(bpy.data,kind) if v.as_pointer() not in known]
            if added:bpy.data.batch_remove(added)
            runtime.lifecycle()
