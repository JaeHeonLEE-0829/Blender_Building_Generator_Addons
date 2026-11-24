"""Connected water data validation; does not claim geometry or UI support."""
from copy import deepcopy
import unittest

from building_creator.core.values import new_id
from building_creator.core.water_network import validate,report,ENVIRONMENT_VERSION,VERSION,FIELDS
from building_creator.application.commands.village import group_existing
from building_creator.core.city import CityDocument
from building_creator.generators.environment import hillside


def fixture():
    e,c,v=group_existing(hillside(size=64,road=False),CityDocument(),'Water fixture',pivot=[0,0,0]);d=e.to_dict();d['version']=ENVIRONMENT_VERSION
    d['vegetation'].clear()  # Topology fixture; collision tests add explicit plants.
    rid=next(iter(d['regions']));r=d['regions'][rid];scope={k:r[k] for k in ('ground_id','owner_id','frame_id')};scope['region_id']=rid
    ids={name:new_id('wnod') for name in ('A','B','JOIN','CREST','BOTTOM','OUT')}
    rows=[('A',[-15,12,5],'SOURCE'),('B',[-15,-12,5],'SOURCE'),('JOIN',[0,0,4],'JUNCTION'),('CREST',[8,0,4],'JUNCTION'),('BOTTOM',[10,0,1],'JUNCTION'),('OUT',[24,0,1],'OUTLET')]
    d['water_nodes']={ids[name]:{**scope,'water_version':VERSION,'position':position,'role':role,'extensions':{}} for name,position,role in rows};d['water_edges']={}
    for a,b,kind in (('A','JOIN','CHANNEL'),('B','JOIN','CHANNEL'),('JOIN','CREST','CHANNEL'),('CREST','BOTTOM','DROP'),('BOTTOM','OUT','CHANNEL')):
        d['water_edges'][new_id('wedge')]={**scope,'water_version':VERSION,'source_id':ids[a],'target_id':ids[b],'kind':kind,'control_points':[],'point_ids':[],'width':2,'depth':1,'bank_width':1,'wet_width':.2,'flow_speed':1,'extensions':{}}
    return d,ids


