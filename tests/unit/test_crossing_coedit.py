import unittest
from copy import deepcopy
import runpy
from pathlib import Path

def network():return runpy.run_path(str(Path(__file__).with_name("test_road_network.py")))["connected"]()

def fixture():
    e,c,args=runpy.run_path(str(Path(__file__).with_name("test_road_junctions.py")))["fixture"]("CROSS")
    q=propose(e,c,**args,width_a=4,walk_a=4,width_b=4,walk_b=4)
    assert not q["blocked"],q["report"]
    return q["environment"],c,q["report"]["junction_id"],args
from building_creator.application.commands.road_junctions import propose
from building_creator.application.commands.road_crossings import propose as crossing
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.road_crossings import coedit,snapshot,layout
from building_creator.generators.environment import EnvironmentGenerator


def connected_crossings():
    e,c,roads,junctions,args=network();children=[]
    e=e.edited(lambda d:[r.update(sidewalk=4) for r in d['roads'].values()])
    for jid in junctions:
        q=crossing(e,c,jid,'CREATE',road_id=roads[0]);assert not q['blocked'],q['report'];e=q['environment'];children.append(q['report']['crossing_id'])
    return e,c,roads,junctions,children


class CrossingCoeditTests(unittest.TestCase):
    def test_explicit_all_children_scope_stable_ids_opaque_and_unchanged_authority(self):
        e,c,roads,js,cs=connected_crossings();d=e.to_dict()
        child=d['road_junctions'][js[2]]['crossings'][cs[2]]
        child['future']={'author':[1,2]};child['junction_binding']['future']={'keep':3};child['junction_binding']['members'][0]['provider_data']={'keep':4};child['asset_binding']['catalogue_note']=[5];e=EnvironmentDocument(d);raw=e.dumps()
        q=propose(e,c,junction_id=js[0],height=.06,width_a=5,walk_a=3.5)
        self.assertTrue(q['blocked']);self.assertEqual(raw,q['environment'].dumps());self.assertEqual(set(cs),{x['crossing_id'] for x in q['report']['crossing_changes']})
        q=propose(e,c,junction_id=js[0],height=.06,width_a=5,walk_a=3.5,coedit_crossings=True);self.assertFalse(q['blocked'],q['report']['reasons']);out=q['environment'];self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),q['city'].dumps())
        for key in ('grounds','regions','sites','parcels','vegetation','fences','facilities'):self.assertEqual(e.data.get(key),out.data.get(key))
        for jid,cid in zip(js,cs):
            a=e.data['road_junctions'][jid]['crossings'][cid];b=out.data['road_junctions'][jid]['crossings'][cid]
            self.assertEqual({k:v for k,v in a.items() if k!='junction_binding'},{k:v for k,v in b.items() if k!='junction_binding'});self.assertEqual(snapshot(out.data,out.data['road_junctions'][jid]),{k:([{n:v for n,v in m.items() if n!='provider_data'} for m in b['junction_binding']['members']] if k=='members' else b['junction_binding'][k]) for k in ('kind','center','members')});layout(out.data,out.data['road_junctions'][jid],b)
        kept=out.data['road_junctions'][js[2]]['crossings'][cs[2]];self.assertEqual(child['future'],kept['future']);self.assertEqual(child['junction_binding']['future'],kept['junction_binding']['future']);self.assertEqual(child['junction_binding']['members'][0]['provider_data'],kept['junction_binding']['members'][0]['provider_data'])
        self.assertEqual(out.dumps(),EnvironmentDocument.loads(out.dumps()).dumps())

    def test_height_coedit_and_reversed_order_same_native_geometry_plan(self):
        e,c,roads,js,cs=connected_crossings();q=propose(e,c,junction_id=js[1],height=.26,coedit_crossings=True);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertIn(cs[1],{x['crossing_id'] for x in q['report']['crossing_changes']})
        d=e.to_dict();d['road_junctions']=dict(reversed(list(d['road_junctions'].items())));other=propose(EnvironmentDocument(d),c,junction_id=js[1],height=.26,coedit_crossings=True);self.assertFalse(other['blocked'],other['report']['reasons']);gen=EnvironmentGenerator();first=gen.generate(q['environment']);second=gen.generate(other['environment']);self.assertEqual({x.component['semantic']:x.hash for x in first.components},{x.component['semantic']:x.hash for x in second.components})

    def test_child_flags_attachments_fit_and_neighbor_grade_remain_blocked(self):
        e,c,roads,js,cs=connected_crossings()
        for flag,value in [('locked',True),('detached',True),('user_modified',True),('overrides',{'x':1}),('attachments',['owned'])]:
            with self.subTest(flag=flag):
                d=e.to_dict();d['road_junctions'][js[2]]['crossings'][cs[2]][flag]=value;protected=EnvironmentDocument(d);q=propose(protected,c,junction_id=js[0],height=.06,width_a=5,coedit_crossings=True);self.assertTrue(q['blocked']);self.assertIn(cs[2],str(q['report']['reasons']));self.assertEqual(protected.dumps(),q['environment'].dumps())
        for kwargs in (dict(walk_a=1),dict(walk_b=2),dict(height=4)):
            q=propose(e,c,junction_id=js[0],height=.06,**{k:v for k,v in kwargs.items() if k!='height'},coedit_crossings=True) if 'height' not in kwargs else propose(e,c,junction_id=js[0],**kwargs,coedit_crossings=True)
            self.assertTrue(q['blocked'],kwargs);self.assertTrue(q['report']['reasons'])

    def test_retarget_topology_and_stale_bindings_never_guessed(self):
        e,c,js,a=fixture();q=crossing(e,c,js,'CREATE',road_id=a['road_a']);e=q['environment'];cid=q['report']['crossing_id']
        for change in ('topology','member','stale'):
            before=e.to_dict();after=deepcopy(before)
            if change=='topology':after['roads'][a['road_a']]['point_ids'].reverse()
            if change=='member':after['road_junctions'][js]['members'].reverse()
            if change=='stale':before['road_junctions'][js]['crossings'][cid]['junction_binding']['center'][2]+=.1;after['road_junctions'][js]['center'][2]+=.2
            changes,reasons=coedit(before,after,enabled=True);self.assertTrue(reasons,change);self.assertIn(cid,str(reasons));self.assertEqual(1,len(changes))

    def test_frontage_protected_height_and_manual_access_still_block(self):
        from building_creator.application.commands.road_frontage import propose as frontage
        e,c,roads,js,cs=connected_crossings();e,c,rows=frontage(e,c,next(iter(e.data['regions'])),roads[0],offset=1,width=6,depth=8,setback=1,side='RIGHT');self.assertFalse(rows[0]['reasons']);pid=rows[0]['parcel_id']
        q=propose(e,c,junction_id=js[1],height=.26,coedit_crossings=True);self.assertTrue(q['blocked']);self.assertIn(pid,str(q['report']['reasons']))

    def test_soil_evidence_preserves_unrelated_gate_reference_and_exact_prior_formula(self):
        from parcel_movement_fixture import fixture as occupied
        from building_creator.application.commands.frontage_reconnection import propose as reconnect
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.roads import identities
        from building_creator.core.city import footprint,CityDocument
        from building_creator.core.ground_surface import definition
        from building_creator.core.values import digest
        e,c,p,s,plc,bp=occupied();rid=next(iter(e.data['roads']));road=e.data['roads'][rid];sid=identities(road,rid)[1][0];gate=next(f['gate']['gate_id'] for f in e.data['fences'].values() if f.get('gate'));along=e.data['sites'][s]['access'][0][0]-road['points'][0][0]
        q=reconnect(e,c,p,rid,sid,s,along+.4,{bp.building_id:footprint(bp.parameters)},gate);self.assertFalse(q['blocked'],q['report']);e=q['environment']
        other,_,roads,js,cs=connected_crossings();bundle=capture(other,CityDocument(),next(iter(other.data['villages'])),{});e,c,_,v=merge(e,c,bundle,[160,0,0]);new_jid=next(jid for jid,j in e.data['road_junctions'].items() if j['owner_id']==v);gid=e.data['road_junctions'][new_jid]['ground_id'];before=e.dumps()
        result=definition(e,gid);d=e.data;g=d['grounds'][gid]
        base=digest([g,d['frames'][g['frame_id']],[x for x in d['strokes'] if x['ground_id']==gid],[value for key in ('sites','roads') for _,value in sorted(d[key].items()) if value['ground_id']==gid]])
        expected=digest([base,[{k:v for k,v in j.items() if k!='crossings'} for _,j in sorted(d['road_junctions'].items()) if j['ground_id']==gid]])
        self.assertEqual(expected,result);self.assertEqual(before,e.dumps());broken=e.to_dict();broken['fences'].clear()
        with self.assertRaisesRegex(ValueError,'대문 참조'):EnvironmentDocument(broken)


if __name__=='__main__':unittest.main()
