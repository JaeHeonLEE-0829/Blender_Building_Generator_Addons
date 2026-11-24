import json,unittest,zipfile
from copy import deepcopy
from test_facilities import FLAT
import test_facility_surface as fixture
from building_creator.core.facility_surface import bind,resolve
from building_creator.core.road_lanes import edit,layout
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.assets.road_signs import defaults
from building_creator.application.commands.facilities import propose
from building_creator.generators.environment import EnvironmentGenerator

class FacilityRoadsideTests(unittest.TestCase):
 def source(self,rule='KR'):
  e,c,v,r,rid=fixture.road_fixture(0)
  def lanes(d):
   d['version']='1.22.0';road=d['roads'][rid];road['traffic']='RIGHT' if rule=='KR' else 'LEFT';edit(road,2,1,road['traffic'])
  return e.edited(lanes),c,v,r,rid
 def create(self,e,c,r,rid,rule='KR',travel='FORWARD',station=20.,inset=2.5):
  side='RIGHT' if rule=='KR' else 'LEFT'
  if travel=='REVERSE':side='LEFT' if side=='RIGHT' else 'RIGHT'
  b=bind(e.data,e.data['regions'][r],rid,e.data['roads'][rid]['segment_ids'][0],side=side,station=station,inset=inset,facing='OPPOSITE' if travel=='FORWARD' else 'ALONG',mode='ROADSIDE')
  return propose(e,c,r,'CREATE',kind='SIGN_SPEED',surface_binding=b,surface_triangles=FLAT,road_sign={**defaults(),'rule':rule,'travel':travel})
 def test_four_explicit_country_travel_combinations_keep_authority_and_existing_geometry(self):
  for rule in ('KR','JP'):
   e,c,v,r,rid=self.source(rule);raw=e.dumps();old=EnvironmentGenerator().generate(e)
   for travel in ('FORWARD','REVERSE'):
    q=self.create(e,c,r,rid,rule,travel);self.assertFalse(q['blocked'],q['report']['reasons']);d=q['environment'];f=q['report']['after'];self.assertEqual('1.48.0',d.data['version']);self.assertFalse(d.read_only);self.assertEqual('1.1.0',f['surface_binding']['version']);self.assertAlmostEqual(.03,f['position'][2]);self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),q['city'].dumps());self.assertEqual(e.data['roads'],d.data['roads']);self.assertEqual(e.data['sites'],d.data['sites']);self.assertEqual(e.data['grounds'],d.data['grounds']);self.assertEqual([-20.,4.5 if f['surface_binding']['side']=='LEFT' else -4.5],f['position'][:2])
    new=EnvironmentGenerator().generate(d)
    for cid,entry in old.by_id.items():self.assertEqual(entry.hash,new.by_id[cid].hash)
 def test_road_encroachment_end_distance_missing_or_changed_host_are_blocked(self):
  e,c,v,r,rid=self.source();raw=e.dumps()
  for station,inset in ((.1,2.5),(20.,.1)):
   q=self.create(e,c,r,rid,station=station,inset=inset);self.assertTrue(q['blocked']);self.assertEqual(raw,q['environment'].dumps())
  q=self.create(e,c,r,rid);self.assertFalse(q['blocked'],q['report']['reasons']);d=q['environment'];fid=q['report']['facility_id']
  for change in (lambda x:x['roads'][rid].update(width=4.2),lambda x:x['roads'][rid]['points'][0].__setitem__(2,.1)):
   with self.assertRaisesRegex(ValueError,rid):d.edited(change)
  with self.assertRaisesRegex(ValueError,'참조'):bind(e.data,e.data['regions'][r],rid+'missing',e.data['roads'][rid]['segment_ids'][0],side='RIGHT',station=20.,inset=2.5,facing='OPPOSITE',mode='ROADSIDE')
  conflict=self.create(d,c,r,rid);self.assertTrue(conflict['blocked']);self.assertIn(fid,str(conflict['report']['reasons']))
  opposite=self.create(e,c,r,rid,rule='JP');self.assertTrue(opposite['blocked']);self.assertIn('차로',str(opposite['report']['reasons']))
 def test_legacy_sidewalk_bytes_and_new_reader_capability_preserved(self):
  old={}
  with zipfile.ZipFile(r'C:\blender_background_generator_addon\dist\building_creator-0.8.307.zip') as z:exec(compile(z.read('building_creator/core/facility_surface.py').decode('utf8'),'immutable307surface','exec'),old)
  e,c,v,r,rid=fixture.road_fixture(4);args=(e.data,e.data['regions'][r],rid,e.data['roads'][rid]['segment_ids'][0]);kw={'side':'LEFT','station':20.,'inset':2.,'facing':'TOWARD_ROAD'};canonical=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'));self.assertEqual(canonical(old['bind'](*args,**kw)),canonical(bind(*args,**kw)))
  e,c,v,r,rid=self.source();d=self.create(e,c,r,rid)['environment'];reader={}
  with zipfile.ZipFile(r'C:\blender_background_generator_addon\dist\building_creator-0.8.307.zip') as z:exec(compile(z.read('building_creator/core/environment.py').decode('utf8'),'immutable307env','exec'),reader)
  past=reader['EnvironmentDocument'].loads(d.dumps());self.assertTrue(past.read_only);self.assertEqual(d.dumps(),past.dumps());low=d.to_dict();low['version']='1.47.0';current=EnvironmentDocument(low);self.assertTrue(current.read_only);self.assertEqual(low,current.to_dict())
 def test_opaque_rebind_delete_lock_and_import_keep_known_and_unknown_refs(self):
  from building_creator.application.commands.village import capture,merge
  e,c,v,r,rid=self.source();q=self.create(e,c,r,rid);d=q['environment'];fid=q['report']['facility_id'];d=d.edited(lambda x:x['facilities'][fid]['surface_binding'].update(opaque={'old_road_id':rid}));f=d.data['facilities'][fid]
  with self.assertRaisesRegex(ValueError,'미지'):bind(d.data,d.data['regions'][r],rid,d.data['roads'][rid]['segment_ids'][0],side='RIGHT',station=21.,inset=2.5,facing='OPPOSITE',mode='ROADSIDE',previous=f['surface_binding'])
  with self.assertRaisesRegex(ValueError,'미지'):propose(d,c,r,'REMOVE',facility_id=fid)
  locked=d.edited(lambda x:x['facilities'][fid].update(locked=True))
  with self.assertRaisesRegex(ValueError,'잠금'):propose(locked,c,r,'MOVE',facility_id=fid,surface_binding=f['surface_binding'],surface_triangles=FLAT)
  bundle=capture(d,c,v,{});new,_,_,owner=merge(EnvironmentDocument(),CityDocument(),bundle,[100.,0.,0.]);incoming=next(iter(new.data['facilities'].values()));resolve(new.data,incoming['surface_binding'],incoming);self.assertNotEqual(rid,incoming['surface_binding']['road_id']);self.assertEqual({'old_road_id':rid},incoming['surface_binding']['opaque']);self.assertEqual(f['asset_binding'],incoming['asset_binding'])
 def test_unsupported_curve_sidewalk_junction_or_polyline_are_explicit(self):
  e,c,v,r,rid=self.source();sid=e.data['roads'][rid]['segment_ids'][0]
  for kind in ('SIDEWALK','POLYLINE','JUNCTION'):
   data=deepcopy(e.data)
   if kind=='SIDEWALK':data['roads'][rid]['sidewalk']=2.
   elif kind=='POLYLINE':data['roads'][rid]['points'].append([45.,1.,0.])
   else:data['road_junctions']={'explicit':{'members':[{'road_id':rid}]}}
   with self.assertRaisesRegex(ValueError,'지원'):bind(data,data['regions'][r],rid,sid,side='RIGHT',station=20.,inset=2.5,facing='OPPOSITE',mode='ROADSIDE')

if __name__=='__main__':unittest.main()
