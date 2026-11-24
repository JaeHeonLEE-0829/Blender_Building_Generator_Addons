import unittest
from copy import deepcopy
from building_creator.core.parcel_topology import split,merge,coverage
from building_creator.core.regions import area,overlap
from building_creator.core.parcels import available
from building_creator.core.values import new_id
from building_creator.core.city import placement,footprint
from building_creator.core.frames import point
from building_creator.application.commands.parcels import edit
from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.village import capture,merge as import_village
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.profiles.authoring import create_blueprint
from test_parcels import fixture,create

class ParcelTopologyTests(unittest.TestCase):
    def test_rectangle_trapezoid_convex_concave_and_reversed_coverage(self):
        fixtures=[([[-8,-8],[8,-8],[8,8],[-8,8]],[[0,-8],[0,8]]),([[-8,-8],[8,-8],[6,8],[-6,8]],[[0,-8],[0,8]]),
                  ([[0,0],[8,0],[10,4],[5,8],[0,4]],[[0,2],[9,2]]),([[0,0],[8,0],[8,3],[3,3],[3,8],[0,8]],[[0,2],[8,2]])]
        for poly,line in fixtures:
            for p in (poly,list(reversed(poly))):
                children=split(p,line);coverage([p],children);self.assertAlmostEqual(0,overlap(*children));result=merge(*children);coverage([p],[result])

    def test_split_boundary_vertices_preserve_old_ids_and_local_frame(self):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r);ids=set(e.data['parcels'][p]['point_ids']);raw=e.dumps()
        d,t,report=edit(e,c,r,p,'SPLIT',cut=[[-8,-8],[8,8]])
        self.assertEqual(2,len(d.data['parcels']));self.assertIn(p,d.data['parcels']);new={pid for x in d.data['parcels'].values() for pid in x['point_ids']}
        self.assertTrue(ids<=new);self.assertEqual(6,len(new));self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),t.dumps())
        f=e.data['parcels'][p]['frame_id'];e=e.edited(lambda x:x['frames'][f].update(origin=[100,200,3],yaw=.37))
        line=[point(e.data['frames'][f],xy) for xy in ([0,-8],[0,8])];d,_,_=edit(e,c,r,p,'SPLIT',cut=line);self.assertEqual(2,len(d.data['parcels']))

    def test_bad_splits_never_change_authority(self):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r);raw=e.dumps()
        for line in (None,[],[1,2],[[0,-8],[0,0]],[[-8,-8],[8,-8]],[[-8,-8],[-8,-8]],[[0,-20],[0,20]]):
            with self.assertRaises(ValueError):edit(e,c,r,p,'SPLIT',cut=line)
            self.assertEqual(raw,e.dumps())
        u=[[0,0],[8,0],[8,8],[5,8],[5,3],[3,3],[3,8],[0,8]]
        with self.assertRaises(ValueError):split(u,[[0,5],[8,5]])

    def test_merge_subedges_point_contact_disconnected_and_hole_block(self):
        a=[[0,0],[4,0],[4,2],[4,4],[0,4]];b=[[4,1],[6,1],[6,3],[4,3]]
        coverage([a,b],[merge(a,b)])
        for other in ([[[4,4],[6,4],[6,6],[4,6]]],[[[5,0],[7,0],[7,2],[5,2]]],[[[2,0],[6,0],[6,2],[2,2]]]):
            with self.assertRaises(ValueError):merge(a,other[0])
        u=[[0,0],[6,0],[6,6],[4,6],[4,2],[2,2],[2,6],[0,6]]
        with self.assertRaisesRegex(ValueError,'구멍'):merge(u,[[0,6],[6,6],[6,8],[0,8]])

    def test_metadata_union_preserves_labels_unknown_values_and_blocks_typed_conflicts(self):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r);e,c,_=edit(e,c,r,p,'SPLIT',cut=[[0,-8],[0,8]]);q=next(k for k in e.data['parcels'] if k!=p)
        e=e.edited(lambda d:(d['parcels'][p].update(name='Left',future={'a':1},extensions={'x':{'a':3}}),d['parcels'][q].update(name='Right',future={'b':[2]},extensions={'x':{'b':4}})))
        d,t,report=edit(e,c,r,p,'MERGE',merge_id=q);self.assertEqual('Left + Right',d.data['parcels'][p]['name']);self.assertEqual({'a':1,'b':[2]},d.data['parcels'][p]['future']);self.assertEqual({'x':{'a':3,'b':4}},d.data['parcels'][p]['extensions'])
        bad=e.edited(lambda d:(d['parcels'][p]['future'].update(same=True),d['parcels'][q]['future'].update(same=1)))
        with self.assertRaisesRegex(ValueError,'future.same'):edit(bad,c,r,p,'MERGE',merge_id=q)

    def occupied(self):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r);bp=create_blueprint('HOUSE',parameters={'site.width':4,'site.depth':4,'building.floor_count':1})
        b=placement(bp.building_id,[4,0,0]);b.update(owner_id=v,frame_id=e.data['parcels'][p]['frame_id'],environment_id=e.building_id)
        c=c.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'House'}),d['placements'].__setitem__(b['placement_id'],b)))
        e,c=connect_placement(e,c,b['placement_id'],footprint(bp.parameters),g,margin=0,parcel_id=p)
        return e,c,r,g,p,b,bp

    def test_occupied_safe_rebinding_keeps_every_physical_site_value_and_city_raw(self):
        e,c,r,g,p,b,bp=self.occupied();sid=c.data['placements'][b['placement_id']]['site_id'];before=deepcopy(e.data['sites'][sid]);raw=c.dumps()
        d,t,report=edit(e,c,r,p,'SPLIT',cut=[[0,-8],[0,8]]);child=d.data['sites'][sid]['parcel_id'];self.assertNotEqual(p,child)
        self.assertEqual({k:v for k,v in before.items() if k!='parcel_id'},{k:v for k,v in d.data['sites'][sid].items() if k!='parcel_id'});self.assertEqual(raw,t.dumps())
        d,t,_=edit(d,t,r,p,'MERGE',merge_id=child);self.assertEqual(before,d.data['sites'][sid]);self.assertEqual(raw,t.dumps())
        with self.assertRaisesRegex(ValueError,'보호 대지'):edit(e,c,r,p,'SPLIT',cut=[[4,-8],[4,8]])

    def test_occupied_locks_and_dangling_references_block(self):
        e,c,r,g,p,b,bp=self.occupied();sid=c.data['placements'][b['placement_id']]['site_id']
        for category,key in (('sites',sid),('parcels',p),('grounds',g),('regions',r)):
            for attr in ('locked','detached','user_modified'):
                if category not in ('sites','parcels') and attr=='user_modified':continue
                bad=e.edited(lambda d:d[category][key].update({attr:True}))
                with self.assertRaises(ValueError):edit(bad,c,r,p,'SPLIT',cut=[[0,-8],[0,8]])
        bad=c.edited(lambda d:d['placements'].pop(b['placement_id']))
        with self.assertRaisesRegex(ValueError,'참조'):edit(e,bad,r,p,'SPLIT',cut=[[0,-8],[0,8]])

    def test_merge_multiple_sites_retains_ordinary_manual_edit_path(self):
        e,c,r,g,p,b,bp=self.occupied();e,c,_=edit(e,c,r,p,'SPLIT',cut=[[0,-8],[0,8]]);q=e.data['sites'][c.data['placements'][b['placement_id']]['site_id']]['parcel_id']
        other=placement(bp.building_id,[-4,0,0]);other.update(owner_id=b['owner_id'],frame_id=b['frame_id'],environment_id=e.building_id)
        c=c.edited(lambda d:d['placements'].__setitem__(other['placement_id'],other));e,c=connect_placement(e,c,other['placement_id'],footprint(bp.parameters),g,margin=0,parcel_id=p)
        e,c,_=edit(e,c,r,p,'MERGE',merge_id=q)
        for sid in e.data['sites']:self.assertEqual(p,available(e.data,p,sid) and e.data['sites'][sid]['parcel_id'])
        with self.assertRaisesRegex(ValueError,'이미'):available(e.data,p)
        e2,c2=connect_placement(e,c,b['placement_id'],footprint(bp.parameters),g,margin=0);self.assertEqual(e.dumps(),e2.dumps());self.assertEqual(c.dumps(),c2.dumps())

    def test_wrong_targets_ownership_and_new_physical_work_are_blocked_or_unchanged(self):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r);gen=EnvironmentGenerator();plan=gen.generate(e)
        d,t,_=edit(e,c,r,p,'SPLIT',cut=[[0,-8],[0,8]]);q=next(k for k in d.data['parcels'] if k!=p);new=gen.generate(d)
        for x in plan.components:
            if not x.component['semantic'].startswith('parcel:'):self.assertEqual(x.hash,new.by_id[x.component_id].hash)
        for key in ('grounds','roads','vegetation','sites','strokes'):self.assertEqual(e.data[key],d.data[key])
        with self.assertRaises(ValueError):edit(d,t,r,p,'MERGE',merge_id=p)
        r2=new_id('region');bad=d.edited(lambda x:(x['regions'].__setitem__(r2,deepcopy(x['regions'][r])),x['parcels'][q].update(region_id=r2)))
        with self.assertRaisesRegex(ValueError,'불일치'):edit(bad,t,r,p,'MERGE',merge_id=q)
        preset=capture(d,t,v,{});merged,town,designs,v2=import_village(d,t,preset,[100,0,0]);ids=[k for k,p in merged.data['parcels'].items() if p['owner_id']==v2];self.assertEqual(2,len(ids))

if __name__=='__main__':unittest.main()
