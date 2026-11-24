from copy import deepcopy
import unittest
from test_road_frontage import setup
from building_creator.application.commands.roads import propose
from building_creator.core.roads import identities
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.frames import point
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.application.commands.parcels import edit


class RoadAuthoring(unittest.TestCase):
    def create(self,e,c,r,**kw):
        return propose(e,c,'',r,'CREATE',position=kw.get('start',[-18,15,.06]),end_position=kw.get('end',[18,15,.06]),width=kw.get('width',4),sidewalk=kw.get('sidewalk',1))
    def test_explicit_new_road_uses_existing_authority_and_old_IDs_are_untouched(self):
        e,c,r,g,v,old=setup();raw=e.dumps();p=self.create(e,c,r);self.assertFalse(p['blocked'],p['report']['reasons']);rid=p['report']['road_id'];q=p['environment']
        self.assertNotEqual(old,rid);self.assertIsNone(p['report']['before']);self.assertEqual(e.data['roads'][old],q.data['roads'][old]);self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),p['city'].dumps())
        self.assertEqual(2,len(q.data['roads']));self.assertEqual(2,len(identities(q.data['roads'][rid],rid)[0]));self.assertEqual(1,len(identities(q.data['roads'][rid],rid)[1]))
        self.assertEqual(q.dumps(),EnvironmentDocument.loads(q.dumps()).dumps());plan=EnvironmentGenerator().generate(q);self.assertTrue(any(x.component['semantic']=='road:'+rid for x in plan.components))
        # Repeating the same request cannot overwrite/duplicate the first road.
        repeated=self.create(q,c,r);self.assertTrue(repeated['blocked']);self.assertEqual(q.dumps(),repeated['environment'].dumps())
        with self.assertRaisesRegex(ValueError,'덮어쓰지'):propose(q,c,rid,r,'CREATE',position=[0,0,0],end_position=[1,0,0],width=4,sidewalk=1)
    def test_owner_frame_and_world_positions_are_explicit_and_locks_are_not_bypassed(self):
        e,c,r,g,v,old=setup();fid=e.data['regions'][r]['frame_id'];e=e.edited(lambda d:d['frames'][fid].update(origin=[12,4,3],yaw=.4));frame=e.data['frames'][fid]
        start,end=point(frame,[-18,15,.06]),point(frame,[18,15,.06]);p=self.create(e,c,r,start=start,end=end);self.assertFalse(p['blocked'],p['report']['reasons']);road=p['report']['after']
        for a,b in zip((start,end),road['points']):
            for actual,wanted in zip(a,point(frame,b)):self.assertAlmostEqual(actual,wanted)
        for key in ('ground_id','owner_id','frame_id'):self.assertEqual(e.data['regions'][r][key],road[key])
        for category,key in (('regions',r),('grounds',g),('villages',v)):
            bad=e.edited(lambda d:d[category][key].update(locked=True))
            with self.assertRaisesRegex(ValueError,'잠금'):self.create(bad,c,r,start=start,end=end)
    def test_degenerate_out_of_range_existing_road_parcel_and_plant_conflicts_block_exact_input(self):
        e,c,r,g,v,old=setup();raw=e.dumps()
        for opts in ({'start':[0,0,0],'end':[0,0,0]},{'start':[-90,15,0]},{'start':[-18,0,0],'end':[18,0,0]},{'width':0},{'sidewalk':-1}):
            p=self.create(e,c,r,**opts);self.assertTrue(p['blocked']);self.assertEqual(raw,p['environment'].dumps())
        q,_,_=edit(e,c,r,None,'CREATE',kind='RECTANGLE',points=[[-5,12],[5,12],[5,18],[-5,18]])
        p=self.create(q,c,r);self.assertTrue(p['blocked']);self.assertEqual(q.dumps(),p['environment'].dumps())
        from building_creator.core.values import digest
        plants={'TREE':[[0,15,0,1.,.37,2,'existing locked tree']]}
        q=e.edited(lambda d:d['vegetation'].__setitem__(g,{'ground_id':g,'frame_id':d['grounds'][g]['frame_id'],'owner_id':v,'density':.01,'seed':42,'layout_version':3,'frozen_points':plants,'layout_hash':digest(plants)}))
        p=self.create(q,c,r);self.assertTrue(p['blocked']);self.assertIn('existing locked tree',' '.join(p['report']['reasons']));self.assertEqual(q.dumps(),p['environment'].dumps())
