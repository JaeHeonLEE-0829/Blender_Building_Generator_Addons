import unittest
from copy import deepcopy
from pathlib import Path
from parcel_movement_fixture import fixture
from building_creator.application.commands.yards import propose
from building_creator.core.yards import capture,token
from building_creator.core.values import digest
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.environment import EnvironmentGenerator
from test_parcel_movement import move

SUPPORT=[[[-40,-40,0],[40,-40,0],[40,40,0]],[[-40,-40,0],[40,40,0],[-40,40,0]]]
PATCH=[[-14,23],[-5,23],[-5,25],[-14,25]]
def create(e,c,p,points=PATCH):return propose(e,c,p,'CREATE',points=points,surface_triangles=SUPPORT)

class Yards(unittest.TestCase):
 def paired(self):
    from test_shared_fences import fixture as adjacent
    e,c,ids=adjacent();e=create(e,c,ids[0],[[-22,-8],[-18,-8],[-18,-4],[-22,-4]])['environment'];e=create(e,c,ids[1],[[-6,-8],[-2,-8],[-2,-4],[-6,-4]])['environment'];return e,c,ids
 def test_public_yard_and_point_ids_are_globally_unique(self):
    e,c,ids=self.paired()
    for field in ('yard_id','point_ids'):
      with self.subTest(field=field):
        d=e.to_dict();d['parcels'][ids[1]]['yard'][field]=deepcopy(d['parcels'][ids[0]]['yard'][field])
        with self.assertRaisesRegex(ValueError,'ID'):EnvironmentDocument(d)
 def test_refresh_cannot_silently_modify_unselected_neighbor_yard(self):
    from building_creator.core.yards import refresh
    e,c,ids=self.paired();d=e.to_dict();d['grounds'][d['parcels'][ids[0]]['ground_id']]['amplitude']+=.1;report={'parcel_id':ids[0]};raw=e.dumps()
    with self.assertRaisesRegex(ValueError,ids[1]):refresh(e.data,d,report)
    self.assertEqual(raw,e.dumps())
 def test_legacy_reconnected_access_terrain_index_roundtrip_and_upgrade(self):
    e,c,p,s,*_=fixture(False);d=e.to_dict();d['version']='1.13.0';d['sites'][s]['access_terrain_start']=1;old=EnvironmentDocument(d);self.assertEqual(old.dumps(),EnvironmentDocument.loads(old.dumps()).dumps());q=create(old,c,p);self.assertEqual(1,q['environment'].data['sites'][s]['access_terrain_start'])
    bad=deepcopy(d);bad['sites'][s]['access_terrain_start']=len(bad['sites'][s]['access']);
    with self.assertRaises(ValueError):EnvironmentDocument(bad)
 def test_real_paved_plan_is_single_parcel_owned_and_preserves_physical_environment(self):
    e,c,p,s,k,b=fixture();raw=e.dumps();before=EnvironmentGenerator().generate(e);q=create(e,c,p);d=q['environment'];y=d.data['parcels'][p]['yard'];after=EnvironmentGenerator().generate(d)
    self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),q['city'].dumps());self.assertEqual('1.14.0',d.data['version']);self.assertEqual(1,len([x for x in after.components if x.component['semantic']=='yard:'+y['yard_id']]))
    for entry in before.components:self.assertEqual(entry.payload,after.by_id[entry.component_id].payload)
    for key in ('grounds','sites','roads','vegetation','fences','strokes'):self.assertEqual(e.data[key],d.data[key])
    g=next(x.payload['geometry'] for x in after.components if x.component['semantic'].startswith('yard:'));self.assertTrue(g['faces']);self.assertAlmostEqual(.025,max(v[2] for v in g['vertices']));self.assertAlmostEqual(-.05,min(v[2] for v in g['vertices']))
    with self.assertRaisesRegex(ValueError,'중첩'):create(d,c,p)
    self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
 def test_point_edit_stable_ids_style_and_explicit_remove(self):
    e,c,p,*_=fixture();d=create(e,c,p)['environment'];y=deepcopy(d.data['parcels'][p]['yard']);q=propose(d,c,p,'ADD',index=0,position=[-10,23],surface_triangles=SUPPORT);a=q['environment'];self.assertEqual(y['yard_id'],q['report']['yard_id']);self.assertEqual(y['point_ids'],a.data['parcels'][p]['yard']['point_ids'][:1]+a.data['parcels'][p]['yard']['point_ids'][2:])
    a=propose(a,c,p,'MOVE',index=1,position=[-10,22.5],surface_triangles=SUPPORT)['environment'];a=propose(a,c,p,'DELETE',index=1,surface_triangles=SUPPORT)['environment'];self.assertEqual(y,a.data['parcels'][p]['yard'])
    a=propose(a,c,p,'STYLE',material='rock')['environment'];self.assertEqual(y['surface'],a.data['parcels'][p]['yard']['surface']);a=propose(a,c,p,'REMOVE')['environment'];self.assertNotIn('yard',a.data['parcels'][p])
 def test_scope_site_access_gate_invalid_shape_and_support_are_blocked_without_mutation(self):
    e,c,p,s,*_=fixture();raw=e.dumps()
    for poly in ([[[-30,23],[-21,23],[-21,25],[-30,25]]][0],e.data['sites'][s]['polygon'],[[-10,6],[-8,6],[-8,9],[-10,9]],[[-14,23],[-5,25],[-14,25],[-5,23]]):
      with self.assertRaises(ValueError):create(e,c,p,poly)
      self.assertEqual(raw,e.dumps())
    for support in ([],SUPPORT+SUPPORT,[[[-40,-40,0],[40,-40,0],[40,40,50]],[[-40,-40,0],[40,40,50],[-40,40,50]]]):
      with self.assertRaises(ValueError):capture(PATCH,support)
 def test_locks_unknowns_future_reader_and_no_silent_data_discard(self):
    e,c,p,*_=fixture();d=create(e,c,p)['environment']
    for flag in ('locked','detached','user_modified','overrides'):
      x=d.edited(lambda v:v['parcels'][p]['yard'].update({flag:True}))
      with self.assertRaises(ValueError):propose(x,c,p,'STYLE',material='rock')
    x=d.edited(lambda v:v['parcels'][p]['yard'].update(future={'keep':[1]},extensions={'keep':[2]}));a=propose(x,c,p,'STYLE',material='rock')['environment'];self.assertEqual({'keep':[1]},a.data['parcels'][p]['yard']['future'])
    with self.assertRaises(ValueError):propose(x,c,p,'REMOVE')
    before=x.dumps();point_id=x.data['parcels'][p]['yard']['point_ids'][0]
    with self.assertRaisesRegex(ValueError,point_id):propose(x,c,p,'DELETE',index=0,surface_triangles=SUPPORT)
    self.assertEqual(before,x.dumps())
    future=d.to_dict();future['parcels'][p]['yard']['version']='99.0.0';reader=EnvironmentDocument(future);self.assertTrue(reader.read_only);self.assertEqual(future,reader.to_dict())
    old=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/runtime-before/core/environment.py';namespace={'__name__':'old_reader'};exec(compile(old.read_text(encoding='utf8'),str(old),'exec'),namespace);reader=namespace['EnvironmentDocument'].loads(d.dumps());self.assertTrue(reader.read_only);self.assertEqual(d.dumps(),reader.dumps())
 def test_house_fixed_yard_whole_yard_follows_ids_refs_and_manual_data(self):
    e,c,p,s,k,b=fixture();d=create(e,c,p)['environment'];y=deepcopy(d.data['parcels'][p]['yard']);house=move(d,c,p,k,b,delta=(.3,0));self.assertFalse(house['blocked'],house['report']);self.assertEqual(y, {**house['environment'].data['parcels'][p]['yard'],'support_token':y['support_token']})
    whole=move(d,c,p,k,b,'PARCEL',(1,0));self.assertFalse(whole['blocked'],whole['report']);new=whole['environment'].data['parcels'][p]['yard'];self.assertEqual(y['yard_id'],new['yard_id']);self.assertEqual(y['point_ids'],new['point_ids']);self.assertEqual([[v[0]+1,v[1]] for v in y['polygon']],new['polygon']);self.assertEqual(d.data['roads'],whole['environment'].data['roads'])
 def test_topology_cannot_duplicate_or_lose_owned_yard(self):
    from building_creator.application.commands.parcels import topology
    e,c,p,*_=fixture();d=create(e,c,p)['environment'];raw=d.dumps()
    result,_,_=topology(d,c,p,'SPLIT',cut=[[-20,22],[2,22]],sample=lambda f,q:0)
    from building_creator.core.yards import patches
    self.assertEqual([d.data['parcels'][p]['yard']['yard_id']],[y['yard_id'] for v in result.data['parcels'].values() for y in patches(v.get('yard'))])
    self.assertEqual(raw,d.dumps())
 def test_authority_surface_tampering_and_ground_dependency_change_are_detected(self):
    e,c,p,*_=fixture();d=create(e,c,p)['environment'];bad=d.to_dict();bad['parcels'][p]['yard']['surface'][0][0][2]+=.1
    with self.assertRaisesRegex(ValueError,'해시'):EnvironmentDocument(bad)
    with self.assertRaisesRegex(ValueError,'의존성'):d.edited(lambda x:x['strokes'].append({'ground_id':x['parcels'][p]['ground_id'],'owner_id':x['parcels'][p]['owner_id'],'frame_id':x['parcels'][p]['frame_id'],'center':[0,0],'radius':2,'amount':1}))
if __name__=='__main__':unittest.main()
