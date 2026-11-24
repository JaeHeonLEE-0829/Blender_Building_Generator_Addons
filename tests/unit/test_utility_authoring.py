from copy import deepcopy
import unittest
from test_utility_connections import fixture
from building_creator.application.commands.utility_connections import propose
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.environment import EnvironmentGenerator

class UtilityAuthoringTests(unittest.TestCase):
    def test_edit_omitted_parameters_preserve_custom_sag_and_clearance(self):
        e,c,ids=fixture();q=propose(e,c,'CREATE',source_id=ids[0],target_id=ids[1],sag=.8,clearance={'ground':5.,'road':5.7});self.assertFalse(q['blocked'],q['report']);sid=q['report']['span_id'];e=q['environment'];edit=propose(e,c,'EDIT',span_id=sid,sag=.7);self.assertFalse(edit['blocked'],edit['report']);self.assertEqual({'ground':5.,'road':5.7},edit['report']['after']['clearance']);edit=propose(e,c,'EDIT',span_id=sid,clearance={'ground':5.1,'road':5.7});self.assertFalse(edit['blocked'],edit['report']);self.assertEqual(.8,edit['report']['after']['sag'])
    def test_explicit_create_edit_same_ids_only_wire_plans_change_and_no_duplicate(self):
        e,c,ids=fixture();raw=e.dumps();q=propose(e,c,'CREATE',source_id=ids[0],target_id=ids[1]);self.assertFalse(q['blocked'],q['report']);sid=q['report']['span_id'];after=q['environment'];self.assertEqual(raw,e.dumps());self.assertEqual('1.20.0',after.data['version']);self.assertEqual(c.dumps(),q['city'].dumps());old=EnvironmentGenerator().generate(e);plan=EnvironmentGenerator().generate(after)
        for cid,p in old.by_id.items():self.assertEqual(p.payload['geometry'],plan.by_id[cid].payload['geometry'])
        duplicate=propose(after,c,'CREATE',source_id=ids[1],target_id=ids[0]);self.assertTrue(duplicate['blocked']);self.assertIn('중복',str(duplicate['report']['reasons']));self.assertEqual(after.dumps(),duplicate['environment'].dumps())
        edit=propose(after,c,'EDIT',span_id=sid,sag=.8);self.assertFalse(edit['blocked'],edit['report']);self.assertEqual(q['report']['wire_ids'],edit['report']['wire_ids']);self.assertEqual(q['report']['after']['endpoint_binding'],edit['report']['after']['endpoint_binding']);self.assertEqual(.8,edit['environment'].data['utility_spans'][sid]['sag'])

    def test_explicit_reconnect_preserves_span_and_wires_and_blocks_nearest_fallback(self):
        e,c,ids=fixture(stations=(35,41,90));q=propose(e,c,'CREATE',source_id=ids[0],target_id=ids[1]);sid=q['report']['span_id'];e=q['environment'];r=propose(e,c,'RECONNECT',span_id=sid,source_id=ids[1],target_id=ids[2]);self.assertFalse(r['blocked'],r['report']);self.assertEqual(sid,r['report']['span_id']);self.assertEqual(q['report']['wire_ids'],r['report']['wire_ids']);self.assertEqual(ids[2],r['report']['after']['target_facility_id']);bad=propose(e,c,'RECONNECT',span_id=sid,source_id=ids[0],target_id='fac_broken');self.assertTrue(bad['blocked']);self.assertIn('fac_broken',str(bad['report']['reasons']));self.assertEqual(e.dumps(),bad['environment'].dumps())

    def test_nested_unknowns_preserved_edit_and_unsafe_reconnect_remove_explicitly_block(self):
        e,c,ids=fixture();q=propose(e,c,'CREATE',source_id=ids[0],target_id=ids[1]);sid=q['report']['span_id'];d=q['environment'].to_dict();span=d['utility_spans'][sid];span['provider']={'keep':[3]};span['endpoint_binding'][0]['ports'][0]['provider']={'keep':[5]};span['channels']['TELECOM']['asset_binding']['provider']={'keep':[7]};e=EnvironmentDocument(d);edit=propose(e,c,'EDIT',span_id=sid,sag=.7);self.assertFalse(edit['blocked'],edit['report']);v=deepcopy(edit['report']['after']);v['sag']=span['sag'];self.assertEqual(span,v)
        for action in ('REMOVE','RECONNECT'):
            bad=propose(e,c,action,span_id=sid,source_id=ids[0],target_id=ids[1]);self.assertTrue(bad['blocked']);self.assertIn('미지',str(bad['report']['reasons']));self.assertEqual(e.dumps(),bad['environment'].dumps())

    def test_pole_and_span_locks_ownership_and_clean_removal(self):
        e,c,ids=fixture();q=propose(e,c,'CREATE',source_id=ids[0],target_id=ids[1]);sid=q['report']['span_id'];e=q['environment']
        for section,key in (('facilities',ids[0]),('utility_spans',sid)):
            for flag in ('locked','detached','user_modified','overrides'):
                locked=e.edited(lambda d:d[section][key].update({flag:True}));bad=propose(locked,c,'EDIT',span_id=sid,sag=.7);self.assertTrue(bad['blocked']);self.assertIn(key,str(bad['report']['reasons']))
        removed=propose(e,c,'REMOVE',span_id=sid);self.assertFalse(removed['blocked'],removed['report']);self.assertEqual({},removed['environment'].data['utility_spans']);self.assertEqual(e.data['facilities'],removed['environment'].data['facilities']);self.assertEqual(c.dumps(),removed['city'].dumps())
