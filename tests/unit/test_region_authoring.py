"""Missing region creation/unlink flows on the existing polygon authority."""
from copy import deepcopy
from pathlib import Path
import unittest
from building_creator.application.commands.regions import create,edit
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.regions import cluster,polygon
from building_creator.core.values import new_id
from building_creator.generators.environment import EnvironmentGenerator
from test_regions import fixture,shared

class RegionAuthoring(unittest.TestCase):
 def test_create_concave_region_uses_ground_owner_and_real_parcel_authority(self):
    from building_creator.application.commands.parcels import edit as parcel
    e,c,a,b,v=fixture();gid=e.data['regions'][b]['ground_id'];e=e.edited(lambda d:d['regions'].pop(b));raw=e.dumps();city=c.dumps();g=EnvironmentGenerator();old=g.generate(e)
    points=[[1,-12],[14,-12],[14,12],[8,12],[8,1],[1,1]];d,t,rows=create(e,c,gid,points,'East concave');r=rows[0]['region_id'];self.assertEqual(raw,e.dumps());self.assertEqual(city,t.dumps());self.assertEqual(v,d.data['regions'][r]['owner_id']);self.assertEqual(points,d.data['regions'][r]['polygon'])
    p,_,report=parcel(d,t,r,'','CREATE',points=[[2,-10],[6,-10],[6,-3],[2,-3]])
    self.assertEqual(r,p.data['parcels'][report[0]['parcel_id']]['region_id']);fresh=g.generate(d);self.assertTrue(any(x.component['semantic']=='region:'+r for x in fresh.components));self.assertTrue(all(fresh.by_id[x.component_id].hash==x.hash for x in old.components));self.assertEqual(0,g.metrics['terrain_generated']);self.assertEqual(0,g.metrics['scatter_generated'])
    self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps());self.assertEqual(list(d.data['regions'][r]['point_ids']),[row['point_id'] for row in rows[0]['changes']])
 def test_create_rotated_frame_and_invalid_ownership_range_overlap_are_explicit(self):
    from building_creator.core.frames import point
    e,c,a,b,v=fixture();gid=e.data['regions'][b]['ground_id'];frame=e.data['grounds'][gid]['frame_id'];e=e.edited(lambda d:(d['regions'].pop(b),d['frames'][frame].update(origin=[100,70,2],yaw=.3)))
    local=[[1,-10],[12,-10],[12,10],[1,10]];world=[point(e.data['frames'][frame],p) for p in local];d,_,rows=create(e,c,gid,world);r=rows[0]['region_id']
    for a,b in zip(local,d.data['regions'][r]['polygon']):
      for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=12)
    for target,p in [('NONE',world),(gid,[[0,0],[1,1],[0,1],[1,0]]),(gid,[[1000,0],[1010,0],[1010,10]]),(gid,[point(e.data['frames'][frame],p) for p in [[-10,-10],[-1,-10],[-1,10],[-10,10]]])]:
      raw=e.dumps()
      with self.assertRaises(ValueError):create(e,c,target,p)
      self.assertEqual(raw,e.dumps())
 def test_create_and_unlink_flags_unknowns_and_future_documents_preserved(self):
    e,c,a,b,v=fixture();gid=e.data['regions'][b]['ground_id'];e=e.edited(lambda d:d['regions'].pop(b))
    for flag in ('locked','detached','user_modified','overrides'):
      blocked=e.edited(lambda d:d['villages'][v].update({flag:True}))
      with self.assertRaises(ValueError):create(blocked,c,gid,[[1,-10],[10,-10],[10,10],[1,10]])
    future=e.to_dict();future['version']='99.0.0'
    with self.assertRaises(ValueError):create(EnvironmentDocument(future),c,gid,[[1,-10],[10,-10],[10,10],[1,10]])
    e,c,a,b,v=fixture();e,c=shared(e,c,a,b);pid=e.data['regions'][a]['point_ids'][1];jid=next(j for j,value in e.data['region_junctions'].items() if [a,pid] in value['members']);bad=e.edited(lambda d:d['region_junctions'][jid].update(extensions={'keep':[1]}));raw=bad.dumps()
    with self.assertRaisesRegex(ValueError,jid):edit(bad,c,a,'UNLINK',1,include_neighbors=True,junction_id=jid)
    self.assertEqual(raw,bad.dumps())
    for flag in ('locked','detached','user_modified','overrides'):
      for category,key in [('region_junctions',jid),('regions',b)]:
        blocked=e.edited(lambda d:d[category][key].update({flag:True}))
        with self.assertRaises(ValueError):edit(blocked,c,a,'UNLINK',1,include_neighbors=True,junction_id=jid)
 def test_explicit_single_shared_record_unlink_keeps_coordinates_ids_and_other_links(self):
    e,c,a,b,v=fixture();e,c=shared(e,c,a,b);pid=e.data['regions'][a]['point_ids'][1];jid=next(j for j,value in e.data['region_junctions'].items() if [a,pid] in value['members']);raw=e.dumps()
    with self.assertRaisesRegex(ValueError,'이웃'):edit(e,c,a,'UNLINK',1,junction_id=jid)
    with self.assertRaises(ValueError):edit(e,c,a,'UNLINK',1,include_neighbors=True,junction_id='rjn_missing')
    d,t,report=edit(e,c,a,'UNLINK',1,include_neighbors=True,junction_id=jid)
    self.assertEqual(raw,e.dumps());self.assertEqual(e.data['regions'],d.data['regions']);self.assertEqual(c.dumps(),t.dumps());self.assertNotIn(jid,d.data['region_junctions']);self.assertEqual({(a,pid)},cluster(d.data,(a,pid)));self.assertEqual({a,b},{r['region_id'] for r in report})
    for key,value in e.data['region_junctions'].items():
      if key!=jid:self.assertEqual(value,d.data['region_junctions'][key])
    for category in ('grounds','roads','sites','vegetation','strokes','villages','frames'):self.assertEqual(e.data[category],d.data[category])
 def test_three_member_unlink_preserves_remaining_pair_and_unknown_relation_data(self):
    e,c,a,b,v=fixture();gid=e.data['regions'][a]['ground_id'];e=e.edited(lambda d:d['regions'].clear());ids=[]
    for p in [[[-16,-16],[0,-16],[0,0],[-16,0]],[[0,-16],[16,-16],[16,0],[0,0]],[[-16,0],[0,0],[16,0],[16,16],[-16,16]]]:
      e,c,rows=create(e,c,gid,p);ids.append(rows[0]['region_id'])
    jid=new_id('rjn');members=[[rid,e.data['regions'][rid]['point_ids'][i]] for rid,i in zip(ids,[2,3,1])];e=e.edited(lambda d:d.setdefault('region_junctions',{}).__setitem__(jid,{'members':members,'extensions':{'future':[1]},'opaque':{'x':[2]}}))
    d,t,report=edit(e,c,ids[0],'UNLINK',2,include_neighbors=True,junction_id=jid);value=d.data['region_junctions'][jid]
    self.assertEqual(members[1:],value['members']);self.assertEqual({'future':[1]},value['extensions']);self.assertEqual({'x':[2]},value['opaque']);self.assertEqual(e.data['regions'],d.data['regions']);self.assertEqual(3,len(report));self.assertEqual(set(map(tuple,members[1:])),cluster(d.data,tuple(members[1])))
 def test_explicit_create_initializes_missing_empty_city_pair_only_on_edit(self):
    e,c,a,b,v=fixture();gid=e.data['regions'][b]['ground_id'];e=e.edited(lambda d:d['regions'].pop(b));raw=e.dumps();d,t,_=create(e,None,gid,[[1,-10],[10,-10],[10,10],[1,10]])
    self.assertEqual('1.2.0',t.data['version']);self.assertFalse(t.data['placements']);self.assertEqual(raw,e.dumps())
if __name__=='__main__':unittest.main()