class WaterNetworkTests(unittest.TestCase):
    def test_node_edge_proposals_preserve_ids_unknown_data_and_originals(self):
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.application.commands.water_network import node,edge
        d,ids=fixture();d['water_nodes'].clear();d['water_edges'].clear();d['version']='1.1.0';env=EnvironmentDocument(d);city=CityDocument().edited(lambda x:x.update(version='1.2.0'));rid=next(iter(d['regions']));raw=env.dumps()
        a=node(env,city,rid,'CREATE',position=[-15,0,4],role='SOURCE');self.assertFalse(a['blocked'],a['report']);self.assertEqual(raw,env.dumps());aid=a['report']['node_id']
        b=node(a['environment'],city,rid,'CREATE',position=[15,0,3],role='OUTLET');self.assertFalse(b['blocked'],b['report']);bid=b['report']['node_id']
        q=edge(b['environment'],city,'CREATE',source_id=aid,target_id=bid);self.assertFalse(q['blocked'],q['report']);eid=q['report']['edge_id'];env=q['environment']
        added=edge(env,city,'ADD_POINT',edge_id=eid,index=0,position=[0,0,3.5]);self.assertFalse(added['blocked'],added['report']);pid=added['environment'].data['water_edges'][eid]['point_ids'][0]
        source=added['environment'].edited(lambda x:x['water_edges'][eid]['extensions'].update(future={'keep':[1,False]}));raw=source.dumps()
        moved=edge(source,city,'MOVE_POINT',edge_id=eid,index=0,position=[1,.25,3.5]);self.assertFalse(moved['blocked'],moved['report']);self.assertEqual([pid],moved['environment'].data['water_edges'][eid]['point_ids']);self.assertEqual(source.data['water_edges'][eid]['extensions'],moved['environment'].data['water_edges'][eid]['extensions']);self.assertEqual(raw,source.dumps())
        blocked=node(source,city,rid,'EDIT',node_id=bid,position=[15,0,5]);self.assertTrue(blocked['blocked']);self.assertEqual(source.dumps(),blocked['environment'].dumps());self.assertIn('역경사',str(blocked['report']['reasons']))
        locked=source.edited(lambda x:x['water_nodes'][aid].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):edge(locked,city,'EDIT',edge_id=eid,width=3)
        with self.assertRaisesRegex(ValueError,'미지'):edge(source,city,'REMOVE',edge_id=eid)
        with self.assertRaisesRegex(ValueError,'연결된 구간'):node(source,city,rid,'REMOVE',node_id=aid)
        duplicate=node(source,city,rid,'CREATE',position=[-15,0,4],role='SOURCE');self.assertTrue(duplicate['blocked']);self.assertEqual(raw,source.dumps())

    def test_public_document_roundtrip_and_previous_reader_protection(self):
        from building_creator.core.environment import EnvironmentDocument
        from pathlib import Path
        import subprocess,sys
        d,ids=fixture();d['water_nodes'][ids['JOIN']]['extensions']={'future_payload':{'keep':[1,False,'x']}}
        current=EnvironmentDocument(d);self.assertFalse(current.read_only);raw=current.dumps();self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.218.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        result=subprocess.run([sys.executable,'-c',code,str(old)],input=raw,text=True,encoding='utf8',capture_output=True);self.assertEqual(0,result.returncode,result.stderr)
        future=deepcopy(d);future['water_nodes'][ids['JOIN']]['water_version']='9.0.0';document=EnvironmentDocument(future);self.assertTrue(document.read_only);self.assertEqual(future,document.to_dict())

    def test_two_sources_confluence_drop_outlet_and_order_independence(self):
        d,ids=fixture();before=deepcopy(d);validate(d);r=report(d)
        self.assertEqual([],r['incomplete_node_ids']);self.assertEqual([ids['JOIN']],r['junction_ids']);self.assertEqual([ids['OUT']],r['outlet_ids']);self.assertEqual(1,len(r['drop_edge_ids']));self.assertEqual(before,d)
        reverse=deepcopy(d);reverse['water_nodes']=dict(reversed(list(reverse['water_nodes'].items())));reverse['water_edges']=dict(reversed(list(reverse['water_edges'].items())))
        validate(reverse);self.assertEqual(r,report(reverse));self.assertEqual(before,d)

    def test_uphill_missing_reference_and_outside_are_explicit_errors(self):
        d,ids=fixture()
        for mutation,reason in ((lambda x:x['water_nodes'][ids['JOIN']]['position'].__setitem__(2,6),'역경사'),(lambda x:x['water_nodes'].pop(ids['OUT']),'양끝 연결점'),(lambda x:x['water_nodes'][ids['A']]['position'].__setitem__(0,-100),'범위 밖')):
            candidate=deepcopy(d);mutation(candidate);before=deepcopy(candidate)
            with self.assertRaisesRegex(ValueError,reason):validate(candidate)
            self.assertEqual(before,candidate)

    def test_cycle_is_rejected_and_partial_authoring_is_reported(self):
        d,ids=fixture();d['water_nodes'][ids['A']]['role']='JUNCTION';d['water_nodes'][ids['OUT']]['role']='JUNCTION'
        for n in d['water_nodes'].values():n['position'][2]=0
        for e in d['water_edges'].values():e['kind']='CHANNEL'
        base=deepcopy(next(iter(d['water_edges'].values())));base.update(source_id=ids['OUT'],target_id=ids['A']);d['water_edges'][new_id('wedge')]=base
        with self.assertRaisesRegex(ValueError,'순환'):validate(d)
        partial,ids=fixture();partial['water_edges'].clear();validate(partial);self.assertEqual(6,len(report(partial)['incomplete_node_ids']))
