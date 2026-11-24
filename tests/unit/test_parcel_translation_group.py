from copy import deepcopy
import unittest
from parcel_group_fixture import fixture
from building_creator.application.commands.parcel_movement import propose
from building_creator.core.city import footprint,CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.fences import layout
from building_creator.core.frames import point

def move(e,c,ids,bps,delta=(.37,0),**kwargs):
    shapes={k:footprint(bp.parameters) for k,bp in bps.items()}
    return propose(e,c,'GROUP','',ids[0] if ids else '',list(delta),shapes,parcel_ids=ids,**kwargs)
class GroupTranslation(unittest.TestCase):
 def test_shared_group_ids_relations_order_and_raw_preserved(self):
    e,c,ids,bps=fixture();fid=next(iter(e.data['fences']));e=e.edited(lambda d:(d['fences'][fid].update(future={'keep':[1]}),d['fences'][fid]['shared']['members'][1].update(future={'keep':[2]})))
    raw=e.dumps();before={k:{p['part_id'] for p in layout(e.data,f)} for k,f in e.data['fences'].items()};q=move(e,c,ids,bps);self.assertFalse(q['blocked'],q['report']);d=q['environment'];self.assertEqual(raw,e.dumps());self.assertEqual(c.data['designs'],q['city'].data['designs']);self.assertEqual(set(e.data['fences']),set(d.data['fences']))
    self.assertEqual(q['environment'].dumps(),move(e,c,list(reversed(ids)),bps)['environment'].dumps());self.assertEqual(q['city'].dumps(),move(e,c,list(reversed(ids)),bps)['city'].dumps())
    for key,f in d.data['fences'].items():
      self.assertEqual(before[key],{p['part_id'] for p in layout(d.data,f)})
      for m in f['shared']['members']:self.assertEqual(d.data['parcels'][m['parcel_id']]['polygon'],m['boundary_snapshot']['polygon'])
    self.assertEqual({'keep':[1]},d.data['fences'][fid]['future']);self.assertEqual({'keep':[2]},d.data['fences'][fid]['shared']['members'][1]['future']);self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps());self.assertEqual(q['city'].dumps(),CityDocument.loads(q['city'].dumps()).dumps())
 def test_unselected_neighbor_single_mode_and_duplicate_selection_block(self):
    e,c,ids,bps=fixture();raw=e.dumps()
    for selected in (ids[:2],ids[1:],ids[:1],ids+[ids[0]]):
      q=move(e,c,selected,bps);self.assertTrue(q['blocked']);self.assertEqual(raw,q['environment'].dumps())
    q=propose(e,c,'PARCEL','',ids[0],[2,0],{k:footprint(v.parameters) for k,v in bps.items()});self.assertTrue(q['blocked']);self.assertIn(ids[1],q['report']['reasons'][0]);self.assertIn('fenc_',q['report']['reasons'][0])
 def test_both_sides_locks_sources_and_attachment_flags_block(self):
    e,c,ids,bps=fixture();fid=next(iter(e.data['fences']));sid=next(iter(e.data['sites']));pid=next(iter(c.data['placements']))
    for flag in ('locked','detached','user_modified','overrides'):
      for category,key in [('parcels',ids[1]),('sites',sid),('fences',fid)]:
        d=e.edited(lambda v:v[category][key].update({flag:True}));self.assertTrue(move(d,c,ids,bps)['blocked'])
      town=c.edited(lambda v:v['placements'][pid].update({flag:True}));self.assertTrue(move(e,town,ids,bps)['blocked'])
    d=e.edited(lambda v:v['fences'][fid]['shared']['members'][1].update(locked=True));self.assertTrue(move(d,c,ids,bps)['blocked']);d=e.edited(lambda v:v['fences'][fid].update(attachments=['unmapped']));self.assertTrue(move(d,c,ids,bps)['blocked'])
 def test_whole_group_independent_gates_frontage_and_unknowns(self):
    e,c,ids,bps=fixture(True);q=move(e,c,ids,bps,(2,0));self.assertFalse(q['blocked'],q['report']);d=q['environment'];self.assertEqual(e.data['roads'],d.data['roads']);self.assertEqual(e.data['vegetation'],d.data['vegetation'])
    for fid,f in e.data['fences'].items():
      self.assertEqual(set(layoutid['part_id'] for layoutid in layout(e.data,f)),set(v['part_id'] for v in layout(d.data,d.data['fences'][fid])))
      self.assertEqual(f.get('gate'),d.data['fences'][fid].get('gate'));self.assertEqual(f['samples'],d.data['fences'][fid]['samples'])
    self.assertEqual(3,len(q['report']['placement_ids']));self.assertEqual(5,len(q['report']['fence_ids']));self.assertEqual(2,len(q['report']['shared_relations']))
 def test_range_manual_stale_and_follow_do_not_guess(self):
    e,c,ids,bps=fixture();sid=next(iter(e.data['sites']))
    for delta in [(100,0),(0,-20),(0,0),(float('inf'),0)]:self.assertTrue(move(e,c,ids,bps,delta)['blocked'])
    self.assertTrue(move(e,c,ids,bps,follow=True)['blocked']);d=e.edited(lambda v:v['sites'][sid].update(access_manual=True));self.assertTrue(move(d,c,ids,bps)['blocked'])
    from building_creator.core.road_frontage import KEY
    # Authored roads use the stable segment binding; road_snapshot is retained
    # historical provenance rather than the active reference in that format.
    d=e.edited(lambda v:v['parcels'][ids[0]]['extensions'][KEY]['binding']['points'][0].__setitem__(0,-43));self.assertTrue(move(d,c,ids,bps)['blocked'])
 def test_world_delta_respects_same_owner_rotated_frame(self):
    e,c,ids,bps=fixture();fid=e.data['parcels'][ids[0]]['frame_id'];e=e.edited(lambda d:d['frames'][fid].update(origin=[100,50,3],yaw=.31));q=move(e,c,ids,bps,(.17,-.23));self.assertFalse(q['blocked'],q['report'])
    for pid in ids:
      a=point(e.data['frames'][fid],e.data['parcels'][pid]['polygon'][0]);b=point(q['environment'].data['frames'][fid],q['environment'].data['parcels'][pid]['polygon'][0]);self.assertAlmostEqual(.17,b[0]-a[0],places=9);self.assertAlmostEqual(-.23,b[1]-a[1],places=9)
 def test_unselected_neighbor_fence_dependency_is_not_rewritten(self):
    from building_creator.core.values import new_id
    from building_creator.application.commands.fences import propose as fence
    e,c,ids,bps=fixture();pid=new_id('parcel');p=deepcopy(e.data['parcels'][ids[-1]])
    p.update(polygon=[[23,5],[37,5],[37,25],[23,25]],point_ids=[new_id('ppt') for _ in range(4)],extensions={})
    e=e.edited(lambda d:d['parcels'].__setitem__(pid,p));q=fence(e,c,pid,'CREATE',omitted=True,sample=lambda p:0);self.assertFalse(q['blocked'],q['report']);e=q['environment'];fid=next(k for k,f in e.data['fences'].items() if f['parcel_id']==pid)
    raw=e.dumps();q=move(e,c,ids,bps,(2,0));self.assertTrue(q['blocked']);self.assertIn(fid,str(q['report']['reasons']));self.assertIn(pid,str(q['report']['reasons']));self.assertEqual(raw,q['environment'].dumps())
if __name__=='__main__':unittest.main()
