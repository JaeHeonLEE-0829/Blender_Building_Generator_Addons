import unittest,json,zipfile
from copy import deepcopy
import test_industrial_service_document as fixture
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.industrial_service import records,record,KEY
from building_creator.core.industrial_clearance import KEY as USE
from building_creator.core.yards import patches
from building_creator.application.commands.yards import propose

class IndustrialServiceReverseDocumentTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  base=fixture.IndustrialServiceDocumentTests;base.setUpClass()
  for name in ('env','city','plan','pid','yid','sid','surface'):setattr(cls,name,getattr(base,name))
  cls.settings={**base.settings,'version':'1.1.0','loading_motion':'REVERSE','loading_side':'RIGHT'}
 configured=fixture.IndustrialServiceDocumentTests.configured
 def test_reverse_known_schema_old_reader_and_opaque_records_preserved(self):
  raw=self.env.dumps();q=self.configured();d=q['environment'];self.assertEqual('1.47.0',d.data['version']);self.assertFalse(d.read_only);self.assertEqual(raw,self.env.dumps());self.assertEqual(self.env.data['sites'],d.data['sites']);self.assertEqual(self.env.data['roads'],d.data['roads']);self.assertEqual(self.city.dumps(),q['city'].dumps());v=next(records(d.data))[3];self.assertEqual('REVERSE',v['loading_motion'])
  old={}
  with zipfile.ZipFile(r'D:\blender_background_generator_addon\dist\building_creator-0.8.305.zip') as z:exec(compile(z.read('building_creator/core/environment.py').decode('utf8'),'immutable305reader','exec'),old)
  reader=old['EnvironmentDocument'].loads(d.dumps());self.assertTrue(reader.read_only);self.assertEqual(d.dumps(),reader.dumps())
  value=d.to_dict();value['version']='1.46.0';text=json.dumps(value);reader=EnvironmentDocument.loads(text);self.assertTrue(reader.read_only);self.assertEqual(value,reader.to_dict());self.assertEqual(value,json.loads(reader.dumps())) # Model dumps is canonical; loading never writes the scene raw string.
  def opaque(data):
   y=next(y for y in patches(data['parcels'][self.pid]['yard']) if y['yard_id']==self.yid);record(y['extensions'][USE])['vendor']={'keep':[1,2]}
  opaque_doc=d.edited(opaque)
  with self.assertRaisesRegex(ValueError,'미지'):propose(opaque_doc,self.city,self.pid,'CLEAR_LINK',yard_id=self.yid)
  with self.assertRaisesRegex(ValueError,'구형'):propose(d,self.city,self.pid,'LINK_SERVICE',yard_id=self.yid,service_connection=fixture.IndustrialServiceDocumentTests.settings,surface_triangles=self.surface)
 def test_reverse_actual_float32_fixed_floor_coverage_grade_and_foundation(self):
  fixture.IndustrialServiceDocumentTests.test_real_captured_sample_fixed_floor_join_has_continuous_support_and_eight_percent_grade(self)
 def test_legacy_motion_named_opaque_field_is_never_adopted_or_deleted(self):
  legacy=propose(self.env,self.city,self.pid,'LINK_SERVICE',yard_id=self.yid,service_connection=fixture.IndustrialServiceDocumentTests.settings,surface_triangles=self.surface)['environment']
  def opaque(data):
   y=next(y for y in patches(data['parcels'][self.pid]['yard']) if y['yard_id']==self.yid);record(y['extensions'][USE])['loading_motion']={'unknown':[1,2]}
  d=legacy.edited(opaque);raw=d.dumps()
  with self.assertRaisesRegex(ValueError,'미지 loading_motion'):propose(d,self.city,self.pid,'LINK_SERVICE',yard_id=self.yid,service_connection=self.settings,surface_triangles=self.surface)
  with self.assertRaisesRegex(ValueError,'미지'):propose(d,self.city,self.pid,'CLEAR_LINK',yard_id=self.yid)
  self.assertEqual(raw,d.dumps())

if __name__=='__main__':unittest.main()
