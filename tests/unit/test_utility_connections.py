from copy import deepcopy
import math,unittest
from building_creator.core.utility_connections import create,layout,endpoint,segment_distance
from building_creator.generators.utility_wires import geometry

def fixture(kind='POLE_KR',stations=(35,41)):
    from test_road_signs import fixture as roads_fixture
    from building_creator.application.commands.facilities import propose
    from building_creator.core.facility_surface import bind
    from building_creator.generators.environment import road_mesh
    e,c,r,roads,_,_=roads_fixture();road=e.data['roads'][roads[0]];g=road_mesh(road);triangles=[[g['vertices'][i] for i in f] for f,mi in zip(g['faces'],g['face_materials']) if g['materials'][mi]=='sidewalk'];ids=[]
    for station in stations:
        b=bind(e.data,e.data['regions'][r],roads[0],road['segment_ids'][0],side='RIGHT',station=station,inset=2,facing='OPPOSITE');q=propose(e,c,r,'CREATE',kind=kind,surface_binding=b,surface_triangles=triangles)
        if q['blocked']:raise ValueError(q['report']['reasons'])
        e=q['environment'];ids.append(q['report']['facility_id'])
    return e,c,ids

class UtilityConnectionTests(unittest.TestCase):
    def test_four_curves_exact_terminal_ids_32_segments_determinism_no_document_mutation(self):
        for kind in ('POLE_KR','POLE_JP'):
            e,_,ids=fixture(kind);before=e.dumps();v=create(e.data,*ids);curves=layout(e.data,v);g=geometry(e.data,v);other=create(e.data,*ids)
            self.assertEqual(before,e.dumps());self.assertEqual(4,len(g));self.assertEqual(['PHASE_A','PHASE_B','PHASE_C','TELECOM'],[x['channel'] for x in g]);self.assertNotEqual(v['span_id'],other['span_id']);self.assertEqual([x['points'] for x in curves],[x['points'] for x in layout(e.data,other)])
            for i,item in enumerate(g):
                self.assertEqual('ENV_CURVE',item['kind']);self.assertEqual(32,item['segments']);self.assertEqual(33,len(item['points']));self.assertEqual(v['endpoint_binding'][0]['ports'][i]['position'],item['points'][0]);self.assertEqual(v['endpoint_binding'][1]['ports'][i]['position'],item['points'][-1]);self.assertAlmostEqual((item['points'][0][2]+item['points'][-1][2])/2-.6,item['points'][16][2]);self.assertEqual(curves[i]['asset']['ports'][1]['transform']['position'][0],math.dist(item['points'][0][:2],item['points'][-1][:2]))

    def test_stale_pose_frame_ownership_and_exact_port_identity_block(self):
        e,_,ids=fixture();v=create(e.data,*ids)
        for mode in ('pose','frame','owner','content'):
            d=e.to_dict();f=d['facilities'][ids[1]]
            if mode=='pose':f['position'][0]+=.001
            elif mode=='frame':d['frames'][f['frame_id']]['origin'][0]+=.1
            elif mode=='owner':f['owner_id']='vlg_wrong'
            else:f['asset_binding']['content_hash']='0'*64
            with self.subTest(mode=mode),self.assertRaises(ValueError):layout(d,v)
        bad=deepcopy(v);bad['channels']['PHASE_A']['source_port_id']=bad['channels']['PHASE_B']['source_port_id']
        with self.assertRaisesRegex(ValueError,'포트'):layout(e.data,bad)
        bad=deepcopy(v);bad['endpoint_binding'][0]['provider']={'keep':[8]};bad['extension_provider']={'keep':[4]};before=deepcopy(bad);layout(e.data,bad);self.assertEqual(before,bad)

    def test_crossed_phases_pole_orientation_numeric_and_same_pole_fail_explicitly(self):
        e,_,ids=fixture()
        for angle,reason in ((math.pi,'교차'),(math.pi/2,'가로대')):
            d=e.to_dict();d['facilities'][ids[1]]['yaw']+=angle
            with self.subTest(angle=angle),self.assertRaisesRegex(ValueError,reason):create(d,*ids)
        for sag in (.09,2.1,float('nan'),'0.6'):
            with self.subTest(sag=sag),self.assertRaisesRegex(ValueError,'처짐'):create(e.data,*ids,sag=sag)
        with self.assertRaisesRegex(ValueError,'통과 여유'):create(e.data,*ids,clearance={'ground':4.4,'road':5.5})
        with self.assertRaisesRegex(ValueError,'서로 다른'):create(e.data,ids[0],ids[0])

    def test_finite_segment_clearance_handles_intersection_parallel_and_skew(self):
        cases=[(([0,0,0],[1,0,0],[.5,-1,0],[.5,1,0]),0),(([0,0,0],[1,0,0],[0,2,0],[1,2,0]),2),(([0,0,0],[1,0,0],[2,1,1],[2,1,2]),math.sqrt(3))]
        for (a,b,c,d),expected in cases:
            self.assertAlmostEqual(expected,segment_distance(a,b,c,d));self.assertAlmostEqual(expected,segment_distance(c,d,a,b))
