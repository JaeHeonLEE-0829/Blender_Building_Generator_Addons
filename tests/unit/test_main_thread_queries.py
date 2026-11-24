import threading,time,unittest,uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from building_creator.application.services.main_thread_queries import MainThreadQueries
from building_creator.application.services.transaction import Cancelled


class MainThreadQueryTests(unittest.TestCase):
    def drive(self, bridge, future, handler):
        deadline=time.monotonic()+10
        while not future.done() and time.monotonic()<deadline:
            bridge.drain(handler);time.sleep(.001)
        return future.result(timeout=1)

    def test_order_exact_values_and_owner_thread_are_preserved(self):
        bridge=MainThreadQueries();self.addCleanup(bridge.close)
        owner=threading.get_ident();calls=[];fence={'ground_id':'g','frame_id':'f'}
        def handler(g,f,points):
            self.assertEqual(owner,threading.get_ident());calls.append((g,f,points))
            return [p[0]+p[1] for p in points]
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(bridge.many,fence,[[1,.25],[8,-.125]])
            self.assertEqual([1.25,7.875],self.drive(bridge,future,handler))
        self.assertEqual([('g','f',((1,.25),(8,-.125)))],calls)

    def test_cancel_and_close_refuse_waiting_and_late_queries(self):
        stop=threading.Event();bridge=MainThreadQueries(stop.is_set)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(bridge,{'ground_id':'g','frame_id':'f'},[0,0])
            stop.set()
            with self.assertRaises(Cancelled):future.result(timeout=2)
        bridge.close()
        with self.assertRaises(Cancelled):bridge.drain(lambda *a:self.fail('Late native query'))
        with self.assertRaises(Cancelled):bridge({'ground_id':'g','frame_id':'f'},[0,0])
        self.assertTrue(bridge.requests.empty())

    def test_native_query_error_is_transferred_without_replacement(self):
        bridge=MainThreadQueries();self.addCleanup(bridge.close)
        def broken(*args):raise ValueError('actual support absent')
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(bridge,{'ground_id':'g','frame_id':'f'},[0,0])
            with self.assertRaisesRegex(ValueError,'actual support absent'):self.drive(bridge,future,broken)

    def test_pure_extraction_and_batched_support_keep_exact_proposal(self):
        from test_fence_topology import split_fixture
        from building_creator.application.commands.parcels import edit
        from building_creator.application.services.parcel_proposal import compute
        from building_creator.core.frames import point
        e,c,pid,sid,cut=split_fixture();parcel=e.data['parcels'][pid];poly=parcel['polygon'];edges=[];y=cut[0][1]
        for i,(a,b) in enumerate(zip(poly,poly[1:]+poly[:1])):
            if min(a[1],b[1])<y<max(a[1],b[1]):edges.append((i+1,(y-a[1])/(b[1]-a[1])))
        self.assertEqual(2,len(edges));values={'parcel_operation':'SPLIT','parcel_selection_id':pid,'region_selection_id':parcel['region_id'],'parcel_shape':'RECTANGLE','parcel_index':1,'parcel_position':(0,0),'parcel_name':'필지','parcel_merge_selection_id':'','parcel_cut_edge_a':edges[0][0],'parcel_cut_t_a':edges[0][1],'parcel_cut_edge_b':edges[1][0],'parcel_cut_t_b':edges[1][1]}
        world=[point(e.data['frames'][parcel['frame_id']],q) for q in cut]
        # The order of the explicitly specified endpoints matches the original
        # edge traversal, without changing generated IDs to hide a difference.
        world=[]
        for edge,t in edges:
            a,b=poly[edge-1],poly[edge%len(poly)];world.append(point(e.data['frames'][parcel['frame_id']],[a[i]+t*(b[i]-a[i]) for i in (0,1)]))
        def identities():return iter(uuid.UUID(int=9000+i) for i in range(1000))
        with patch('uuid.uuid4',side_effect=identities()):expected=edit(e,c,parcel['region_id'],pid,'SPLIT',cut=world,sample=lambda f,q:0)
        queries=[]
        class Batch:
            def many(self,f,points):queries.append(points);return [0 for p in points]
        with patch('uuid.uuid4',side_effect=identities()):actual=compute(e,c,values,sample=Batch())
        self.assertEqual(expected[0].dumps(),actual[0].dumps());self.assertEqual(expected[1].dumps(),actual[1].dumps());self.assertEqual(expected[2],actual[2]);self.assertTrue(queries)
