import unittest
from copy import deepcopy
from parcel_movement_fixture import fixture
from building_creator.application.commands.parcel_movement import propose,KEY_MOVE
from building_creator.core.city import footprint,CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.fences import layout
from building_creator.core.road_frontage import KEY
from building_creator.core.values import new_id
from building_creator.generators.environment import EnvironmentGenerator

def move(e,c,pid,plc,bp,mode='HOUSE',delta=(.3,0),**kwargs):return propose(e,c,mode,plc,pid,delta,{bp.building_id:footprint(bp.parameters)},**kwargs)
class ParcelMovementTests(unittest.TestCase):
    def test_house_fixed_boundaries_gate_external_access_ids_and_repeat(self):
        e,c,p,s,plc,bp=fixture();raw=e.dumps();q=move(e,c,p,plc,bp);self.assertFalse(q['blocked'],q['report']);d=q['environment'];fid=next(iter(e.data['fences']))
        self.assertEqual(e.data['parcels'],d.data['parcels']);self.assertEqual(e.data['sites'][s]['access'][0],d.data['sites'][s]['access'][0]);self.assertEqual(layout(e.data,e.data['fences'][fid]),layout(d.data,d.data['fences'][fid]));self.assertEqual(e.data['fences'][fid]['gate'],d.data['fences'][fid]['gate']);self.assertEqual(raw,e.dumps());self.assertEqual(set(c.data['placements']),set(q['city'].data['placements']));self.assertEqual(s,q['city'].data['placements'][plc]['site_id'])
        q2=move(d,q['city'],p,plc,bp,delta=(-.2,0));self.assertFalse(q2['blocked'],q2['report']);self.assertEqual('1.12.0',q2['environment'].data['version'])
    def test_whole_parcel_rigid_members_frontage_and_unknowns(self):
        e,c,p,s,plc,bp=fixture();fid=next(iter(e.data['fences']));e=e.edited(lambda d:(d['parcels'][p].update(future={'keep':[1]}),d['sites'][s].update(future={'keep':[2]}),d['fences'][fid].update(future={'keep':[3]})))
        q=move(e,c,p,plc,bp,'PARCEL',(1,0));self.assertFalse(q['blocked'],q['report']);d=q['environment'];self.assertEqual(e.data['roads'],d.data['roads']);self.assertEqual(e.data['vegetation'],d.data['vegetation'])
        for a,b in zip(e.data['parcels'][p]['polygon'],d.data['parcels'][p]['polygon']):self.assertEqual([a[0]+1,a[1]],b)
        self.assertEqual(e.data['parcels'][p]['point_ids'],d.data['parcels'][p]['point_ids']);self.assertEqual(e.data['fences'][fid]['gate'],d.data['fences'][fid]['gate']);self.assertEqual(e.data['fences'][fid]['samples'],d.data['fences'][fid]['samples']);self.assertEqual({'keep':[2]},d.data['sites'][s]['future']);self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps());self.assertEqual(q['city'].dumps(),CityDocument.loads(q['city'].dumps()).dumps())
    def test_lock_manual_unmarked_user_path_and_stale_reference_explicit(self):
        e,c,p,s,plc,bp=fixture()
        for category,key in [('parcels',p),('sites',s),('fences',next(iter(e.data['fences'])))]:
            d=e.edited(lambda v:v[category][key].update(locked=True));q=move(d,c,p,plc,bp);self.assertTrue(q['blocked'],q['report'])
        d=e.edited(lambda v:v['sites'][s].update(access_manual=True));self.assertTrue(move(d,c,p,plc,bp)['blocked'])
        # No fence first: authoring a path without a marker must still be detected.
        e,c,p,s,plc,bp=fixture(False);d=e.edited(lambda v:v['sites'][s]['access'][1].__setitem__(0,v['sites'][s]['access'][1][0]+.1));q=move(d,c,p,plc,bp);self.assertTrue(q['blocked']);self.assertTrue(any('직접 편집' in x for x in q['report']['reasons']))
        d=e.edited(lambda v:v['parcels'][p]['extensions'][KEY]['road_snapshot']['points'][0].__setitem__(0,-27));q=move(d,c,p,plc,bp);self.assertTrue(q['blocked']);self.assertTrue(any('전면' in x for x in q['report']['reasons']))
    def test_shared_whole_blocks_with_both_members(self):
        from test_shared_fences import fixture as adjacent,create
        e,c,ids=adjacent();q=create(e,c,ids);e=q['environment'];fid=q['report']['fence_id'];q=propose(e,c,'PARCEL','',ids[0],[1,0],{});self.assertTrue(q['blocked']);self.assertTrue(all(k in q['report']['reasons'][0] for k in [fid,*ids[:2]]))
    def test_outside_collision_invalid_input_no_mutation(self):
        e,c,p,s,plc,bp=fixture();raw=e.dumps()
        for delta in [(40,0),(0,-8),(0,0),(float('nan'),0)]:q=move(e,c,p,plc,bp,delta=delta);self.assertTrue(q['blocked'],q['report']);self.assertEqual(raw,q['environment'].dumps())
        q=move(e,c,p,plc,bp,'PARCEL',(30,0));self.assertTrue(q['blocked']);self.assertEqual(raw,q['environment'].dumps())
    def test_source_plan_and_other_items_preserved(self):
        e,c,p,s,plc,bp=fixture();old=EnvironmentGenerator().generate(e);q=move(e,c,p,plc,bp);self.assertFalse(q['blocked'],q['report']);after=EnvironmentGenerator().generate(q['environment']);fid=next(iter(e.data['fences']))
        for x in old.components:
            if x.component['semantic'].startswith(('road:','fence:','parcel:')):self.assertEqual(x.hash,after.by_id[x.component_id].hash)
        self.assertEqual(c.data['designs'],q['city'].data['designs']);self.assertIn(KEY_MOVE,q['environment'].data['sites'][s]['extensions'])
    def test_future_proof_readonly_and_previous_reader_roundtrip(self):
        from pathlib import Path
        e,c,p,s,plc,bp=fixture();q=move(e,c,p,plc,bp);d=q['environment'];future=d.to_dict();future['sites'][s]['extensions'][KEY_MOVE]['version']='99.0.0';reader=EnvironmentDocument(future);self.assertTrue(reader.read_only)
        old=Path(__file__).resolve().parents[2]/'.local/environment-v1/installed-0.8.22-before-0.8.23/core/environment.py';namespace={'__name__':'old_reader'};exec(compile(old.read_text(encoding='utf8'),str(old),'exec'),namespace);reader=namespace['EnvironmentDocument'].loads(d.dumps());self.assertTrue(reader.read_only);self.assertEqual(d.dumps(),reader.dumps())
    def test_whole_gate_lock_and_unmarked_authored_path(self):
        e,c,p,s,plc,bp=fixture();fid=next(iter(e.data['fences']));d=e.edited(lambda data:data['fences'][fid]['gate'].update(locked=True));self.assertTrue(move(d,c,p,plc,bp,'PARCEL',(2,0))['blocked'])
        e,c,p,s,plc,bp=fixture(False);d=e.edited(lambda v:v['sites'][s]['access'][1].__setitem__(0,v['sites'][s]['access'][1][0]+.1));self.assertTrue(move(d,c,p,plc,bp,'PARCEL',(2,0))['blocked'])
if __name__=='__main__':unittest.main()
