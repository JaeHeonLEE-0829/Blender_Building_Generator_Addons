from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.generators.destruction.damage import damage_geometry
from building_creator.core.values import digest


class DamageTests(unittest.TestCase):
    def test_distinct_states_are_deterministic_without_simulation(self):
        hashes=set()
        for state in ('SURFACE','CRACK','SPALL','BREACH','COLLAPSE'):
            parameters={'failure_state':state,'severity':.8}
            geometry=damage_geometry(parameters,42)
            self.assertEqual(geometry,damage_geometry(parameters,42))
            self.assertFalse(geometry['evidence']['simulation_built'])
            self.assertNotIn('rigid_body',geometry)
            hashes.add(digest(geometry['vertices']))
        self.assertEqual(5,len(hashes))

    def test_unknown_state_fails_instead_of_metadata_only_success(self):
        with self.assertRaises(ValueError):
            damage_geometry({'failure_state':'unknown'})
