from copy import deepcopy
from pathlib import Path
import unittest,math
from parcel_movement_fixture import fixture
from building_creator.application.commands.frontage_reconnection import propose
from building_creator.application.commands.parcel_movement import propose as move
from building_creator.core.city import footprint
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.road_frontage import KEY,resolve
from building_creator.core.roads import identities
from building_creator.core.values import digest

def inputs(e,c,p,s,plc,bp):
    rid=next(iter(e.data['roads']));r=e.data['roads'][rid];a,b=r['points'][:2];path=e.data['sites'][s]['access'];along=math.dist(a[:2],path[0][:2]) # replaced by centerline projection below
    u=[(b[i]-a[i])/math.dist(a[:2],b[:2]) for i in (0,1)];along=sum((path[0][i]-a[i])*u[i] for i in (0,1))
    gate=next((f['gate']['gate_id'] for f in e.data.get('fences',{}).values() if f.get('gate')), '')
    return rid,identities(r,rid)[1][0],along,gate,{bp.building_id:footprint(bp.parameters)}
def apply(e,c,p,s,plc,bp,extra=.4):
    rid,seg,along,gate,shapes=inputs(e,c,p,s,plc,bp)
    return propose(e,c,p,rid,seg,s,along+extra,shapes,gate)
class Reconnection(unittest.TestCase):
 def test_different_existing_road_is_selected_without_rebuilding_parcel(self):
    from building_creator.core.values import new_id
    e,c,p,s,plc,bp=fixture(False);rid,seg,along,gate,shapes=inputs(e,c,p,s,plc,bp);other=new_id('road');r=deepcopy(e.data['roads'][rid])
    e=e.edited(lambda d:(d['roads'].__setitem__(other,r),[v.__setitem__(1,v[1]-12) for v in d['roads'][rid]['points']]))
    q=propose(e,c,p,other,identities(r,other)[1][0],s,along+.4,shapes,'');self.assertFalse(q['blocked'],q['report']);self.assertEqual(other,q['environment'].data['parcels'][p]['extensions'][KEY]['road_id']);self.assertEqual(e.data['roads'],q['environment'].data['roads']);self.assertEqual(e.data['parcels'][p]['polygon'],q['environment'].data['parcels'][p]['polygon'])
 def test_explicit_reconnect_preserves_ids_unknowns_inside_gate_and_city(self):
    e,c,p,s,plc,bp=fixture();e=e.edited(lambda d:(d['parcels'][p].update(future={'x':[1]}),d['sites'][s].update(future={'x':[2]})))
    before=e.dumps();q=apply(e,c,p,s,plc,bp);self.assertFalse(q['blocked'],q['report']);d=q['environment'];self.assertEqual(before,e.dumps());self.assertEqual(c.dumps(),q['city'].dumps())
    self.assertEqual(e.data['sites'][s]['access'],d.data['sites'][s]['access'][1:]);self.assertEqual(e.data['parcels'][p]['polygon'],d.data['parcels'][p]['polygon']);self.assertEqual(e.data['parcels'][p]['future'],d.data['parcels'][p]['future']);self.assertEqual(e.data['sites'][s]['future'],d.data['sites'][s]['future'])
    for fid,f in e.data['fences'].items():self.assertEqual({k:v for k,v in f.items() if k!='support_token'},{k:v for k,v in d.data['fences'][fid].items() if k!='support_token'})
    self.assertEqual('1.13.0',d.data['version']);self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
    q=apply(d,c,p,s,plc,bp,0);self.assertTrue(q['blocked']);q=apply(d,c,p,s,plc,bp,.2);self.assertFalse(q['blocked'],q['report']);self.assertEqual(len(d.data['sites'][s]['access']),len(q['environment'].data['sites'][s]['access']))
 def test_stale_binding_is_repaired_by_explicit_selection(self):
    e,c,p,s,plc,bp=fixture(False);e=e.edited(lambda d:d['parcels'][p]['extensions'][KEY]['road_snapshot']['points'][0].__setitem__(1,.1));q=apply(e,c,p,s,plc,bp,0);self.assertFalse(q['blocked'],q['report']);f=q['environment'].data['parcels'][p]['extensions'][KEY];self.assertEqual(0,resolve(q['environment'].data['roads'][f['road_id']],f))
 def test_explicit_targets_locks_manual_grade_and_bounds_block(self):
    e,c,p,s,plc,bp=fixture();rid,seg,along,gate,shapes=inputs(e,c,p,s,plc,bp)
    for args in [(p,'road_missing',seg,s,along,shapes,gate),(p,rid,'rdseg_missing',s,along,shapes,gate),(p,rid,seg,s,-1,shapes,gate),(p,rid,seg,s,along,shapes,'gate_missing')]:self.assertTrue(propose(e,c,*args)['blocked'])
    for category,key in [('parcels',p),('sites',s),('roads',rid),('fences',next(iter(e.data['fences'])))]:
      d=e.edited(lambda v:v[category][key].update(locked=True));self.assertTrue(apply(d,c,p,s,plc,bp)['blocked'])
    d=e.edited(lambda v:v['sites'][s].update(access_manual=True));self.assertTrue(apply(d,c,p,s,plc,bp)['blocked'])
    e,c,p,s,plc,bp=fixture(False);d=e.edited(lambda v:v['sites'][s]['access'][1].__setitem__(0,v['sites'][s]['access'][1][0]+.1));self.assertTrue(apply(d,c,p,s,plc,bp)['blocked'])
 def test_future_target_and_previous_reader_are_readonly(self):
    e,c,p,s,plc,bp=fixture();q=apply(e,c,p,s,plc,bp);self.assertFalse(q['blocked'],q['report']);data=q['environment'].to_dict();data['parcels'][p]['extensions'][KEY]['entry_target']['version']='99.0.0';self.assertTrue(EnvironmentDocument(data).read_only)
    old=Path(__file__).resolve().parents[2]/'.local/environment-v1/night-20261025/runtime-before/core/environment.py';scope={'__name__':'previous_reader'};exec(compile(old.read_text(encoding='utf8'),str(old),'exec'),scope);self.assertTrue(scope['EnvironmentDocument'].loads(q['environment'].dumps()).read_only)
 def test_owner_lock_and_unknown_frontage_contract_preserved(self):
    e,c,p,s,plc,bp=fixture();owner=e.data['parcels'][p]['owner_id'];d=e.edited(lambda v:v['villages'][owner].update(locked=True));q=apply(d,c,p,s,plc,bp);self.assertTrue(q['blocked']);self.assertIn(owner,q['report']['reasons'][0])
    e,c,p,s,plc,bp=fixture(False);d=e.edited(lambda v:v['parcels'][p]['extensions'][KEY].update(version='99.0.0'));before=d.dumps();q=apply(d,c,p,s,plc,bp);self.assertTrue(q['blocked']);self.assertEqual(before,q['environment'].dumps())
if __name__=='__main__':unittest.main()
