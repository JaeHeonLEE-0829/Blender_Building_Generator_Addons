from copy import deepcopy
from pathlib import Path
import unittest,sys,subprocess
from test_utility_connections import fixture
from building_creator.core.utility_connections import create
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.core.values import digest

def document(e,spans):
    return e.edited(lambda d:d.update(version='1.20.0',utility_spans={v['span_id']:v for v in spans}))

class UtilityDocumentTests(unittest.TestCase):
    def test_120_scene_authority_raw_unknowns_old_reader_and_pure_curve_plans(self):
        e,_,ids=fixture();v=create(e.data,*ids);v['provider']={'keep':[3]};v['endpoint_binding'][0]['ports'][0]['provider']={'keep':[5]};v['channels']['PHASE_A']['asset_binding']['provider']={'keep':[7]};new=document(e,[v]);self.assertFalse(new.read_only);raw=new.dumps();self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        old=EnvironmentGenerator().generate(e);plan=EnvironmentGenerator().generate(new);curves=[v for v in plan.components if v.geometry_value('kind')=='ENV_CURVE'];self.assertEqual(4,len(curves));self.assertTrue(all(v.payload['geometry']['segments']==32 for v in curves))
        for cid,value in old.by_id.items():self.assertEqual(value.payload['geometry'],plan.by_id[cid].payload['geometry'])
        old_zip=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/utility-a2-before-exposed-pole-terminals/building_creator-0.8.35.zip'
        reader="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();e=EnvironmentDocument.loads(s);assert e.read_only and e.dumps()==s;print('actual_previous_reader_raw_exact')"
        result=subprocess.run([sys.executable,'-c',reader,str(old_zip)],input=raw,capture_output=True,text=True,encoding='utf8');self.assertEqual(0,result.returncode,result.stderr);self.assertIn('actual_previous_reader_raw_exact',result.stdout)
        future=new.to_dict();future['utility_spans'][v['span_id']]['utility_span_version']='99.0.0';obj=EnvironmentDocument(future);self.assertTrue(obj.read_only);self.assertEqual(future,obj.to_dict())

    def test_promotion_without_links_preserves_old_geometry_and_reading_old_document(self):
        e,_,_=fixture();before=e.dumps();old=EnvironmentGenerator().generate(e);new=document(e,[]);plan=EnvironmentGenerator().generate(new);self.assertEqual({cid:p.payload['geometry'] for cid,p in old.by_id.items()},{cid:p.payload['geometry'] for cid,p in plan.by_id.items()});self.assertEqual(before,EnvironmentDocument.loads(before).dumps());self.assertNotIn('utility_spans',EnvironmentDocument.loads(before).data)

    def test_chain_shared_real_port_joins_duplicate_pair_and_different_instance_false_join_block(self):
        e,_,ids=fixture(stations=(35,41,90));a=create(e.data,ids[0],ids[1]);b=create(e.data,ids[1],ids[2]);chain=document(e,[a,b]);self.assertFalse(chain.read_only);self.assertEqual(2,len(chain.data['utility_spans']))
        reverse=create(e.data,ids[1],ids[0])
        with self.assertRaisesRegex(ValueError,'중복'):document(e,[a,reverse])
        e,_,ids=fixture(stations=(35,41,90,96));a=create(e.data,ids[0],ids[2]);b=create(e.data,ids[1],ids[3])
        with self.assertRaisesRegex(ValueError,'서로 다른 전선'):document(e,[a,b])

    def test_scene_link_lifecycle_no_silent_village_move_export_or_import_loss(self):
        from building_creator.application.commands.village import transform,capture,merge,FORMAT
        e,c,ids=fixture();v=create(e.data,*ids);e=document(e,[v]);owner=e.data['facilities'][ids[0]]['owner_id'];before=e.dumps()
        moved=transform(e,owner,[3,0,0],0)
        self.assertIn(v['span_id'],moved.data['utility_spans'])
        self.assertEqual(before,e.dumps())
        with self.assertRaisesRegex(ValueError,v['span_id']):capture(e,c,owner,{})
        self.assertEqual(before,e.dumps())
        payload={'environment':e.to_dict(),'city':c.to_dict(),'blueprints':{}};preset={'format':FORMAT,'version':'1.0.0','name':'Explicit scene-link fixture','payload':payload,'sha256':digest(payload),'extensions':{}}
        with self.assertRaisesRegex(ValueError,v['span_id']):merge(e,c,preset,[160,0,0])
        self.assertEqual(before,e.dumps())
