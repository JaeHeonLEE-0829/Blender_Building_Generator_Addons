import math,unittest
from copy import deepcopy
from building_creator.assets.industrial_vehicle import resolve
from building_creator.core.vehicle_entry import quarter_turn,offset
from building_creator.core.parcels import contains_polygon
from building_creator.core.values import digest


class VehicleEntryTests(unittest.TestCase):
    def test_continuous_analytic_support_not_inscribed_pose_samples(self):
        asset=resolve();binding=asset['binding'];before=digest(asset);q=quarter_turn(binding=binding);poly=q['clearance_polygon'];r=q['rear_axle_radius'];box=asset['clearance'][0];cx=box['transform']['position'][0];length,width,_=box['dimensions']
        corners=[(x,y) for x in (cx-length/2,cx+length/2) for y in (-width/2,width/2)]
        # Independently maximise every corner's A cos(t)+B sin(t) on the
        # entire quarter-circle interval, including interior critical angles.
        max_difference=0.
        for degree in range(1440):
            angle=math.radians(degree/4);n=(math.cos(angle),math.sin(angle));expected=[]
            for x,y in corners:
                vx,vy=x,y-r;a=n[0]*vx+n[1]*vy;b=-n[0]*vy+n[1]*vx;values=[a,b];critical=math.atan2(b,a)
                if 0<=critical<=math.pi/2:values.append(math.hypot(a,b))
                expected.append(-r*n[0]+r*n[1]+max(values))
            exact=max(expected);bound=max(sum(p[i]*n[i] for i in (0,1)) for p in poly);self.assertGreaterEqual(bound+1e-10,exact);max_difference=max(max_difference,bound-exact)
        self.assertLessEqual(max_difference,q['max_radial_overestimate']+1e-10);self.assertLess(q['max_radial_overestimate'],.0005);self.assertEqual(before,digest(asset))

    def test_explicit_paving_is_outside_road_and_margin_encloses_body_hull(self):
        q=quarter_turn(binding=resolve()['binding']);poly=q['clearance_polygon'];self.assertEqual([-8.,0.],q['rear_start']);self.assertEqual([0.,8.],q['rear_end']);minimum=8.-math.hypot(9.55,1.8);self.assertGreaterEqual(min(p[1] for p in poly),minimum-q['max_radial_overestimate']);self.assertLessEqual(min(p[1] for p in poly),minimum+1e-12);self.assertAlmostEqual(14.8,max(p[1] for p in poly));self.assertGreater(max(p[0] for p in poly),3.7)
        self.assertTrue(all(p[1]>=3.5-1e-12 for p in q['paving_polygon']));self.assertTrue(contains_polygon(offset(poly,.1),poly))
        # Convex analytic envelope is intentionally conservative; no sampled
        # frame or visible guide is accepted as actual wheel/support proof.
        self.assertTrue(q['continuous_tangent_bound']);self.assertEqual(4.,q['clearance_height'])

    def test_binding_radius_road_bounds_and_finite_values_explicitly_block(self):
        binding=resolve()['binding']
        for changes in ({'binding':{}},{'binding':{**binding,'asset_version':'99.0.0'}},{'radius':7.9},{'radius':25.},{'radius':float('nan')},{'road_width':3.1},{'margin':-.1},{'margin':float('inf')}):
            with self.assertRaises(ValueError,msg=str(changes)):quarter_turn(**{'binding':binding,**changes})

    def test_selected_road_projection_and_real_grade_band_mesh_are_deterministic(self):
        from building_creator.core.vehicle_entry import project
        from building_creator.generators.vehicle_entry import top_mesh
        from building_creator.core.ground_surface import polygon_area
        road={'points':[[-100.,0.,.06],[100.,0.,.06]],'width':7.,'sidewalk':0.,'surface_version':3};site={'access':[[0.,3.5,.04],[0.,6.5,.19775],[0.,54.94,0.],[0.,57.44,0.],[0.,59.44,0.]]};value={'version':'1.0.0','asset_binding':resolve()['binding'],'radius':8.,'arrival':'FORWARD'};original=digest([road,site,value]);q=project(road,0,site,end_index=2,value=value,surface_width=3.3);mesh=top_mesh(q)
        self.assertEqual(mesh,top_mesh(project(road,0,site,end_index=2,value=value,surface_width=3.3)));self.assertEqual(original,digest([road,site,value]));self.assertAlmostEqual(polygon_area(q['paving_polygon']),sum(polygon_area([mesh['vertices'][i] for i in f]) for f in mesh['faces']))
        edge=[p for p in mesh['vertices'] if abs(p[1]-3.5)<1e-7];self.assertTrue(edge);self.assertTrue(all(abs(p[2]-.06)<1e-12 for p in edge));ramp=[p for p in mesh['vertices'] if abs(p[1]-6.5)<1e-7];self.assertTrue(ramp);self.assertTrue(all(abs(p[2]-.21775)<1e-12 for p in ramp));self.assertEqual(2,len(mesh['faces']))
        reverse=project(road,0,site,end_index=2,value={**value,'arrival':'REVERSE'},surface_width=3.3);self.assertAlmostEqual(min(p[0] for p in q['paving_polygon']),-max(p[0] for p in reverse['paving_polygon']))
        self.assertAlmostEqual(48.04,q['rear_stop'][1]);self.assertEqual(.1,q['stop_margin']);self.assertAlmostEqual(54.84,max(p[1] for p in q['straight_clearance_polygon']));self.assertAlmostEqual(6.2,min(p[1] for p in q['straight_clearance_polygon']))
        with self.assertRaisesRegex(ValueError,'5cm'):project(road,0,site,end_index=2,value=value,surface_width=3.1)
        for changed in ({'sidewalk':1.},{'points':[[-100.,0.,.06],[100.,0.,1.]]},{'points':[[-8.,0.,.06],[100.,0.,.06]]}):
            with self.assertRaises(ValueError):project({**road,**changed},0,site,end_index=2,value=value,surface_width=3.3)

    def test_apron_joins_existing_paving_as_one_closed_slab_without_duplicate_internal_caps(self):
        from building_creator.core.vehicle_entry import project
        from building_creator.core.access import initialize
        from building_creator.core.access_surface import KEY
        from building_creator.core.values import stable_id
        from building_creator.generators.environment import site_geometry
        from building_creator.core.ground_surface import mesh_height,polygon_area
        site={'polygon':[[-20.,57.44],[20.,57.44],[20.,85.44],[-20.,85.44]],'height':0.,'access_manual':True,'access':[[0.,3.5,.04],[0.,6.5,.19775],[0.,54.94,0.],[0.,57.44,0.],[0.,59.44,0.]],'extensions':{}};sid=stable_id('site','vehicle-entry-test');meta=initialize(site,sid);site['extensions'][KEY]={'version':'1.0.0','width':3.3,'end_point_id':meta['point_ids'][2],'ramp_point_id':meta['point_ids'][1],'transition_length':3.};road={'points':[[-100.,0.,.06],[100.,0.,.06]],'width':7.,'sidewalk':0.,'surface_version':3};entry=project(road,0,site,end_index=2,value={'version':'1.0.0','asset_binding':resolve()['binding'],'radius':8.,'arrival':'FORWARD'},surface_width=3.3);ground={'kind':'TERRAIN','origin':[0.,0.,0.],'slope':[0.,0.],'surface_version':3};g=site_geometry(site,ground,entry=entry);edges={};up=[]
        for face,index in zip(g['faces'],g['face_materials']):
            if g['materials'][index]!='sidewalk':continue
            for a,b in zip(face,face[1:]+face[:1]):edges[tuple(sorted((a,b)))]=edges.get(tuple(sorted((a,b))),0)+1
            for i in range(1,len(face)-1):
                triangle=[face[0],face[i],face[i+1]];a,b,c=[g['vertices'][j] for j in triangle]
                if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-10:up.append(triangle)
        self.assertTrue(all(count==2 for count in edges.values()),set(edges.values()));self.assertAlmostEqual(.06,mesh_height({'vertices':g['vertices'],'triangles':up},-3.,3.5));self.assertAlmostEqual(.21775,mesh_height({'vertices':g['vertices'],'triangles':up},0.,6.5));self.assertTrue(up)


if __name__=='__main__':unittest.main()
