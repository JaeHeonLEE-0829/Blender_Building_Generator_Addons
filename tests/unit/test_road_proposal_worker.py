from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import threading,time,unittest,uuid
from unittest.mock import patch
from building_creator.core.ground_projection import GroundProjection
from building_creator.application.services.road_proposal import compute,contacts,protected_contacts,QueriedSurface
from building_creator.application.services.main_thread_queries import MainThreadQueries
from building_creator.application.services.transaction import Cancelled


class RoadProposalWorkerTests(unittest.TestCase):
    def test_exact_coverage_keeps_small_holes_outside_and_downward_faces_blocked(self):
        h=.00025;v=[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0],[-h,-h,0],[h,-h,0],[h,h,0],[-h,h,0]]
        faces=[t for a,b,c,d in ((0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)) for t in ((a,b,c),(a,c,d))]
        poly=[[-.2,-.2],[.2,-.2],[.2,.2],[-.2,.2]]
        for offset in (0,6500.375):
            vertices=[[x+offset,y-offset,z] for x,y,z in v];query=[[x+offset,y-offset] for x,y in poly]
            with self.assertRaisesRegex(ValueError,'빈 공간'):GroundProjection(vertices,faces).covered(query)
            complete=GroundProjection(vertices,[*faces,[4,5,6],[4,6,7]]);complete.covered(query)
            with self.assertRaises(ValueError):complete.covered([[offset+2,2-offset],[offset+3,2-offset],[offset+3,3-offset]])
            with self.assertRaises(ValueError):GroundProjection(vertices,[list(reversed(t)) for t in faces]).covered(query)
            self.assertTrue(complete.contact_points(query));self.assertTrue(complete.support_triangles(query))

    def test_extracted_existing_command_keeps_document_report_ids_and_unknown_data(self):
        from test_road_frontage import setup
        from building_creator.application.commands.roads import propose
        e,c,r,g,v,rd=setup();raw=e.dumps()
        values={'road_selection_id':rd,'road_region_id':r,'road_action':'DIMENSIONS','road_point_id':'','road_segment_id':'','road_insertion':'END','road_position':(0,0,0),'road_edit_width':5,'road_edit_sidewalk':.5,'road_end_position':(1,0,0),'road_connection':'NONE','road_connect_target_id':'','road_connect_segment_id':'','road_connect_height':0,'road_lane_count':2,'road_lane_forward':1,'road_lane_side':'RIGHT','road_handle_start':(0,0,0),'road_handle_end':(0,0,0)}
        identities=lambda:iter(uuid.UUID(int=15000+i) for i in range(100))
        with patch('uuid.uuid4',side_effect=identities()):expected=propose(e,c,rd,r,'DIMENSIONS',width=5,sidewalk=.5)
        with patch('uuid.uuid4',side_effect=identities()):actual=compute(e,c,values)
        for key in ('environment','city'):self.assertEqual(expected[key].dumps(),actual[key].dumps())
        self.assertEqual(expected['report'],actual['report']);self.assertEqual(raw,e.dumps())

    def test_worker_coverage_uses_ordered_native_values_and_refuses_late_queries(self):
        owner=threading.get_ident();bridge=MainThreadQueries();projection=GroundProjection([[-20,-20,-.06],[20,-20,-.06],[20,20,-.06],[-20,20,-.06]],[[0,1,2],[0,2,3]])
        doc=SimpleNamespace(data={'frames':{'f':{'origin':[0,0,0],'yaw':0}},'grounds':{'g':{'kind':'TERRAIN'}},'sites':{},'roads':{},'parcels':{}})
        road={'points':[[-8,0,0],[8,0,0]],'width':4,'sidewalk':1,'frame_id':'f','ground_id':'g'};report={'road_id':'r','after':road};calls=[]
        def handler(stage,gid,points):
            self.assertEqual(owner,threading.get_ident());self.assertEqual(('NEW','g'),(stage,gid));calls.append(points);return [-.06]*len(points)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(contacts,doc,report,QueriedSurface(projection,bridge,'NEW','g'));deadline=time.monotonic()+5
            while not future.done() and time.monotonic()<deadline:bridge.drain(handler);time.sleep(.001)
            future.result(timeout=1)
        self.assertTrue(calls);self.assertTrue(all(isinstance(p,tuple) for batch in calls for p in batch))
        bridge.close()
        with self.assertRaises(Cancelled):bridge.values('NEW','g',[[0,0]])

    def test_missing_height_response_never_becomes_successful_support(self):
        class Missing:
            def covered(self,p):pass
            def contact_points(self,p):return {(0,0)}
            def many(self,p):return []
        doc=SimpleNamespace(data={'frames':{'f':{'origin':[0,0,0],'yaw':0}}})
        report={'after':{'points':[[-2,0,0],[2,0,0]],'width':4,'sidewalk':1,'frame_id':'f'}}
        with self.assertRaisesRegex(ValueError,'응답이 누락'):contacts(doc,report,Missing())
