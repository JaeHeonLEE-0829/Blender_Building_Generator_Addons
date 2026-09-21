"""Additional authoring concepts must reach authoritative components and meshes."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.validation.schema import validate


class ArchitecturalDetailTests(unittest.TestCase):
    def build(self,parameters):
        bp=create_blueprint('APARTMENT',parameters={'building.floor_count':2,'facade.bays':3,
            'vegetation.count':0,'balcony.enabled':False,**parameters})
        return BuildingService(None,Diagnostics()).prepare(bp)

    def test_cell_masks_unlinked_regions_and_additional_openings(self):
        bp,plan,_=self.build({'facade.linked':False,'facade.regions':{'right':{'bays':2}},
            'facade.cells':{'front.2.1':'VENT','front.2.2':'LOUVER','back.1.1':'DOOR_EMERGENCY'},
            'facade.reserved_regions':[{'facade':'right','floor_start':2,'floor_end':2,'class':'RESERVED'}]})
        validate(bp.to_dict(),'blueprint')
        semantics=[c.payload['component']['semantic'] for c in plan.components]
        self.assertIn('OPENING.VENT',semantics); self.assertIn('OPENING.LOUVER',semantics)
        self.assertIn('OPENING.DOOR.EMERGENCY',semantics)
        right=next(c.payload['component'] for c in plan.components if c.payload['component']['semantic']=='FACADE.REGION.RIGHT')
        self.assertEqual(2,right['parameters']['bay_count']); self.assertEqual(2,len(right['clearances']))
        self.assertFalse(any('facade.right.floor.02' in c.payload['component']['slot_key'] for c in plan.components))

    def test_canopy_is_hosted_and_has_supported_geometry(self):
        bp,plan,_=self.build({'entrance.canopy':True})
        canopy=next(c.payload for c in plan.components if c.payload['component']['semantic']=='EXTERIOR.CANOPY')
        self.assertTrue(canopy['component']['host_id'])
        self.assertGreater(len(canopy['geometry']['vertices']),8)

    def test_detail_volumes_preserve_primary_mass_and_explicit_polygon(self):
        bp,plan,_=self.build({'massing.podium':True,'massing.mechanical':True,'massing.penthouse':True,
            'massing.wings':[{'id':'east','polygon':[[12,0],[17,0],[17,5],[12,5]],'floor_count':1}]})
        details=[c for c in plan.components if c.payload['component']['parameters'].get('detail_volume')]
        self.assertEqual(4,len(details))
        wing=next(c.payload for c in details if c.payload['component']['semantic']=='MASSING.WING')
        xs=[v[0] for v in wing['geometry']['vertices']]
        self.assertGreaterEqual(min(xs),11.8); self.assertLessEqual(max(xs),17.2)
        mass=next(c.payload for c in plan.components if c.payload['component']['semantic']=='BUILDING.MASSING')
        self.assertEqual(3,len(mass['geometry']['evidence']['floor_levels']))

    def test_actual_mep_network_has_shared_junction_and_branch_geometry(self):
        bp,plan,_=self.build({'mep.pins':[],
            'mep.junctions':[{'id':'outside','position':[20,-20,10]}],
            'mep.branches':[{'id':'service','junction_id':'outside','end':[22,-20,10]}]})
        route=next(c.payload for c in plan.components if c.payload['component']['component_type']=='MEP_ROUTE')
        graph=route['geometry']['evidence']['route_graph']
        self.assertTrue(graph['junctions'])
        self.assertIn('service',graph['branches'])
        self.assertIn([22,-20,10],graph['nodes'])
        self.assertTrue(graph['trunk'])
        self.assertGreater(len(graph['edges']),len(graph['trunk']))
