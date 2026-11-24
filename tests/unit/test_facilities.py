from copy import deepcopy
import unittest
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.application.commands.village import group_existing,capture,merge
from building_creator.application.commands.facilities import propose
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.facilities import areas
from building_creator.core.values import new_id

FLAT=[[[-50,-50,0],[50,-50,0],[50,50,0]],[[-50,-50,0],[50,50,0],[-50,50,0]]]
def fixture():
    e=hillside(size=100,road=False);gid=next(iter(e.data['grounds']));e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][gid].update(slope=[0,0],amplitude=0)))
    e,c,v=group_existing(e,CityDocument(),'Living fixture',pivot=[0,0,0]);return e,c,v,next(iter(e.data['regions']))

class FacilityTests(unittest.TestCase):
 def test_different_ground_ids_do_not_hide_physical_facility_overlap(self):
    e,c,v,r=fixture();other_ground=new_id('gnd');other_region=new_id('region');ground=e.data['regions'][r]['ground_id']
    def add_layer(d):
      d['grounds'][other_ground]=deepcopy(d['grounds'][ground]);d['regions'][other_region]=deepcopy(d['regions'][r]);d['regions'][other_region]['ground_id']=other_ground
    e=e.edited(add_layer);q=propose(e,c,r,'CREATE',position=[20,30],surface_triangles=FLAT);e=q['environment'];fid=q['report']['facility_id']
    collision=propose(e,c,other_region,'CREATE',position=[20,30],surface_triangles=FLAT);self.assertTrue(collision['blocked']);self.assertIn(fid,str(collision['report']['reasons']));self.assertEqual(e.dumps(),collision['environment'].dumps())
    raised=e.edited(lambda d:d['grounds'][other_ground]['origin'].__setitem__(2,4));high=[[[x,y,z+4] for x,y,z in t] for t in FLAT]
    clear=propose(raised,c,other_region,'CREATE',position=[20,30],surface_triangles=high);self.assertFalse(clear['blocked'],clear['report']['reasons'])
 def test_real_facilities_and_no_existing_geometry_changes(self):
    e,c,v,r=fixture();old=EnvironmentGenerator().generate(e);old_raw=e.dumps();ids=[]
    for i,kind in enumerate(('VENDING_DRINK','VENDING_CUP','BENCH','BIN')):
      q=propose(e,c,r,'CREATE',kind=kind,position=[-20+i*10,30],surface_triangles=FLAT);ids.append(q['report']['facility_id']);e=q['environment'];self.assertEqual(c.dumps(),q['city'].dumps())
    new=EnvironmentGenerator().generate(e);self.assertEqual(4,len([x for x in new.components if x.component['semantic'].startswith('facility:')]))
    for cid,entry in old.by_id.items():self.assertEqual(entry.payload['geometry'],new.by_id[cid].payload['geometry'])
    self.assertNotEqual(old_raw,e.dumps());self.assertEqual(ids,list(e.data['facilities']));self.assertEqual(e.dumps(),EnvironmentDocument.loads(e.dumps()).dumps())
 def test_move_keeps_identity_unknown_data_and_delete_guards(self):
    e,c,v,r=fixture();q=propose(e,c,r,'CREATE',position=[20,30],surface_triangles=FLAT);e=q['environment'];fid=q['report']['facility_id'];e=e.edited(lambda d:d['facilities'][fid].update(future_payload={'unchanged':[1,2]}))
    q=propose(e,c,r,'MOVE',facility_id=fid,position=[20.3,30.1],yaw=.2,surface_triangles=FLAT);self.assertEqual(fid,q['report']['after']['facility_id']);self.assertEqual(e.data['facilities'][fid]['future_payload'],q['report']['after']['future_payload']);e=q['environment']
    with self.assertRaisesRegex(ValueError,'미지'):propose(e,c,r,'REMOVE',facility_id=fid)
    locked=e.edited(lambda d:d['facilities'][fid].update(locked=True))
    with self.assertRaises(ValueError):propose(locked,c,r,'MOVE',facility_id=fid,position=[21,30],surface_triangles=FLAT)
 def test_bounds_overlap_support_and_unknown_schema_block(self):
    e,c,v,r=fixture();q=propose(e,c,r,'CREATE',position=[20,30],surface_triangles=FLAT);e=q['environment']
    for position,reason in [([20,29],'겹칩니다'),([49.9,30],'범위 밖')]:
      blocked=propose(e,c,r,'CREATE',kind='BIN',position=position,surface_triangles=FLAT);self.assertTrue(blocked['blocked']);self.assertIn(reason,' '.join(blocked['report']['reasons']));self.assertEqual(e.dumps(),blocked['environment'].dumps())
    sloped=[[[p[0],p[1],p[0]*.1] for p in t] for t in FLAT]
    blocked=propose(e,c,r,'CREATE',position=[-20,30],surface_triangles=sloped);self.assertTrue(blocked['blocked']);self.assertIn('2cm',' '.join(blocked['report']['reasons']));self.assertEqual(e.dumps(),blocked['environment'].dumps())
    d=e.to_dict();next(iter(d['facilities'].values()))['facility_schema_version']='99.0.0';unknown=EnvironmentDocument(d);self.assertTrue(unknown.read_only);self.assertEqual(d,unknown.to_dict())
 def test_existing_village_imports_fork_instance_not_asset_or_unknown_identity(self):
    e,c,v,r=fixture();q=propose(e,c,r,'CREATE',position=[20,30],surface_triangles=FLAT);e=q['environment'];fid=q['report']['facility_id'];original=e.data['facilities'][fid]['asset_binding'];e=e.edited(lambda d:d['facilities'][fid]['extensions'].update({'future':{'source_id':fid}}));bundle=capture(e,c,v,{})
    a,ac,bps,va=merge(EnvironmentDocument(),CityDocument(),bundle,[0,0,0]);b,bc,bps,vb=merge(a,ac,bundle,[200,0,0]);facilities=list(b.data['facilities'].values());self.assertEqual(2,len(facilities));self.assertNotEqual(facilities[0]['facility_id'],facilities[1]['facility_id'])
    for value in facilities:self.assertEqual(original,value['asset_binding']);self.assertEqual({'source_id':fid},value['extensions']['future'])

 def test_unknown_asset_version_remains_exact_and_read_only(self):
    e,c,v,r=fixture();q=propose(e,c,r,'CREATE',position=[20,30],surface_triangles=FLAT);d=q['environment'].to_dict();next(iter(d['facilities'].values()))['asset_binding']['asset_version']='99.0.0';unknown=EnvironmentDocument(d);self.assertTrue(unknown.read_only);self.assertEqual(d,unknown.to_dict())
