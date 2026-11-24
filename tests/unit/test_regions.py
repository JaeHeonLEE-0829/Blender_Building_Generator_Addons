import unittest
from copy import deepcopy
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.core.city import CityDocument
from building_creator.core.values import new_id
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.regions import polygon,cluster,world
from building_creator.application.commands.regions import edit
from building_creator.application.commands.village import group_existing,capture,merge,transform,remove

def fixture():
    e=hillside(size=32,road=False);g=next(iter(e.data['grounds']));a,b=new_id('region'),new_id('region')
    e=e.edited(lambda d:(d['grounds'][g].update(slope=[0,0],amplitude=0),d.update(regions={a:{'ground_id':g,'kind':'RESIDENTIAL','bounds':[-16,-16,0,16],'name':'West','future':{'x':[1,2]}},b:{'ground_id':g,'kind':'RESIDENTIAL','bounds':[0,-16,16,16],'name':'East'}})))
    e,c,v=group_existing(e,CityDocument(),'A',pivot=[0,0,0]);return e,c,a,b,v

def shared(e,c,a,b):
    for i in (1,2):e,c,_=edit(e,c,a,'SNAP',i,target=b,include_neighbors=True)
    return e,c

class RegionTests(unittest.TestCase):
    def test_small_crossings_and_internal_village_deletion_are_safe(self):
        from building_creator.core.regions import meet
        self.assertTrue(meet([0,0],[.01,.01],[0,.01],[.01,0]))
        e,c,a,b,v=fixture();e,c=shared(e,c,a,b);desired,town,_=remove(e,c,v)
        self.assertFalse(desired.data['region_junctions']);self.assertFalse(desired.data['regions'])
    def test_legacy_read_is_lossless_and_explicit_polygon_version_is_forward_safe(self):
        e,c,a,b,v=fixture();raw=e.dumps();self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        d,t,report=edit(e,c,a,'ADD',0,[-8,-16]);self.assertEqual('1.4.0',d.data['version']);self.assertEqual(5,len(polygon(d.data['regions'][a])))
        self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),t.dumps());self.assertEqual(e.data['regions'][a]['future'],d.data['regions'][a]['future'])
        future=d.to_dict();future['version']='99.0.0';self.assertTrue(EnvironmentDocument(future).read_only)

    def test_shared_vertex_and_segment_add_move_delete_preserve_surviving_ids(self):
        e,c,a,b,v=fixture();e,c=shared(e,c,a,b);ids=deepcopy({r:e.data['regions'][r]['point_ids'] for r in (a,b)})
        d,c,report=edit(e,c,a,'ADD',1,[0,0],include_neighbors=True);self.assertEqual(2,len(report))
        pid=d.data['regions'][a]['point_ids'][2];members=cluster(d.data,(a,pid));self.assertEqual(2,len(members))
        d,c,_=edit(d,c,a,'MOVE',2,[2,0],include_neighbors=True)
        self.assertTrue(all(world(d.data,*m)==[2,0] for m in members))
        d,c,_=edit(d,c,a,'DELETE',2,include_neighbors=True)
        for r in (a,b):self.assertEqual(ids[r],d.data['regions'][r]['point_ids'])

    def test_snap_to_edge_inserts_neighbor_point_with_explicit_permission(self):
        e,c,a,b,v=fixture();e,c,_=edit(e,c,a,'ADD',1,[0,0])
        with self.assertRaisesRegex(ValueError,'이웃'):edit(e,c,a,'SNAP',2,target=b)
        d,_,report=edit(e,c,a,'SNAP',2,target=b,include_neighbors=True)
        self.assertEqual(2,len(report));self.assertEqual(5,len(d.data['regions'][b]['polygon']))

    def test_invalid_self_crossing_degenerate_outside_and_new_overlap_block(self):
        e,c,a,b,v=fixture();raw=e.dumps()
        for op,i,pos in (('MOVE',0,[1,0]),('MOVE',0,[-100,0]),('ADD',0,[-16,-16]),('MOVE',1,[-16,16])):
            with self.assertRaises(ValueError):edit(e,c,a,op,i,pos)
        e,c,_=edit(e,c,a,'DELETE',0)
        with self.assertRaises(ValueError):edit(e,c,a,'DELETE',0)
        old,c,a,b,v=fixture()
        with self.assertRaisesRegex(ValueError,'소유권'):edit(old,c,a,'MOVE',1,[2,-15])

    def test_locked_detached_neighbor_and_village_never_change(self):
        e,c,a,b,v=fixture();e,c=shared(e,c,a,b)
        for attr in ('locked','detached'):
            bad=e.edited(lambda d:d['regions'][b].update({attr:True}));raw=bad.dumps()
            with self.assertRaises(ValueError):edit(bad,c,a,'MOVE',1,[1,-15],include_neighbors=True)
            self.assertEqual(raw,bad.dumps())
        with self.assertRaises(ValueError):edit(e,c,a,'MOVE',1,[1,-15])

    def test_boundary_only_plan_changes_reuse_all_physical_components(self):
        e,c,a,b,v=fixture();g=EnvironmentGenerator();p=g.generate(e)
        d,_,_=edit(e,c,a,'ADD',0,[-8,-16]);q=g.generate(d)
        self.assertEqual(0,g.metrics['terrain_generated']);self.assertEqual(0,g.metrics['scatter_generated'])
        self.assertTrue(all(q.by_id[x.component_id].hash==x.hash for x in p.components))
        for category in ('grounds','sites','roads','vegetation','strokes'):self.assertEqual(e.data[category],d.data[category])

    def test_internal_preset_topology_forks_but_does_not_connect_imports(self):
        e,c,a,b,v=fixture();e,c=shared(e,c,a,b);p=capture(e,c,v,{})
        d,t,designs,v2=merge(e,c,p,[100,0,0]);self.assertEqual('1.4.0',d.data['version'])
        left={pid for r in e.data['regions'].values() for pid in r.get('point_ids',[])}
        right={pid for r in d.data['regions'].values() if r['owner_id']==v2 for pid in r.get('point_ids',[])}
        self.assertFalse(left&right);self.assertEqual(4,len(d.data['region_junctions']))

