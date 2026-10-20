"""Actual generated solids constrain routing; massing interiors stay available."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.contracts.generation import GenerationContext
from building_creator.generators.building import BuildingGenerator,mesh_collision_regions
from building_creator.generators.mep.routing import blocked
from building_creator.core.values import stable_id,Transform
from building_creator.core.semantic.spatial import transform_point


def generated(bp):
    return BuildingGenerator().generate(GenerationContext(bp))


def route_payload(plan):
    return next(c.payload for c in plan.components if c.payload['component']['component_type']=='MEP_ROUTE')


def collision_bounds(plan):
    return [bounds for c in plan.components if c.payload['component']['component_type'] in
            ('MASSING','FACADE','OPENING','EXTERIOR_STRUCTURE','RAILING','ROOF')
            for _,bounds in mesh_collision_regions(c.payload['component'],c.payload['geometry'])]


class GeneratedCollisionTests(unittest.TestCase):
    def setUp(self):
        self.blueprint=create_blueprint('HOUSE',parameters={'building.floor_count':2,'vegetation.count':0})

    def test_massing_collision_regions_leave_floor_interior_empty(self):
        plan=generated(self.blueprint)
        mass=next(c.payload for c in plan.components if c.payload['component']['component_type']=='MASSING')
        bounds=[b for _,b in mesh_collision_regions(mass['component'],mass['geometry'])]
        self.assertGreater(len(bounds),3)
        self.assertFalse(blocked([-.5,0,1],[.5,0,1],bounds,.06))
        self.assertTrue(blocked([0,0,2],[0,0,4],bounds,.06))

    def test_routing_detours_around_generated_facades_and_openings(self):
        def edit(doc):
            route=next(c for c in doc['components'].values() if c['component_type']=='MEP_ROUTE')
            route['parameters']={'start':[-7,0,1.5],'end':[7,0,1.5],'radius_m':.06,'pins':[]}
        plan=generated(self.blueprint.edited(edit))
        payload=route_payload(plan); geometry=payload['geometry']
        points=geometry['evidence']['route_graph']['nodes']; obstacles=collision_bounds(plan)
        self.assertEqual([-7,0,1.5],points[0]); self.assertEqual([7,0,1.5],points[-1])
        self.assertGreater(len(points),2)
        self.assertGreater(geometry['evidence']['collision_region_count'],0)
        self.assertTrue(all(not blocked(a,b,obstacles,.06) for a,b in zip(points,points[1:])))

    def test_main_default_route_avoids_every_generated_collision_region(self):
        for parameters in ({},{'site.orientation':35},{'massing.taper':.25,'massing.offset':.3}):
            with self.subTest(parameters=parameters):
                bp=create_blueprint(parameters={**parameters,'vegetation.count':0})
                plan=generated(bp); points=route_payload(plan)['geometry']['evidence']['route_graph']['nodes']
                self.assertTrue(all(not blocked(a,b,collision_bounds(plan),.06) for a,b in zip(points,points[1:])))

    def test_roof_pipe_and_support_clearance_for_all_reference_profiles(self):
        for profile in ('APARTMENT','HOUSE','FACTORY'):
            for parameters in ({},{'site.orientation':35},{'building.archetype':'L'},
                               {'site.width':6,'site.depth':4,'site.polygon':[[-3,-2],[3,-2],[3,2],[-3,2]],
                                'building.floor_count':1,'facade.bays':1,'balcony.enabled':False}):
                with self.subTest(profile=profile,parameters=parameters):
                    plan=generated(create_blueprint(profile,parameters={**parameters,'vegetation.count':0}))
                    payload=route_payload(plan)
                    points=payload['geometry']['evidence']['route_graph']['nodes']
                    roofs=[b for c in plan.components if c.payload['component']['component_type']=='ROOF'
                           for _,b in mesh_collision_regions(c.payload['component'],c.payload['geometry'])]
                    self.assertTrue(roofs)
                    self.assertTrue(all(not blocked(a,b,roofs,.06) for a,b in zip(points,points[1:])))
                    self.assertTrue(all(not blocked(p,p,roofs,(.1**2+.06**2+.03**2)**.5)
                                        for p in payload['geometry']['evidence']['supports']))

    def test_explicit_window_port_has_only_local_connection_aperture(self):
        def edit(doc):
            window=next(c for c in doc['components'].values() if c['semantic']=='OPENING.WINDOW.RESIDENTIAL' and 'front' in c['slot_key'])
            port={'port_id':stable_id('port','test-window-port'),'type':'PIPE',
                  'transform':Transform((0,.07,0),space='LOCAL').to_dict(),
                  'direction':[0,-1,0],'required':True,'compatible_route_types':['PIPE']}
            window['ports']=[port]
            start=transform_point(port['transform']['position'],window['transform'])
            route=next(c for c in doc['components'].values() if c['component_type']=='MEP_ROUTE')
            route['parameters']={'source_port':port['port_id'],'end':[start[0],-7,start[2]],
                                 'route_type':'PIPE','radius_m':.02,'pins':[]}
        plan=generated(self.blueprint.edited(edit))
        geometry=route_payload(plan)['geometry']; points=geometry['evidence']['route_graph']['nodes']
        self.assertEqual(1,len(geometry['evidence']['port_apertures']))
        obstacles=collision_bounds(plan)
        self.assertTrue(blocked(points[0],points[1],obstacles,.02))
        self.assertTrue(all(not blocked(a,b,obstacles,.02) for a,b in zip(points[1:],points[2:])))


if __name__=='__main__':
    unittest.main()
