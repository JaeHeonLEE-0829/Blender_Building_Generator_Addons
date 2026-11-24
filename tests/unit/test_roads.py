import unittest
from copy import deepcopy
from test_road_frontage import setup
from building_creator.application.commands.roads import propose
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.application.commands.village import capture,merge,transform
from building_creator.core.roads import identities,KEY,bands,support,validate_shape
from building_creator.core.road_frontage import KEY as FRONTAGE,resolve
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import new_id
from building_creator.generators.environment import EnvironmentGenerator,road_mesh

def run(e,c,r,rd,action,**kw):return propose(e,c,rd,r,action,**kw)

class RoadTests(unittest.TestCase):
    def test_legacy_read_unchanged_and_explicit_promotion_stable_identity(self):
        e,c,r,g,v,rd=setup();raw=e.dumps();a,b=identities(e.data['roads'][rd],rd)
        p=run(e,c,r,rd,'DIMENSIONS',width=5,sidewalk=.5);self.assertFalse(p['blocked'],p['report']['reasons']);q=p['environment'];road=q.data['roads'][rd]
        self.assertEqual('1.7.0',q.data['version']);self.assertEqual((a,b),identities(road,rd));self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),p['city'].dumps());self.assertEqual(q.dumps(),EnvironmentDocument.loads(q.dumps()).dumps());self.assertEqual({'keep':[1,2]},road['future'])
    def test_add_move_grade_delete_ids_and_retired_data(self):
        e,c,r,g,v,rd=setup();p=run(e,c,r,rd,'ADD',insertion='SEGMENT',segment_id=identities(e.data['roads'][rd],rd)[1][0],position=[0,0,0]);self.assertFalse(p['blocked'],p['report']['reasons']);e=p['environment'];a,b=identities(e.data['roads'][rd],rd);pid=a[1];sid=b[1]
        p=run(e,c,r,rd,'MOVE',point_id=pid,position=[0,1,.2]);self.assertFalse(p['blocked'],p['report']['reasons']);self.assertEqual((a,b),identities(p['environment'].data['roads'][rd],rd));e=p['environment']
        p=run(e,c,r,rd,'GRADE',point_id=pid,position=[99,99,.4]);self.assertFalse(p['blocked'],p['report']['reasons']);self.assertEqual([0,1,.4],p['report']['after']['points'][1]);e=p['environment']
        p=run(e,c,r,rd,'DELETE',point_id=pid);self.assertFalse(p['blocked'],p['report']['reasons']);road=p['report']['after'];self.assertEqual([a[0],a[2]],road['point_ids']);self.assertEqual([b[0]],road['segment_ids']);self.assertEqual({'position':[0,1,.4]},road['extensions'][KEY]['retired_points'][pid]);self.assertIn(sid,road['extensions'][KEY]['retired_segments'])
    def test_frontage_safe_unused_endpoint_and_balanced_width(self):
        e,c,r,g,v,rd=setup();e,c,rep=frontage(e,c,r,rd,offset=4,width=12,depth=12);pid=rep[0]['parcel_id'];original=deepcopy(e.data['parcels'][pid]);road=e.data['roads'][rd]
        for opts in ({'action':'DIMENSIONS','width':5,'sidewalk':.5},{'action':'ADD','insertion':'END','position':[29,0,0]}):
            p=run(e,c,r,rd,**opts);self.assertFalse(p['blocked'],p['report']['reasons']);parcel=p['environment'].data['parcels'][pid];front=parcel['extensions'][FRONTAGE]
            self.assertEqual('1.1.0',front['version']);self.assertEqual(original['extensions'][FRONTAGE]['road_snapshot'],front['road_snapshot']);self.assertEqual(0,resolve(p['report']['after'],front));self.assertEqual(original['polygon'],parcel['polygon']);self.assertEqual(pid,p['report']['references'][0]['parcel_id'])
    def test_frontage_unsafe_segment_and_stale_reference_block_exact_documents(self):
        e,c,r,g,v,rd=setup();e,c,rep=frontage(e,c,r,rd,offset=4,width=12,depth=12);a,b=identities(e.data['roads'][rd],rd)
        for opts in ({'action':'DIMENSIONS','width':6,'sidewalk':1},{'action':'MOVE','point_id':a[0],'position':[-27,0,0]},{'action':'GRADE','point_id':a[1],'position':[28,0,1]},{'action':'ADD','insertion':'SEGMENT','segment_id':b[0],'position':[0,0,0]}):
            p=run(e,c,r,rd,**opts);self.assertTrue(p['blocked']);self.assertEqual(e.dumps(),p['environment'].dumps());self.assertEqual(c.dumps(),p['city'].dumps());self.assertIn(rep[0]['parcel_id'],' '.join(p['report']['reasons']))
        e=e.edited(lambda d:d['roads'][rd].update(width=3));p=run(e,c,r,rd,'DIMENSIONS',width=3,sidewalk=1);self.assertTrue(p['blocked'])
    def test_invalid_shapes_bounds_crossing_and_context(self):
        e,c,r,g,v,rd=setup();a,b=identities(e.data['roads'][rd],rd)
        for opts in ({'action':'MOVE','point_id':a[0],'position':[28,0,0]},{'action':'MOVE','point_id':a[0],'position':[-40,0,0]},{'action':'DIMENSIONS','width':0,'sidewalk':1},{'action':'ADD','insertion':'END','position':[-28,0,0]}):
            self.assertTrue(run(e,c,r,rd,**opts)['blocked'])
        with self.assertRaisesRegex(ValueError,'두 제어점'):run(e,c,r,rd,'DELETE',point_id=a[0])
        for cat,key in (('roads',rd),('regions',r),('grounds',g),('villages',v)):
            for flag in ('locked','detached','user_modified','overrides'):
                bad=e.edited(lambda d:d[cat][key].update({flag:True}))
                with self.assertRaisesRegex(ValueError,'잠금'):run(bad,c,r,rd,'DIMENSIONS',width=4,sidewalk=1)
        other=new_id('road');bad=e.edited(lambda d:d['roads'].__setitem__(other,{**d['roads'][rd],'points':[[0,-20,0],[0,20,0]]}));self.assertTrue(run(bad,c,r,rd,'DIMENSIONS',width=4,sidewalk=1)['blocked'])
    def test_miter_and_grade_explicit_triangles(self):
        road={'points':[[-20,0,.06],[0,0,.06],[12,12,1.26]],'width':4,'sidewalk':1,'surface_version':3}
        validate_shape(road)
        for quad in bands(road):
            for p in quad:
                dist,z=support(road,*p[:2]);self.assertLess(dist,1e-7);self.assertAlmostEqual(p[2],z)
        road['points']=[[0,0,0],[10,10,0],[0,10,0],[10,0,0]]
        with self.assertRaisesRegex(ValueError,'자기'):validate_shape(road)
    def test_foreign_extension_and_independent_import_ids(self):
        e,c,r,g,v,rd=setup();p=run(e,c,r,rd,'ADD',insertion='END',position=[29,0,0]);e=p['environment'];ids=identities(e.data['roads'][rd],rd);e,c,reports=frontage(e,c,r,rd,offset=4,width=12,depth=12)
        e=e.edited(lambda d:d['roads'][rd]['extensions'].update(future={'unknown':{'point_id':ids[0][0]}}));preset=capture(e,c,v,{})
        q,u,bps,v2=merge(e,c,preset,[100,20,3],.37);imported=next((k,x) for k,x in q.data['roads'].items() if x['owner_id']==v2);k,road=imported;new=identities(road,k)
        self.assertFalse(set(ids[0]+ids[1])&set(new[0]+new[1]));self.assertEqual(e.data['roads'][rd]['extensions']['future'],road['extensions']['future'])
        parcel=next(x for x in q.data['parcels'].values() if x['owner_id']==v2);self.assertEqual(k,parcel['extensions'][FRONTAGE]['road_id']);self.assertEqual(0,resolve(road,parcel['extensions'][FRONTAGE]));self.assertEqual(road,transform(q,v2,[140,30,8],.7).data['roads'][k])
    def test_terrain_plan_keeps_unrelated_data_and_new_version_remains_editable(self):
        e,c,r,g,v,rd=setup();e=e.edited(lambda d:d['roads'][rd].update(points=[[-24,0,.06],[0,0,.06],[24,0,.06]]));p=run(e,c,r,rd,'GRADE',point_id=identities(e.data['roads'][rd],rd)[0][-1],position=[24,0,.5]);self.assertFalse(p['blocked'],p['report']['reasons']);q=p['environment'];plan=EnvironmentGenerator().generate(q);self.assertTrue(plan.components)
        for cat in ('sites','vegetation','grounds','regions','strokes'):self.assertEqual(e.data[cat],q.data[cat])
        p=run(q,c,r,rd,'DIMENSIONS',width=5,sidewalk=.5);self.assertFalse(p['blocked'],p['report']['reasons'])
    def test_graded_miter_paint_uses_actual_asphalt_planes_and_area(self):
        road={'points':[[-20,0,.06],[0,0,1.06],[12,12,3.06]],'width':4,'sidewalk':1,'surface_version':3}
        geometry=road_mesh(road);role=geometry['materials'].index('marking');count=0
        for face,material in zip(geometry['faces'],geometry['face_materials']):
            if material!=role:continue
            count+=1
            for i in face:
                p=geometry['vertices'][i];self.assertAlmostEqual(support(road,*p[:2])[1]+.008,p[2],places=8)
        self.assertGreaterEqual(count,4)
    def test_retired_id_reuse_and_nonfinite_position_rejected(self):
        e,c,r,g,v,rd=setup();p=run(e,c,r,rd,'ADD',insertion='END',position=[29,0,0]);e=p['environment'];retired=p['report']['point_ids_added'][0];p=run(e,c,r,rd,'DELETE',point_id=retired);e=p['environment']
        with self.assertRaisesRegex(ValueError,'은퇴'):e.edited(lambda d:d['roads'][rd]['point_ids'].__setitem__(0,retired))
        for position in (None,[1,2],[float('nan'),0,0]):
            with self.assertRaisesRegex(ValueError,'유한'):run(e,c,r,rd,'ADD',position=position,insertion='END')

if __name__=='__main__':unittest.main()
