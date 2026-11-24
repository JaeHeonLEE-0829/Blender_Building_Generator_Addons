import unittest,math
from copy import deepcopy
from test_parcels import fixture
from building_creator.core.values import new_id
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.road_frontage import KEY,candidates
from building_creator.core.frames import point
from building_creator.application.commands.road_frontage import propose
from building_creator.application.commands.village import capture,merge,transform,group_existing
from building_creator.application.commands.parcels import edit
from building_creator.generators.environment import EnvironmentGenerator,hillside

def setup():
    e,c,r,g,v=fixture();rid=new_id('road');fid=e.data['grounds'][g]['frame_id']
    e=e.edited(lambda d:d['roads'].__setitem__(rid,{'ground_id':g,'owner_id':v,'frame_id':fid,'points':[[-28,0,0],[28,0,0]],'width':4,'sidewalk':1,'blend':1,'future':{'keep':[1,2]}}))
    return e,c,r,g,v,rid

class FrontageTests(unittest.TestCase):
    def test_explicit_selection_and_candidate_dimensions_directions(self):
        e,c,r,g,v,road=setup();raw=e.dumps()
        for side in ('LEFT','RIGHT'):
            d,t,rep=propose(e,c,r,road,side=side,offset=8,count=2,width=16,depth=12,gap=2,setback=2,entry_angle=20)
            self.assertEqual(2,len(rep));self.assertFalse(any(a['reasons'] for a in rep));self.assertEqual(2,len(d.data['parcels']))
            for p in d.data['parcels'].values():
                self.assertEqual((g,v),(p['ground_id'],p['owner_id']));self.assertEqual(road,p['extensions'][KEY]['road_id'])
                self.assertAlmostEqual(16,math.dist(p['polygon'][0],p['polygon'][1]));self.assertAlmostEqual(12,math.dist(p['polygon'][1],p['polygon'][2]))
            for k in ('grounds','roads','sites','vegetation','strokes','regions'):self.assertEqual(e.data[k],d.data[k])
            self.assertEqual(c.dumps(),t.dumps())
        self.assertEqual(raw,e.dumps())
        for region,rd in (('missing',road),(r,'missing')):
            with self.assertRaisesRegex(ValueError,'명시'):propose(e,c,region,rd)

    def test_all_candidates_report_no_silent_skip_and_repeat_blocks(self):
        e,c,r,g,v,road=setup();d,t,rep=propose(e,c,r,road,offset=2,count=3,width=24)
        self.assertEqual(3,len(rep));self.assertFalse(rep[0]['reasons']);self.assertTrue(rep[1]['reasons'] or rep[2]['reasons']);self.assertEqual(e.dumps(),d.dumps())
        d,t,rep=propose(e,c,r,road,offset=2,width=16);old=d.dumps();q,_,report=propose(d,t,r,road,offset=2,width=16)
        self.assertTrue(report[0]['reasons']);self.assertEqual(old,q.dumps());self.assertEqual(1,len(q.data['parcels']))

    def test_multi_segment_corner_reversal_and_degenerate_inputs(self):
        e,c,r,g,v,road=setup();e=e.edited(lambda d:d['roads'][road].update(points=[[-24,0,0],[0,0,0],[0,24,0]]))
        d,t,rep=propose(e,c,r,road,first=1,last=2,offset=2,width=12,depth=12,setback=1)
        self.assertEqual(2,len(rep));self.assertTrue(all(x['reasons'] for x in rep));self.assertEqual(e.dumps(),d.dumps())
        d,t,rep=propose(e,c,r,road,first=1,last=2,side='RIGHT',offset=2,width=12,depth=8)
        self.assertEqual(2,len(rep));self.assertFalse(any(x['reasons'] for x in rep))
        for opts in ({'first':0},{'last':4},{'count':0},{'depth':0},{'entry_angle':81},{'width':float('nan')},{'offset':-1}):
            with self.assertRaises(ValueError):propose(e,c,r,road,**opts)

    def test_region_road_setback_ground_and_entry_outside_reasons(self):
        e,c,r,g,v,road=setup()
        for opts in ({'boundary_setback':25},{'depth':50},{'entry_angle':80,'setback':10,'offset':40,'width':4}):
            d,t,rep=propose(e,c,r,road,**opts);self.assertTrue(rep[0]['reasons']);self.assertEqual(e.dumps(),d.dumps())
        # Another road through a candidate must block, including its sidewalk.
        other=new_id('road');e=e.edited(lambda d:d['roads'].__setitem__(other,{**d['roads'][road],'points':[[-20,10,0],[20,10,0]]}))
        _,_,rep=propose(e,c,r,road);self.assertTrue(any('도로' in s for s in rep[0]['reasons']))

    def test_locks_ownership_and_protected_site(self):
        e,c,r,g,v,road=setup()
        for cat,key in (('roads',road),('regions',r),('grounds',g),('villages',v)):
            for flag in ('locked','detached','user_modified','overrides'):
                bad=e.edited(lambda d:d[cat][key].update({flag:True}))
                with self.assertRaisesRegex(ValueError,'잠금|사용자'):propose(bad,c,r,road)
        fid=new_id('frame');other=new_id('road');gid=new_id('gnd')
        bad=e.edited(lambda d:(d['frames'].__setitem__(fid,{'owner_id':d['environment_id'],'origin':[0,0,0],'yaw':0}),d['grounds'].__setitem__(gid,{**d['grounds'][g],'owner_id':d['environment_id'],'frame_id':fid}),d['roads'].__setitem__(other,{**d['roads'][road],'owner_id':d['environment_id'],'frame_id':fid,'ground_id':gid})))
        with self.assertRaisesRegex(ValueError,'일치'):propose(bad,c,r,other)
        sid=new_id('site');e=e.edited(lambda d:d['sites'].__setitem__(sid,{'ground_id':g,'owner_id':v,'frame_id':d['grounds'][g]['frame_id'],'polygon':[[-26,5],[-18,5],[-18,13],[-26,13]],'height':0,'blend':1}))
        _,_,rep=propose(e,c,r,road,width=16);self.assertTrue(any('대지' in x for x in rep[0]['reasons']))

    def test_read_roundtrip_opaque_data_independent_import_and_frame(self):
        e,c,r,g,v,road=setup();d,t,rep=propose(e,c,r,road,offset=4,width=16)
        p=rep[0]['parcel_id'];d=d.edited(lambda x:x['parcels'][p]['extensions'].update(future={'nested':[1,True]}))
        self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps());preset=capture(d,t,v,{})
        q,u,bps,v2=merge(d,t,preset,[100,20,3],.37);imported=next(p for p in q.data['parcels'].values() if p['owner_id']==v2)
        self.assertNotEqual(road,imported['extensions'][KEY]['road_id']);self.assertIn(imported['extensions'][KEY]['road_id'],q.data['roads'])
        self.assertEqual({'nested':[1,True]},imported['extensions']['future']);self.assertFalse(set(imported['point_ids'])&set(d.data['parcels'][p]['point_ids']))
        moved=transform(q,v2,[150,50,7],.8);self.assertEqual(imported,[p for p in moved.data['parcels'].values() if p['owner_id']==v2][0])

    def test_legacy_on_explicit_generation_only_and_group_rebase(self):
        e=hillside(size=64,road=True);raw=e.dumps();r=next(iter(e.data['regions']));road=next(iter(e.data['roads']))
        d,c,rep=propose(e,None,r,road,offset=3,width=10,depth=8);self.assertFalse(rep[0]['reasons']);self.assertEqual(raw,e.dumps());self.assertEqual('1.5.0',d.data['version'])
        q,u,v=group_existing(d,c,'A',pivot=[4,3,0]);old=rep[0]['after']['extensions'][KEY];new=next(iter(q.data['parcels'].values()))['extensions'][KEY]
        self.assertEqual(point({'owner_id':v,'origin':[4,3,0],'yaw':0},old['entry']['front'],inverse=True),new['entry']['front'])

    def test_plan_physical_unchanged_and_edit_split_merge_keep_reference(self):
        e,c,r,g,v,road=setup();gen=EnvironmentGenerator();before=gen.generate(e);d,t,rep=propose(e,c,r,road,offset=4,width=16,depth=14)
        after=gen.generate(d)
        for entry in before.components:self.assertEqual(entry.hash,after.by_id[entry.component_id].hash)
        p=rep[0]['parcel_id'];poly=d.data['parcels'][p]['polygon'];cut=[[(a[i]+b[i])/2 for i in (0,1)] for a,b in ((poly[0],poly[1]),(poly[2],poly[3]))]
        q,u,reports=edit(d,t,r,p,'SPLIT',cut=cut);other=next(k for k in q.data['parcels'] if k!=p)
        q,u,_=edit(q,u,r,p,'MERGE',merge_id=other);self.assertEqual(d.data['parcels'][p]['extensions'],q.data['parcels'][p]['extensions'])
        old=deepcopy(q.data['parcels']);q=q.edited(lambda x:x['roads'][road].update(width=3))
        self.assertEqual(old,q.data['parcels'])
        with self.assertRaisesRegex(ValueError,'참조'):q.edited(lambda x:x['roads'].pop(road))

if __name__=='__main__':unittest.main()
