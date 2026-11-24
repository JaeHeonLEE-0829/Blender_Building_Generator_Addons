import math,unittest
from copy import deepcopy
from building_creator.assets.industrial_vehicle import resolve,KIND
from building_creator.core.industrial_service import arc,line,derive,tangent,pose,angle_difference
from building_creator.core.vehicle_entry import project
from building_creator.core.parcels import contains_polygon


class IndustrialServiceTests(unittest.TestCase):
    def binding(self):return resolve()['binding']

    def test_general_arc_bounds_analytic_continuous_support_both_directions(self):
        asset=resolve();box=asset['clearance'][0];cx=box['transform']['position'][0];length,width=box['dimensions'][:2]
        corners=[(x,y) for x in (cx-length/2,cx+length/2) for y in (-width/2,width/2)]
        for sign in (-1,1):
            start=.37;sweep=sign*math.radians(217.3);r=8.2;c=[12.3,-7.8];q=arc(c,r,start,sweep,binding=self.binding());lo,hi=sorted((start,start+sweep))
            for degree in range(360):
                angle=math.radians(degree);n=[math.cos(angle),math.sin(angle)];supports=[]
                for x,y in corners:
                    radial,tangential=r-sign*y,sign*x
                    a=n[0]*radial+n[1]*tangential;b=-n[0]*tangential+n[1]*radial
                    candidates=[lo,hi];critical=math.atan2(b,a)
                    for k in range(-3,4):
                        t=critical+k*math.tau
                        if lo<=t<=hi:candidates.append(t)
                    supports.append(sum(c[i]*n[i] for i in (0,1))+max(a*math.cos(t)+b*math.sin(t) for t in candidates))
                exact=max(supports);bound=max(sum(p[i]*n[i] for i in (0,1)) for p in q['clearance_polygon'])
                self.assertGreaterEqual(bound+1e-10,exact)
                self.assertLessEqual(bound-exact,q['max_radial_overestimate']+1e-10)
            self.assertLess(q['max_radial_overestimate'],.0006)
            self.assertTrue(contains_polygon(q['paving_polygon'],q['clearance_polygon']))
            for f in (0.,.137,1.):
                at,heading=pose(q,f);self.assertAlmostEqual(r,math.dist(at,c));self.assertAlmostEqual(start+sweep*f+sign*math.pi/2,heading)

    def test_common_tangents_are_forward_and_continuous_for_all_handedness(self):
        for h in (-1,1):
            for j in (-1,1):
                a,b,t=tangent([0.,0.],8.,h,[40.,11.],9.5,j);u=[math.cos(t),math.sin(t)];left=[-u[1],u[0]]
                self.assertAlmostEqual(8.,math.hypot(*a));self.assertAlmostEqual(9.5,math.dist(b,[40.,11.]))
                self.assertAlmostEqual(0.,sum((b[k]-a[k])*left[k] for k in (0,1)),places=10)
                self.assertGreater(sum((b[k]-a[k])*u[k] for k in (0,1)),0)
                self.assertAlmostEqual(0.,angle_difference(math.atan2(a[1],a[0])+h*math.pi/2,t),places=10)
                self.assertAlmostEqual(0.,angle_difference(math.atan2(b[1]-11.,b[0]-40.)+j*math.pi/2,t),places=10)
        with self.assertRaisesRegex(ValueError,'접선'):tangent([0.,0.],8.,1,[2.,0.],8.,-1)

    def source(self):
        road={'points':[[-100.,0.,.06],[150.,0.,.06]],'width':7.,'sidewalk':0.,'surface_version':3}
        site={'access':[[64.,3.5,.04],[64.,6.5,.19775],[64.,54.94,0.],[64.,57.44,0.],[64.,59.44,0.]]}
        entry=project(road,0,site,end_index=2,value={'version':'1.0.0','asset_binding':self.binding(),'radius':9.5,'arrival':'REVERSE'},surface_width=3.3)
        poly=[[25.04,23.48],[59.8,23.48],[59.8,55.44],[25.04,55.44]]
        yard={'yard_id':'explicit_existing_yard','polygon':poly,'surface':[[[*p,0.] for p in (poly[0],poly[1],poly[2])],[ [*p,0.] for p in (poly[0],poly[2],poly[3])]]}
        use={'version':'1.0.0','vehicle_kind':KIND,'asset_binding':self.binding(),'turn_center':[37.3,35.75],'turn_radius':8.2,'loading_center':[57.3,35.75],'loading_length':10.,'loading_width':4.,'loading_yaw':math.pi/2}
        settings={'version':'1.0.0','entry_side':'LEFT','loading_side':'LEFT','entry_radius':8.,'loading_radius':8.,'margin':.1}
        return entry,yard,use,settings

    def test_existing_reservations_determine_explicit_g1_route_without_mutation(self):
        source=self.source();before=deepcopy(source);q=derive(*source)
        self.assertEqual(before,source);self.assertEqual(q,derive(*source));self.assertEqual(['ENTRY_APPROACH','ENTRY_TURN','TURN_CONNECT','RESERVED_TURN','LOAD_CONNECT','LOAD_TURN'],[s['role'] for s in q['segments']])
        self.assertAlmostEqual(35.95,q['branch'][1]);self.assertEqual(64.,q['branch'][0]);self.assertAlmostEqual(43.95,q['turn_join'][1]);self.assertEqual([57.3,33.25],q['loading_rear'])
        self.assertTrue(all(s['continuous_tangent_bound'] for s in q['segments']))
        for a,b in zip(q['segments'],q['segments'][1:]):
            self.assertLess(math.dist(a['rear_end'],b['rear_start']),1e-10);self.assertLess(abs(angle_difference(a['heading_end'],b['heading_start'])),1e-12)
        self.assertTrue(all(not any('id' in k for k in segment if k not in ('heading_start','heading_end')) for segment in q['segments']))

    def test_invalid_recipe_is_blocked_without_side_or_position_repair(self):
        entry,yard,use,settings=self.source();before=deepcopy((entry,yard,use,settings))
        for changed in ({'entry_radius':7.9},{'loading_radius':float('nan')},{'entry_side':'NEAREST'},{'entry_side':'RIGHT'},{'margin':0.},{'version':'9.0.0'}):
            with self.assertRaises(ValueError):derive(entry,yard,use,{**settings,**changed})
        with self.assertRaisesRegex(ValueError,'분기점'):derive({**entry,'rear_stop':[64.,20.]},yard,use,settings)
        bad=deepcopy(entry);bad['asset']=deepcopy(entry['asset']);bad['asset']['binding']['asset_version']='0.0.0'
        with self.assertRaisesRegex(ValueError,'Asset'):derive(bad,yard,use,settings)
        self.assertEqual(before,(entry,yard,use,settings))
        for a,b,heading in (([0.,0.],[0.,0.],0.),([0.,0.],[-2.,0.],0.),([0.,0.],[2.,1.],0.)):
            with self.assertRaises(ValueError):line(a,b,heading=heading,binding=self.binding())
        for sweep in (0.,math.tau+.01,float('nan')):
            with self.assertRaises(ValueError):arc([0.,0.],8.,0.,sweep,binding=self.binding())

    def test_route_is_equivariant_under_existing_frame_translation_and_rotation(self):
        entry,yard,use,settings=self.source();q=derive(entry,yard,use,settings);theta=.731;shift=[-172.3,231.1];co,si=math.cos(theta),math.sin(theta)
        def at(p):return [shift[0]+co*p[0]-si*p[1],shift[1]+si*p[0]+co*p[1]]
        def direction(p):return [co*p[0]-si*p[1],si*p[0]+co*p[1]]
        e=deepcopy(entry)
        for key in ('origin','rear_end','rear_stop'):e[key]=at(e[key])
        e['entry_normal']=direction(e['entry_normal']);y=deepcopy(yard);y['polygon']=[at(p) for p in y['polygon']];y['surface']=[[[*at(p),p[2]] for p in tri] for tri in y['surface']]
        v={**use,'turn_center':at(use['turn_center']),'loading_center':at(use['loading_center']),'loading_yaw':use['loading_yaw']+theta};other=derive(e,y,v,settings)
        for a,b in zip(q['segments'],other['segments']):
            self.assertEqual(a['role'],b['role']);self.assertAlmostEqual(a['length'],b['length'],places=10)
            for fraction in (0.,.371,1.):
                p,h=pose(a,fraction);r,t=pose(b,fraction);self.assertLess(math.dist(at(p),r),1e-10);self.assertLess(abs(angle_difference(h+theta,t)),1e-12)


if __name__=='__main__':unittest.main()
