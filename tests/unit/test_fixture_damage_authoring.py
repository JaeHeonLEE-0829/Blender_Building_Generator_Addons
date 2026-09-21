"""Fixture semantics/ports and authored damage are represented in real meshes."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint
from building_creator.generators.building import BuildingGenerator
from building_creator.core.contracts.generation import GenerationContext
from building_creator.validation.schema import validate
from building_creator.validation.plans import validate_plan
from building_creator.core.values import digest


class FixtureDamageAuthoringTests(unittest.TestCase):
    def generate(self,parameters):
        bp=create_blueprint(parameters={'building.floor_count':2,'facade.bays':2,'vegetation.count':0,**parameters})
        validate(bp.to_dict(),'blueprint')
        plan=BuildingGenerator().generate(GenerationContext(bp))
        validate_plan(bp,plan)
        return bp,plan

    def test_fixture_types_have_distinct_mesh_semantics_and_compatible_routes(self):
        meshes=set()
        for kind,port_type,route_type in (('AC','DRAIN','PIPE'),('VENT','AIR','DUCT'),
                                        ('METER','ELECTRIC','CABLE'),('CCTV','DATA','CABLE'),('ANTENNA','SIGNAL','CABLE')):
            with self.subTest(kind=kind):
                bp,plan=self.generate({'fixture.type':kind})
                fixture=next(c.payload for c in plan.components if c.payload['component']['component_type']=='FIXTURE')
                c,g=fixture['component'],fixture['geometry']
                self.assertIn(kind,c['semantic'])
                self.assertEqual(kind,g['evidence']['fixture_kind'])
                self.assertEqual(port_type,c['ports'][0]['type'])
                self.assertEqual([route_type],c['ports'][0]['compatible_route_types'])
                host=bp.to_dict()['components'][c['host_id']]
                self.assertEqual('FACADE' if kind in ('METER','CCTV') else 'ROOF',host['component_type'])
                route=next(c.payload for c in plan.components if c.payload['component']['component_type']=='MEP_ROUTE')
                self.assertEqual(route_type,route['component']['parameters']['route_type'])
                meshes.add(digest([g['vertices'],g['faces']]))
        self.assertEqual(5,len(meshes))

    def test_surface_damage_does_not_cut_facade_but_breach_and_collapse_do(self):
        for state in ('SURFACE','CRACK','SPALL','BREACH','COLLAPSE'):
            with self.subTest(state=state):
                _,plan=self.generate({'destruction.enabled':True,'destruction.state':state,'site.orientation':35})
                damage=next(c.payload for c in plan.components if c.payload['component']['component_type']=='DAMAGE')
                facade=plan.by_id[damage['component']['host_id']].payload
                self.assertEqual('FACADE',facade['component']['component_type'])
                self.assertEqual(state,damage['geometry']['evidence']['failure_state'])
                self.assertFalse(damage['geometry']['evidence']['simulation_built'])
                holes=facade['geometry']['evidence']['damage_rectangles']
                if state in ('BREACH','COLLAPSE'):
                    self.assertEqual([damage['component']['parameters']['facade_rect']],holes)
                    u0,v0,u1,v1=holes[0]
                    for face in facade['geometry']['faces']:
                        points=[facade['geometry']['vertices'][i] for i in face]
                        center=[sum(point[a] for point in points)/len(points) for a in (0,2)]
                        self.assertFalse(u0+1e-6<center[0]<u1-1e-6 and v0+1e-6<center[1]<v1-1e-6)
                else:
                    self.assertEqual([],holes)


if __name__=='__main__':
    unittest.main()
