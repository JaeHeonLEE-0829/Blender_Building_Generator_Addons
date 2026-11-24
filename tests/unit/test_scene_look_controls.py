from copy import deepcopy
import unittest
from building_creator.core.scene_look import SceneLookDocument

class SceneLookControls(unittest.TestCase):
    def test_actual_035_reader_keeps_11_readonly_and_10_plans_identical(self):
        from pathlib import Path
        import zipfile
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.35.zip'
        if not archive.exists():self.skipTest('Actual0.8.35 release archive not available')
        with zipfile.ZipFile(archive) as z:source=z.read('building_creator/core/scene_look.py')
        scope={'__name__':'actual_035_scene_look_reader'};exec(compile(source,'actual0.8.35ZIP/scene_look.py','exec'),scope);legacy=scope['SceneLookDocument'];raw=SceneLookDocument().dumps();old=legacy.loads(raw);self.assertTrue(old.read_only);self.assertEqual(raw,old.dumps())
        with self.assertRaises(ValueError):old.plan()
        before=legacy();before.data['extensions']={'future':{'opaque':[1,2]}};current=SceneLookDocument.loads(before.dumps());self.assertEqual(before.dumps(),current.dumps());self.assertEqual(before.plan(),current.plan())
    def test_old_read_raw_and_plan_unchanged_and_explicit_upgrade(self):
        old=SceneLookDocument().data;old['version']='1.0.0';del old['lighting']['sun_enabled'];del old['lighting']['hdri_source'];old['extensions']={'future':{'list':[1,{'x':'keep'}]}};old['lighting']['future']={'retain':True};d=SceneLookDocument(old);before=d.dumps();a=d.plan();self.assertEqual(old,d.data);self.assertEqual(before,SceneLookDocument.loads(before).dumps());changed=d.controls({'strength':.7});self.assertEqual('1.1.0',changed.data['version']);self.assertEqual(old['extensions'],changed.data['extensions']);self.assertEqual(old['lighting']['future'],changed.data['lighting']['future']);self.assertEqual(before,d.dumps());self.assertEqual(set(a.by_id),set(changed.plan().by_id))
    def test_independent_world_sun_changes_and_disable_preserve_ids(self):
        d=SceneLookDocument();p=d.plan();world=next(x for x in p.components if x.geometry_value('kind')=='LOOK_WORLD');sun=next(x for x in p.components if x.geometry_value('kind')=='LOOK_SUN');sky=d.controls({'rotation':.7,'strength':.8});self.assertEqual(sun.hash,sky.plan().by_id[sun.component_id].hash);light=d.controls({'sun_energy':4.,'sun_rotation':[.1,.2,.3]});self.assertEqual(world.hash,light.plan().by_id[world.component_id].hash);off=d.controls({'sun_enabled':False});self.assertNotIn(sun.component_id,off.plan().by_id);self.assertEqual(set(p.by_id),set(off.controls({'sun_enabled':True}).plan().by_id))
    def test_bound_hdri_required_and_no_path_guessing(self):
        d=SceneLookDocument()
        for binding in (None,{}, {'sha256':'x'*64,'size':10},{'sha256':'a'*64,'size':0}):
            with self.subTest(binding=binding),self.assertRaises(ValueError):d.controls({'hdri':'chosen.exr','hdri_source':binding})
        hdr=d.controls({'hdri':'chosen.exr','hdri_source':{'sha256':'a'*64,'size':10,'future':'keep'}});self.assertEqual('keep',hdr.data['lighting']['hdri_source']['future']);self.assertEqual('',hdr.preset('NIGHT').data['lighting']['hdri']);self.assertEqual(4.,hdr.controls({'sun_energy':4.}).data['lighting']['sun_energy'])
    def test_nonfinite_bool_invalid_sun_rejected_future_readonly_exact(self):
        for key,v in [('rotation',float('nan')),('sun_energy',float('inf')),('strength',True),('sun_enabled','yes')]:
            with self.subTest(key=key),self.assertRaises(ValueError):SceneLookDocument().controls({key:v})
        data=SceneLookDocument().data;data['version']='99.0.0';data['unknown']={'raw':'retain'};d=SceneLookDocument(data);self.assertTrue(d.read_only);self.assertEqual(data,d.data)
        with self.assertRaises(ValueError):d.controls({'strength':1})
    def test_observation_does_not_change_authority_or_plans(self):
        d=SceneLookDocument();raw=d.dumps();p=d.plan();self.assertEqual(raw,d.dumps());self.assertEqual(p,d.plan());self.assertEqual(raw,SceneLookDocument.loads(raw).dumps())
