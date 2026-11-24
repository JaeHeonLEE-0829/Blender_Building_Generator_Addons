"""Roof fit, portable planting silhouettes, legacy compatibility and design controls."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint,compile_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.generators.vegetation.urban import geometry
from building_creator.generators.vegetation.placement import scatter,_inside,_distance
from building_creator.generators.building import mesh_collision_regions,massing_point
from building_creator.generators.mep.routing import blocked
from building_creator.core.semantic.spatial import transform_point
from building_creator.ui.controls import GROUPS,CONTROLS,search_fields,hint


class UrbanDesignTests(unittest.TestCase):
    def build(self,parameters=None):
        bp=create_blueprint(parameters={'building.floor_count':2,'facade.bays':2,**(parameters or {})})
        return BuildingService(None,Diagnostics()).prepare(bp)

    def test_roof_modules_and_pipes_fit_rotated_concave_and_tapered_sites(self):
        for options in ({},{'site.orientation':35},{'building.archetype':'L'},
                        {'massing.taper':.3,'massing.offset':.4},
                        {'site.width':6,'site.depth':4,'roof.equipment_count':12}):
            with self.subTest(options=options):
                bp,plan,_=self.build(options)
                doc=bp.to_dict()
                foot=next(c for c in doc['components'].values() if c['component_type']=='FOOTPRINT')
                polygon=[massing_point([*p,5.6],2.8,2,options.get('massing.taper',0),options.get('massing.offset',0))[:2]
                         for p in foot['parameters']['polygon']]
                details=[c.payload for c in plan.components if c.payload['component']['parameters'].get('roof_detail_kind')]
                for payload in details:
                    world=[transform_point(v,payload['component']['transform']) for v in payload['geometry']['vertices']]
                    for point in world:
                        self.assertTrue(_inside(point,polygon) or min(_distance(point,a,b) for a,b in
                            zip(polygon,polygon[1:]+polygon[:1]))<1e-7,(payload['component']['slot_key'],point))
                obstacles=[bounds for payload in details for _,bounds in
                           mesh_collision_regions(payload['component'],payload['geometry'])]
                pipe=next(c.payload['geometry'] for c in plan.components if c.payload['component']['component_type']=='MEP_ROUTE')
                points=pipe['evidence']['route_graph']['nodes']
                self.assertTrue(all(not blocked(a,b,obstacles,.121) for a,b in zip(points,points[1:])))
                if options.get('site.width')==6:
                    self.assertTrue(doc['extensions']['org.buildingcreator.authoring']['roof_layout']['omitted'])

    def test_old_documents_keep_classic_roof_and_vegetation(self):
        bp=create_blueprint(parameters={'roof.design':'MINIMAL','vegetation.style':'CLASSIC'})
        def old(document):
            document['profile_stack'][0]['version']='1.0.0'
            document['extensions']['org.buildingcreator.profiles']['documents'][0]['version']='1.0.0'
            for p in [document['parameters'],document['extensions']['org.buildingcreator.profiles']['documents'][0]['parameters']]:
                for key in ('roof.design','vegetation.style','vegetation.layout','vegetation.palette',
                            'vegetation.scale','vegetation.variation','vegetation.quality','material.roof_color'):
                    p.pop(key,None)
                p['vegetation.count']=4
        old_bp=compile_blueprint(bp.edited(old))
        _,plan,_=BuildingService(None,Diagnostics()).prepare(old_bp)
        self.assertFalse(any(c.payload['component']['parameters'].get('roof_detail_kind') for c in plan.components))
        self.assertTrue(all('urban_planting_version' not in c.payload['geometry'].get('evidence',{})
                            for c in plan.components if c.payload['component']['component_type']=='VEGETATION'))

    def test_new_apartment_has_varied_plants_and_stable_prefix(self):
        bp,plan,_=self.build({'vegetation.count':8})
        self.assertEqual('1.3.1',bp.to_dict()['profile_stack'][0]['version'])
        self.assertEqual(2,bp.to_dict()['parameters']['entrance.clearance_version'])
        plants=[c.payload for c in plan.components if c.payload['component']['component_type']=='VEGETATION']
        self.assertEqual({'TREE','SHRUB','GRASS'},{p['component']['parameters']['plant_kind'] for p in plants})
        changed=compile_blueprint(bp.edited(lambda d:d['parameters'].update({'vegetation.count':10})))
        for p in plants:
            cid=p['component']['component_id']
            self.assertEqual(bp.to_dict()['components'][cid],changed.to_dict()['components'][cid])
        self.assertEqual(plan.hash,BuildingService(None,Diagnostics()).prepare(bp)[1].hash)

    def test_plant_silhouettes_are_closed_and_low_detail_is_smaller(self):
        for kind in ('TREE','SHRUB','GRASS'):
            for variant in range(3):
                mesh=geometry(kind,variant)
                self.assertGreater(len(mesh['vertices']),len(geometry(kind,variant,'LOW')['vertices']))
                edges={}
                for face in mesh['faces']:
                    for a,b in zip(face,face[1:]+face[:1]):
                        edge=tuple(sorted((a,b)))
                        edges[edge]=edges.get(edge,0)+1
                self.assertTrue(all(v==2 for v in edges.values()))
                self.assertLess(max(math.hypot(v[0],v[1]) for v in mesh['vertices']),1.65)
                self.assertLess(max(v[2] for v in mesh['vertices']),4.4)

    def test_street_layout_rotates_and_stops_at_available_space(self):
        poly=[[-8,-5],[8,-5],[8,5],[-8,5]]
        options={'pattern':'STREET','radius':1.6,'spacing':3.5}
        original=scatter(poly,100,**options)
        rotate=lambda p:[p[0]*math.cos(.6)-p[1]*math.sin(.6),p[0]*math.sin(.6)+p[1]*math.cos(.6)]
        changed=scatter([rotate(p) for p in poly],100,**options)
        self.assertEqual(original['candidate_indices'],changed['candidate_indices'])
        self.assertLess(original['metrics']['examined'],100)
        self.assertIn('VEGETATION.INSUFFICIENT_CLEAR_SPACE',original['warnings'])
        for a,b in zip(original['positions'],changed['positions']):
            for x,y in zip(rotate(a),b):
                self.assertAlmostEqual(x,y,places=8)

    def test_roof_override_and_seed_lock_survive_design_changes(self):
        bp,_,_=self.build()
        doc=bp.to_dict()
        roof=next(c for c in doc['components'].values() if c['parameters'].get('roof_detail_kind')=='ACCESS')
        tree=next(c for c in doc['components'].values() if c['semantic']=='VEGETATION.TREE')
        def protect(d):
            d['components'][roof['component_id']]['state']['override']='OVERRIDDEN'
            d['components'][tree['component_id']]['extensions']['org.buildingcreator.authoring']['seed_locked']=True
            d['parameters'].update({'roof.design':'MINIMAL','building.seed':98})
        updated=compile_blueprint(bp.edited(protect)).to_dict()
        self.assertEqual(roof['parameters'],updated['components'][roof['component_id']]['parameters'])
        self.assertEqual(tree['parameters']['variant'],updated['components'][tree['component_id']]['parameters']['variant'])

    def test_controls_have_effects_and_searchable_subjects(self):
        for groups in GROUPS.values():
            for _,_,fields in groups:
                for field in fields:
                    self.assertIn(field,CONTROLS)
                    self.assertTrue(hint(field,'KO'))
                    self.assertTrue(hint(field,'EN'))
        self.assertIn('window_width',search_fields('창문'))
        self.assertIn('roof_access',search_fields('access'))
        self.assertIn('texture_scale',search_fields('무늬'))


if __name__=='__main__':
    unittest.main()
