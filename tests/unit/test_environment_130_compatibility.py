"""New copied-resource version retains every existing framed authority path."""
import unittest
from building_creator.application.commands.village import group_existing,transform
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.core.environment import EnvironmentDocument


class Environment130Compatibility(unittest.TestCase):
    def same_geometry(self,document):
        old=document.edited(lambda d:d.update(version='1.29.0'))
        new=EnvironmentDocument({**old.to_dict(),'version':'1.30.0'})
        generator=EnvironmentGenerator()
        before={entry.component_id:entry.canonical_payload for entry in generator.generate(old).components}
        after={entry.component_id:entry.canonical_payload for entry in generator.generate(new).components}
        self.assertTrue(before);self.assertEqual(before,after)
        self.assertFalse(new.read_only)

    def test_non_grid_translation_rotation_and_frozen_points(self):
        from test_village_vegetation_resources import fixture
        env,city,gid=fixture();env,city,vid=group_existing(env,city,'Framed version compatibility',pivot=[0,0,0])
        env=transform(env,vid,[31.25,-4.5,2.125],.3)
        self.same_geometry(env)

    def test_existing_multi_junction_network(self):
        from test_road_network import connected
        env,city,roads,junctions,_=connected(True)
        vid=next(iter(env.data['villages']))
        self.same_geometry(transform(env,vid,[12.25,-3.5,1.125],.4))

    def test_existing_parcels_shared_fences_and_topology(self):
        from test_shared_fences import fixture,create
        env,city,parcels=fixture();result=create(env,city,parcels)
        self.assertFalse(result['blocked'],result['report']);self.same_geometry(result['environment'])
        from test_fence_topology import merge_fixture
        env,_,_=merge_fixture();self.same_geometry(env)
