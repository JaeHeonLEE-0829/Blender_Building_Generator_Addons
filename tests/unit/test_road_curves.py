"""Actual road geometry, stable authored identity and unsafe-reference protection."""
from copy import deepcopy
from pathlib import Path
import math,types,unittest,zipfile
from test_road_frontage import setup
from building_creator.application.commands.roads import propose
from building_creator.core.environment import EnvironmentDocument,world_geometry
from building_creator.core.roads import identities
from building_creator.core.road_curves import KEY,ERROR,data,controls,evaluated,sample,_distance
from building_creator.generators.environment import road_mesh,EnvironmentGenerator


class RoadCurveTests(unittest.TestCase):
    def test_fractional_curve_refinement_has_continuous_protected_edge_and_legacy_tiles_unchanged(self):
        from building_creator.generators.environment import hillside,tile_mesh,constrained_height
        from building_creator.core.roads import promote
        from building_creator.core.road_curves import edit
        env=hillside(size=64,road=False);ground=next(iter(env.data['grounds'].values()))
        ground.update(slope=[0,0],amplitude=0)
        road={'points':[[.375,-20.125,.06],[24.375,-20.125,.06]],'width':4,'sidewalk':1,'blend':3,'extensions':{}}
        promote(road,'road_test','region_test');edit(road,road['segment_ids'][0],[8.375,-12.125,.12],[16.375,-12.125,.16])
        mesh=tile_mesh(ground,[0,-16,16,0],[],[road],[])
        # Every refined point uses the same continuous profile. Finite
        # partitioning may remove the former artificial sliver altogether.
        for v in mesh['vertices']:self.assertAlmostEqual(constrained_height(ground,*v[:2],[],[road],[]),v[2],places=12)
        legacy=types.ModuleType('actual049_terrain')
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.49.zip') as z:exec(compile(z.read('building_creator/generators/environment.py'),'actual0.8.49','exec'),legacy.__dict__)
        straight=deepcopy(road);straight['extensions'].pop(KEY)
        self.assertEqual(legacy.tile_mesh(ground,[0,-16,16,0],[],[straight],[]),tile_mesh(ground,[0,-16,16,0],[],[straight],[]))

    def test_finite_partition_covers_original_once_and_leaves_disjoint_polygons_exact(self):
        from building_creator.generators.environment import _partition_surface_triangle
        from building_creator.core.ground_surface import polygon_area,uncovered_area
        polygon=[[0,0],[2,0],[2,2],[0,2]]
        for tri in ([[1,-1],[3,1],[1,3]],[[-1,-1],[4,-1],[-1,4]],[[1,3],[3,1],[1,-1]],[[1.9,2.1],[3,1.9],[3,3]],[[0,0],[1,0],[2,0]]):
            parts=_partition_surface_triangle(polygon,tri)
            self.assertAlmostEqual(polygon_area(polygon),sum(polygon_area(p) for p in parts),places=11)
            triangles=[[p[0],p[i],p[i+1]] for p in parts for i in range(1,len(p)-1)]
            self.assertLess(uncovered_area(polygon,triangles),1e-10)
        self.assertEqual([polygon],_partition_surface_triangle(polygon,[[1.9,2.1],[3,1.9],[3,3]]))

    def test_conforming_terrain_edges_keep_shared_cut_points_after_native_rounding(self):
        from array import array
        from collections import Counter
        from building_creator.generators.environment import _conforming_surface
        from building_creator.core.ground_surface import uncovered_area
        def transform(x,y):return [12.37+x*.87-y*.66,-11.125+x*.66+y*.87,0]
        vertices=[transform(*p) for p in ((0,0),(1,0),(1,1),(0,1),(2,0),(2,1),(1,1/3),(2,1/3))]
        lookup={tuple(v[:2]):i for i,v in enumerate(vertices)}
        def index(p):
            key=tuple(p)
            if key not in lookup:lookup[key]=len(vertices);vertices.append([*key,0])
            return lookup[key]
        faces=_conforming_surface(vertices,[[0,1,2,3],[1,4,7,6],[6,7,5,2]],index,2)
        counts=Counter(tuple(sorted((a,b))) for face in faces for a,b in zip(face,face[1:]+face[:1]))
        self.assertNotIn((1,2),counts);self.assertEqual(2,counts[(1,6)]);self.assertEqual(2,counts[(2,6)])
        native=[list(array('f',v)) for v in vertices]
        probe=[transform(*p) for p in ((.75,.2),(1.25,.2),(1.25,.7),(.75,.7))]
        self.assertLess(uncovered_area(probe,[[native[k] for k in f] for f in faces]),1e-8)

    def curve(self,e,c,r,rd,start=(-9,8,0),end=(9,8,0),sid=None):
        return propose(e,c,rd,r,'CURVE',segment_id=sid or identities(e.data['roads'][rd],rd)[1][0],handle_start=list(start),handle_end=list(end))

    def test_curve_authority_determinism_real_shape_and_error_bound(self):
        e,c,r,g,v,rd=setup();raw=e.dumps();p=self.curve(e,c,r,rd)
        self.assertFalse(p['blocked'],p['report']['reasons']);q=p['environment'];road=q.data['roads'][rd]
        self.assertEqual('1.23.0',q.data['version']);self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),p['city'].dumps())
        self.assertEqual(identities(e.data['roads'][rd],rd),identities(road,rd));self.assertEqual(p['environment'].dumps(),self.curve(e,c,r,rd)['environment'].dumps())
        self.assertEqual(e.data['roads'][rd]['future'],road['future'])
        points=evaluated(road)['points'];self.assertGreater(len(points),8);self.assertAlmostEqual(6,max(p[1] for p in points))
        a,b=controls(road,road['segment_ids'][0]);start,end=road['points']
        for n in range(1001):
            t=n/1000;actual=[(1-t)**3*start[k]+3*(1-t)**2*t*a[k]+3*(1-t)*t*t*b[k]+t**3*end[k] for k in range(3)]
            self.assertLessEqual(min(_distance(actual,x,y) for x,y in zip(points,points[1:])),ERROR+1e-9)
        mesh=road_mesh(road);self.assertGreater(max(p[1] for p in mesh['vertices']),7)
        self.assertIn('asphalt',mesh['materials']);self.assertIn('curb',mesh['materials']);self.assertIn('marking',mesh['materials'])
        self.assertEqual(q.dumps(),EnvironmentDocument.loads(q.dumps()).dumps())
        plans=[EnvironmentGenerator().generate(q) for _ in range(2)]
        self.assertEqual(plans[0].input_hash,plans[1].input_hash);self.assertEqual([(v.component_id,v.payload_json) for v in plans[0].components],[(v.component_id,v.payload_json) for v in plans[1].components])

    def test_unknown_data_endpoint_move_and_explicit_linearization_keep_history(self):
        e,c,r,g,v,rd=setup();p=self.curve(e,c,r,rd);q=p['environment'];sid=q.data['roads'][rd]['segment_ids'][0]
        q=q.edited(lambda d:d['roads'][rd]['extensions'][KEY]['segments'][sid].update(vendor={'do_not_rebase':rd}))
        pid=q.data['roads'][rd]['point_ids'][0];old=deepcopy(data(q.data['roads'][rd]))
        moved=propose(q,c,rd,r,'MOVE',point_id=pid,position=[-27.75,0,0]);self.assertFalse(moved['blocked'],moved['report']['reasons'])
        item=data(moved['environment'].data['roads'][rd])['segments'][sid]
        self.assertEqual(old['segments'][sid]['handle_end'],item['handle_end']);self.assertAlmostEqual(old['segments'][sid]['handle_start'][0]+.25,item['handle_start'][0]);self.assertEqual({'do_not_rebase':rd},item['vendor'])
        line=propose(moved['environment'],c,rd,r,'LINEARIZE',segment_id=sid);self.assertFalse(line['blocked'],line['report']['reasons'])
        value=data(line['environment'].data['roads'][rd]);self.assertFalse(value['segments']);self.assertEqual(item,value['retired_shapes'][-1]['shape'])
        with self.assertRaisesRegex(ValueError,'직선화'):propose(q,c,rd,r,'ADD',segment_id=sid,position=[0,6,0])

    def test_invalid_handles_bounds_lock_and_unknown_extension_are_not_overwritten(self):
        e,c,r,g,v,rd=setup();raw=e.dumps()
        for a,b in (([12,8,0],[-12,8,0]),([-9,8,10],[9,8,10]),([-9,90,0],[9,90,0])):
            try:p=self.curve(e,c,r,rd,a,b)
            except ValueError:pass
            else:self.assertTrue(p['blocked'])
            self.assertEqual(raw,e.dumps())
        with self.assertRaises(ValueError):self.curve(e,c,r,rd,[True,8,0],[9,8,0])
        q=self.curve(e,c,r,rd)['environment'];sid=q.data['roads'][rd]['segment_ids'][0]
        locked=q.edited(lambda d:d['roads'][rd]['extensions'][KEY]['segments'][sid].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):self.curve(locked,c,r,rd)
        for value in (None,{'version':'9.0.0','opaque':[1,2]}):
            d=e.to_dict();d['version']='1.23.0';d['roads'][rd].setdefault('extensions',{})[KEY]=value;unknown=EnvironmentDocument(d)
            self.assertTrue(unknown.read_only);self.assertEqual(d,unknown.to_dict())
            with self.assertRaisesRegex(ValueError,'형식'):self.curve(unknown,c,r,rd)

    def test_frontage_and_plant_exclusion_use_actual_curved_shape(self):
        from building_creator.application.commands.road_frontage import propose as frontage
        from building_creator.core.vegetation import placement_reason,config
        e,c,r,g,v,rd=setup();front,c,rows=frontage(e,c,r,rd,offset=8,width=12,depth=10)
        blocked=self.curve(front,c,r,rd);self.assertTrue(blocked['blocked']);self.assertTrue(any('전면' in x or '곡선' in x for x in blocked['report']['reasons']))
        q=self.curve(e,c,r,rd)['environment']
        self.assertTrue((placement_reason(q.data,g,[0,6],lambda x,y:0,config({'kind':'GRASS'})) or '').startswith('도로·보도 보호 영역'))
        front_env,_,front_rows=frontage(q,c,r,rd,offset=8,width=12,depth=10)
        self.assertEqual(1,len(front_rows));self.assertFalse(front_rows[0]['reasons'])
        self.assertEqual('1.32.0',front_env.data['version'])

    def test_connected_straight_approach_and_curved_other_span_preserve_joint(self):
        from test_road_junctions import fixture
        from building_creator.application.commands.road_junctions import propose as joint
        from building_creator.core.road_junctions import project,geometry
        e,c,args=fixture('CROSS');rd=args['road_a'];r=args['region_id']
        e=e.edited(lambda d:d['roads'][rd]['points'].insert(1,[10,0,.06]));args['segment_a']=identities(e.data['roads'][rd],rd)[1][0]
        connected=joint(e,c,**args);self.assertFalse(connected['blocked'],connected['report']['reasons']);q=connected['environment'];before=deepcopy(q.data['road_junctions']);sid=q.data['roads'][rd]['segment_ids'][1]
        unsafe=self.curve(q,c,r,rd,[16,3,.06],[22,3,.06],sid);self.assertTrue(unsafe['blocked']);self.assertTrue(any('접선' in x for x in unsafe['report']['reasons']))
        p=self.curve(q,c,r,rd,[16,0,.06],[20,2,.06],sid);self.assertFalse(p['blocked'],p['report']['reasons']);after=p['environment']
        self.assertEqual(before,after.data['road_junctions']);self.assertEqual([rd],p['report']['road_ids'])
        for jid,j in before.items():self.assertEqual(geometry(q.data,j),geometry(after.data,j))
        self.assertGreater(max(v[1] for v in road_mesh(project(after.data)[rd])['vertices']),3)
        with self.assertRaisesRegex(ValueError,'교차로'):self.curve(q,c,r,rd,[-15,2,.06],[0,2,.06],q.data['roads'][rd]['segment_ids'][0])

    def test_world_projection_bundle_references_unknowns_and_old_reader(self):
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.frames import point
        e,c,r,g,v,rd=setup();q=self.curve(e,c,r,rd)['environment'];fid=q.data['roads'][rd]['frame_id']
        q=q.edited(lambda d:d['frames'][fid].update(origin=[100,20,3],yaw=.6))
        projected=world_geometry(q)['roads'][rd];sid=q.data['roads'][rd]['segment_ids'][0]
        self.assertEqual(point(q.data['frames'][fid],controls(q.data['roads'][rd],sid)[0]),controls(projected,sid)[0])
        bundle=capture(q,c,v,{})
        merged,town,_,owner=merge(e,c,bundle,[128,0,0]);incoming=next(x for x in merged.data['roads'].values() if x['owner_id']==owner)
        self.assertEqual(incoming['point_ids'],data(incoming)['segments'][incoming['segment_ids'][0]]['point_ids']);self.assertNotEqual(sid,incoming['segment_ids'][0]);self.assertEqual(controls(q.data['roads'][rd],sid),controls(incoming,incoming['segment_ids'][0]))
        old=types.ModuleType('actual049_reader')
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.49.zip') as z:exec(compile(z.read('building_creator/core/environment.py'),'actual0.8.49','exec'),old.__dict__)
        legacy=old.EnvironmentDocument.loads(q.dumps());self.assertTrue(legacy.read_only);self.assertEqual(q.dumps(),legacy.dumps())

    def test_legacy_mesh_bytes_unchanged_against_actual049(self):
        old=types.ModuleType('actual049_generator')
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.49.zip') as z:exec(compile(z.read('building_creator/generators/environment.py'),'actual0.8.49','exec'),old.__dict__)
        for version in (1,2,3):
            for points in ([[-10,0,.06],[10,0,.06]],[[-10,0,.06],[0,0,.16],[10,3,.26]]):
                road={'points':points,'width':8,'sidewalk':1,'surface_version':version}
                self.assertEqual(old.road_mesh(road),road_mesh(road))

    def test_indexed_support_matches_actual049_ordered_scan_exactly_and_observes_changes(self):
        from building_creator.core.roads import support
        from building_creator.core.road_junctions import surface_road
        old=types.ModuleType('actual049_support')
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.49.zip') as z:exec(compile(z.read('building_creator/core/roads.py'),'actual0.8.49','exec'),old.__dict__)
        e,c,r,g,v,rd=setup()
        e=e.edited(lambda d:d['roads'][rd].update(points=[[-28,0,0],[0,0,0],[28,0,0]]))
        sid=identities(e.data['roads'][rd],rd)[1][1]
        p=self.curve(e,c,r,rd,[9,0,0],[19,5,0],sid);self.assertFalse(p['blocked'],p['report']['reasons'])
        road=p['environment'].data['roads'][rd]
        joint={**deepcopy(road),'_junction':{'id':'test-projection','segment_id':road['segment_ids'][0],'center':[-14,0,.16],'axis':[1,0],'extent':3,'mask':[[-17,-3],[-11,-3],[-11,3],[-17,3]]}}
        for value in (road,joint):
            reference=deepcopy(evaluated(surface_road(value)));reference.pop('_junction',None);reference.pop('_junctions',None)
            for x in range(-30,31,2):
                for y in (-12,-4,-3,-2,-1,0,1,2,3,4,8,12):self.assertEqual(old.support(reference,x,y),support(value,x,y),(x,y))
        changed=deepcopy(road);changed['extensions'][KEY]['segments'][sid]['handle_end'][2]=.00001
        reference=evaluated(changed)
        self.assertEqual(old.support(reference,17,1),support(changed,17,1));self.assertNotEqual(support(road,17,1),support(changed,17,1))
