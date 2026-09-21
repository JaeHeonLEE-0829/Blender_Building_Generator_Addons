from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.generators.mep.network import solve_network,graph_from_polylines
from building_creator.generators.mep.routing import blocked


class MEPNetworkTests(unittest.TestCase):
    def test_real_branch_has_degree_three_and_bends_do_not(self):
        result=solve_network([0,0,0],[10,0,0],junctions=[{'id':'tee','position':[5,0,0]}],
            branches=[{'id':'tap','junction_id':'tee','end':[5,3,2]}])
        graph=result['graph']
        self.assertEqual([graph['nodes'].index([5,0,0])],graph['junctions'])
        self.assertEqual(2,len(graph['trunk']))
        self.assertEqual(2,len(graph['branches']['tap']))
        self.assertEqual(3,len(graph['ports']))
        bent=solve_network([0,0,0],[4,3,2])
        self.assertEqual([],bent['graph']['junctions'])
        self.assertEqual({},bent['graph']['branches'])

    def test_shared_trunk_edges_are_deduplicated_and_order_stable(self):
        junctions=[{'id':'tee','position':[5,0,0]}]
        branches=[{'id':'one','junction_id':'tee','end':[8,3,0]},
                  {'id':'two','junction_id':'tee','end':[8,-3,0]}]
        result=solve_network([0,0,0],[10,0,0],junctions=junctions,branches=branches)
        self.assertEqual(result,solve_network([0,0,0],[10,0,0],junctions=junctions,branches=branches[::-1]))
        graph=result['graph']
        self.assertEqual(len(graph['edges']),len({tuple(edge) for edge in graph['edges']}))
        self.assertTrue(set(graph['trunk'])&set(graph['branches']['one'])&set(graph['branches']['two']))
        self.assertEqual([graph['nodes'].index([8,0,0])],graph['junctions'])

    def test_obstacles_and_pins_are_respected(self):
        obstacles=[([2,-.5,-.5],[3,.5,.5])]
        result=solve_network([0,0,0],[5,0,0],pins=[[1,2,0]],obstacles=obstacles)
        points=result['polylines'][0]['points']
        self.assertIn([1,2,0],points)
        self.assertTrue(all(not blocked(a,b,obstacles,.06) for a,b in zip(points,points[1:])))

    def test_invalid_references_and_budgets_fail_closed(self):
        for kwargs in ({'branches':[{'junction_id':'missing','end':[2,2,2]}]},
                       {'junctions':[{'id':'x','position':[1,0,0]},{'id':'x','position':[2,0,0]}]},
                       {'branches':[{}]*257},{'clearance':-1}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                solve_network([0,0,0],[5,0,0],**kwargs)

    def test_custom_router_and_post_route_endpoint_stubs(self):
        calls=[]
        def router(a,b):
            calls.append((a,b))
            return [a,(b[0],a[1],a[2]),(b[0],b[1],a[2]),b]
        result=solve_network([0,0,0],[5,0,0],pins=[[1,2,0]],router=router)
        self.assertEqual(2,len(calls))
        paths=result['polylines']
        paths[0]['points'].insert(0,[-1,0,0])
        rebuilt=graph_from_polylines(paths)
        source=rebuilt['graph']['ports'][0]['node']
        self.assertEqual([-1,0,0],rebuilt['graph']['nodes'][source])
        self.assertEqual([],rebuilt['graph']['junctions'])

    def test_diagonal_stubs_crossings_and_skew_segments(self):
        paths=[{'id':'trunk','kind':'TRUNK','points':[[-1,-1,0],[0,0,0],[2,2,0]]},
               {'id':'cross','kind':'BRANCH','points':[[0,2,0],[2,0,0]]},
               {'id':'skew','kind':'BRANCH','points':[[0,2,1],[2,0,1]]}]
        graph=graph_from_polylines(paths)['graph']
        crossing=graph['nodes'].index([1,1,0])
        self.assertEqual([crossing],graph['junctions'])
        self.assertNotIn([1,1,1],graph['nodes'])
        self.assertEqual(4,sum(crossing in edge for edge in graph['edges']))

    def test_diagonal_collinear_overlap_deduplicates_without_false_splits(self):
        paths=[{'id':'trunk','kind':'TRUNK','points':[[0,0,0],[4,4,4]]},
               {'id':'overlap','kind':'BRANCH','points':[[2,2,2],[4,4,4]]},
               {'id':'off_line','kind':'BRANCH','points':[[1,2,1],[1,3,1]]}]
        graph=graph_from_polylines(paths)['graph']
        self.assertEqual(3,len(graph['edges']))
        self.assertEqual(2,len(graph['trunk']))
        self.assertEqual(1,len(graph['branches']['overlap']))
        self.assertEqual([],graph['junctions'])


if __name__=='__main__':
    unittest.main()
