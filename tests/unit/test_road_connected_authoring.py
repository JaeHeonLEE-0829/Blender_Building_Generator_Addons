from copy import deepcopy
import unittest
from test_road_junctions import fixture
from building_creator.application.commands.roads import propose
from building_creator.core.roads import identities
from building_creator.core.environment import EnvironmentDocument
from building_creator.generators.environment import EnvironmentGenerator,road_mesh
from building_creator.core.road_junctions import project,geometry
from building_creator.core.regions import overlap,area
from building_creator.core.values import digest


class ConnectedRoadAuthoring(unittest.TestCase):
    def setup(self):
        e,c,args=fixture('CROSS');e=e.edited(lambda d:d['roads'].pop(args['road_b']))
        return e,c,args['region_id'],args['road_a'],args['segment_a']

    def create(self,e,c,r,road,segment,kind='CROSS',endpoint='START',start=None,end=None):
        return propose(e,c,'',r,'CREATE',position=start or [0,-24,.06],end_position=end or [0,24,.06],width=4,sidewalk=1,
            connection={'kind':kind,'endpoint':endpoint,'road_id':road,'segment_id':segment,'height':.06})

    def test_atomic_cross_and_both_t_endpoints_use_existing_authority_and_nonoverlapping_top_faces(self):
        for kind,end,start,finish in [('CROSS','START',[0,-24,.06],[0,24,.06]),('T','START',[0,4,.06],[0,24,.06]),('T','END',[0,24,.06],[0,4,.06])]:
            e,c,r,old,seg=self.setup();raw=e.dumps();p=self.create(e,c,r,old,seg,kind,end,start,finish);self.assertFalse(p['blocked'],p['report']['reasons'])
            d=p['environment'];rep=p['report'];new=rep['road_id'];jid=rep['junction_id'];self.assertEqual([new],rep['new_road_ids']);self.assertNotIn(new,rep['before_roads'])
            self.assertEqual({old,new},{m['road_id'] for m in d.data['road_junctions'][jid]['members']});self.assertEqual(2,len(d.data['roads']));self.assertEqual(1,len(d.data['road_junctions']))
            self.assertEqual(identities(e.data['roads'][old],old),identities(d.data['roads'][old],old));self.assertEqual(e.data['roads'][old]['future'],d.data['roads'][old]['future'])
            self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),p['city'].dumps());self.assertEqual(e.data['revision']+1,d.data['revision']);self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
            projected=project(d.data);meshes=[road_mesh(projected[k]) for k in (old,new)]+[geometry(d.data,d.data['road_junctions'][jid])];tops=[]
            for mesh in meshes:
                for face,index in zip(mesh['faces'],mesh['face_materials']):
                    poly=[mesh['vertices'][i][:2] for i in face]
                    if mesh['materials'][index] in ('asphalt','sidewalk') and abs(area(poly))>1e-9:tops.append(poly)
            self.assertTrue(tops)
            for i,a in enumerate(tops):
                for b in tops[i+1:]:self.assertLess(overlap(a,b),1e-7)
            plan=EnvironmentGenerator().generate(d);self.assertTrue(any(x.component['semantic']=='junction:'+jid for x in plan.components))
            repeated=self.create(d,c,r,old,seg,kind,end,start,finish);self.assertTrue(repeated['blocked']);self.assertEqual(d.dumps(),repeated['environment'].dumps())

    def test_wrong_target_segment_parallel_frame_or_lock_never_publish_a_provisional_road(self):
        e,c,r,old,seg=self.setup();raw=e.dumps()
        p=self.create(e,c,r,old,'missing');self.assertTrue(p['blocked']);self.assertIn(old,' '.join(p['report']['reasons']));self.assertEqual(raw,p['environment'].dumps())
        p=self.create(e,c,r,old,seg,start=[-24,12,.06],end=[24,12,.06]);self.assertTrue(p['blocked']);self.assertEqual(raw,p['environment'].dumps())
        with self.assertRaisesRegex(ValueError,'참조'):self.create(e,c,r,'missing',seg)
        for key in ('locked','detached','user_modified'):
            q=e.edited(lambda d:d['roads'][old].update({key:True}));p=self.create(q,c,r,old,seg);self.assertTrue(p['blocked']);self.assertEqual(q.dumps(),p['environment'].dumps())
        from building_creator.application.commands.village import capture,merge
        owner=e.data['regions'][r]['owner_id'];q,t,_,other=merge(e,c,capture(e,c,owner,{}),[128,0,0])
        target=next(k for k,v in q.data['roads'].items() if v['owner_id']==other);target_segment=identities(q.data['roads'][target],target)[1][0]
        p=self.create(q,t,r,target,target_segment);self.assertTrue(p['blocked']);self.assertEqual(q.dumps(),p['environment'].dumps())

    def test_new_road_keeps_creation_plant_conflict_guard_even_with_valid_junction(self):
        e,c,r,old,seg=self.setup();g=e.data['regions'][r]['ground_id'];plants={'TREE':[[0,14,0,1.,.37,2,'preserve new-road tree']]}
        q=e.edited(lambda d:d['vegetation'].__setitem__(g,{'ground_id':g,'frame_id':d['grounds'][g]['frame_id'],'owner_id':d['regions'][r]['owner_id'],'density':.01,'seed':42,'layout_version':3,'frozen_points':plants,'layout_hash':digest(plants)}))
        p=self.create(q,c,r,old,seg);self.assertTrue(p['blocked']);self.assertIn('preserve new-road tree',' '.join(p['report']['reasons']));self.assertEqual(q.dumps(),p['environment'].dumps())

    def test_connected_creation_preserves_nonidentity_frame_and_explicit_world_height(self):
        from building_creator.core.frames import point
        e,c,r,old,seg=self.setup();fid=e.data['regions'][r]['frame_id']
        e=e.edited(lambda d:d['frames'][fid].update(origin=[19,-6,3],yaw=.37));frame=e.data['frames'][fid]
        p=propose(e,c,'',r,'CREATE',position=point(frame,[0,-24,.06]),end_position=point(frame,[0,24,.06]),width=4,sidewalk=1,
            connection={'kind':'CROSS','road_id':old,'segment_id':seg,'height':3.06})
        self.assertFalse(p['blocked'],p['report']['reasons']);road=p['report']['after'];j=p['report']['after_junction']
        self.assertEqual(fid,road['frame_id']);self.assertEqual(e.data['regions'][r]['owner_id'],road['owner_id'])
        for actual,wanted in zip(point(frame,j['center']),[19,-6,3.06]):self.assertAlmostEqual(actual,wanted,places=7)
        self.assertEqual(frame,p['environment'].data['frames'][fid])
