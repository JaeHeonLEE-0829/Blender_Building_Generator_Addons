from copy import deepcopy
from pathlib import Path
import unittest,math
from access_fixture import fixture,controls
from building_creator.application.commands.access import propose
from building_creator.core.access import KEY,metadata
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import digest,new_id

class AccessEditing(unittest.TestCase):
 def test_add_move_delete_stable_ids_raw_city_and_fixed_anchors(self):
    e,c,p,s,k,b,shapes=fixture();raw=e.dumps();city=c.dumps();d=controls(e,c,p,s,shapes);ids=list(metadata(d.data['sites'][s])['point_ids']);old_path=e.data['sites'][s]['access'];self.assertEqual('1.15.0',d.data['version']);self.assertEqual(old_path[:2],d.data['sites'][s]['access'][:2]);self.assertEqual(old_path[-2:],d.data['sites'][s]['access'][-2:])
    q=propose(d,c,p,s,'MOVE',3,[-8.9,9.25,.03],shapes);self.assertFalse(q['blocked'],q['report']['reasons']);m=q['environment'];self.assertEqual(ids,metadata(m.data['sites'][s])['point_ids']);self.assertEqual(city,q['city'].dumps());self.assertEqual(e.data['parcels'],m.data['parcels']);self.assertEqual(e.data['roads'],m.data['roads']);self.assertEqual(e.data['sites'][s]['polygon'],m.data['sites'][s]['polygon']);self.assertEqual(raw,e.dumps())
    q=propose(m,c,p,s,'DELETE',3,None,shapes);self.assertFalse(q['blocked'],q['report']['reasons']);record=metadata(q['environment'].data['sites'][s]);self.assertNotIn(ids[3],record['point_ids']);self.assertIn(ids[3],record['retired_points']);self.assertEqual([-8.9,9.25,.03],record['retired_points'][ids[3]]['position']);self.assertEqual(q['environment'].dumps(),EnvironmentDocument.loads(q['environment'].dumps()).dumps())
 def test_protected_endpoints_join_tangents_grade_and_bounds_explicitly_block(self):
    e,c,p,s,k,b,shapes=fixture();raw=e.dumps()
    for action,index,pos in [('MOVE',0,[-9,4,0]),('DELETE',2,None),('ADD',1,[-8.9,9,0])]:
      q=propose(e,c,p,s,action,index,pos,shapes);self.assertTrue(q['blocked'],q['report']);self.assertEqual(raw,e.dumps())
    d=controls(e,c,p,s,shapes)
    for pos in [[-8.9,9.25,1],[40,9.25,0],[-9,8.5,0],[float('nan'),9,0]]:self.assertTrue(propose(d,c,p,s,'MOVE',3,pos,shapes)['blocked'])
 def test_point_locks_unknown_records_and_retired_metadata_are_preserved(self):
    e,c,p,s,k,b,shapes=fixture();d=controls(e,c,p,s,shapes);key=metadata(d.data['sites'][s])['point_ids'][3]
    for flag in ('locked','detached','user_modified','overrides'):
      x=d.edited(lambda z:z['sites'][s]['extensions'][KEY]['point_state'].__setitem__(key,{flag:True}));self.assertTrue(propose(x,c,p,s,'MOVE',3,[-8.9,9.25,0],shapes)['blocked'])
    x=d.edited(lambda z:z['sites'][s]['extensions'][KEY]['point_state'].__setitem__(key,{'future':{'keep':[1]}}));q=propose(x,c,p,s,'DELETE',3,None,shapes);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual({'keep':[1]},metadata(q['environment'].data['sites'][s])['retired_points'][key]['future'])
    for payload in ({'version':'99.0.0','future':[2]},[],{}):
      data=d.to_dict();data['sites'][s]['extensions'][KEY]=payload;reader=EnvironmentDocument(data);self.assertTrue(reader.read_only);self.assertEqual(data,reader.to_dict());self.assertTrue(propose(reader,c,p,s,'MOVE',3,[-8.9,9.25,0],shapes)['blocked'])
 def test_manual_house_block_and_explicit_whole_translation_preserves_authored_ids(self):
    from building_creator.application.commands.parcel_movement import propose as move
    e,c,p,s,k,b,shapes=fixture();d=controls(e,c,p,s,shapes);self.assertTrue(move(d,c,'HOUSE',k,p,[.2,0],shapes)['blocked']);q=move(d,c,'PARCEL','',p,[1,0],shapes);self.assertFalse(q['blocked'],q['report']['reasons']);old=metadata(d.data['sites'][s]);new=metadata(q['environment'].data['sites'][s]);self.assertEqual(old['point_ids'],new['point_ids']);self.assertEqual(digest(q['environment'].data['sites'][s]['access']),new['access_hash'])
 def test_explicit_reconnect_retains_authored_internal_coordinates_and_ids(self):
    from test_frontage_reconnection import inputs
    from building_creator.application.commands.frontage_reconnection import propose as reconnect
    e,c,p,s,k,b,shapes=fixture();d=controls(e,c,p,s,shapes);rid,seg,along,gate,_=inputs(d,c,p,s,k,b);old=d.data['sites'][s];q=reconnect(d,c,p,rid,seg,s,along+.4,shapes,gate);self.assertFalse(q['blocked'],q['report']['reasons']);site=q['environment'].data['sites'][s];self.assertEqual(old['access'],site['access'][1:]);self.assertEqual(metadata(old)['point_ids'],metadata(site)['point_ids'][1:]);self.assertTrue(site['access_manual']);self.assertEqual(c.dumps(),q['city'].dumps())
    edited=propose(q['environment'],c,p,s,'MOVE',4,[-8.9,9.25,0],shapes);self.assertFalse(edited['blocked'],edited['report']['reasons']);self.assertEqual(site['access'][:3],edited['environment'].data['sites'][s]['access'][:3])
 def test_previous_reader_and_two_imports_keep_independent_control_ids(self):
    from building_creator.application.commands.village import capture,merge
    e,c,p,s,k,b,shapes=fixture(False);d=controls(e,c,p,s,shapes);old=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/installed-0.8.27-before-0.8.28/core/environment.py';scope={'__name__':'old_reader'};exec(compile(old.read_text(encoding='utf8'),str(old),'exec'),scope);reader=scope['EnvironmentDocument'].loads(d.dumps());self.assertTrue(reader.read_only);self.assertEqual(reader.dumps(),d.dumps())
    vid=next(iter(d.data['villages']));preset=capture(d,c,vid,{b.building_id:b});a,t,_,_=merge(d,c,preset,[200,0,0]);a,t,_,_=merge(a,t,preset,[400,0,0]);ids=[key for site in a.data['sites'].values() for key in metadata(site)['point_ids']];self.assertEqual(len(ids),len(set(ids)));self.assertEqual(3,len(a.data['sites']))
if __name__=='__main__':unittest.main()
