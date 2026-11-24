import unittest
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.city import CityDocument, placement, footprint
from building_creator.core.contracts.generation import GenerationPlan
from building_creator.generators.environment import hillside, EnvironmentGenerator
from building_creator.application.commands.environment import connect_placement
from building_creator.application.services.linked_design import prepare


class LinkedDesignTests(unittest.TestCase):
    def setUp(self):
        self.bp=create_blueprint('HOUSE',parameters={'vegetation.count':0})
        self.plan=GenerationPlan(self.bp.building_id,self.bp.hash,())
        self.inputs=[]
        for x in (0,200):
            env=hillside(origin=(x,0,0));gid=next(iter(env.data['grounds']))
            city=CityDocument();p=placement(self.bp.building_id,(x,15,2),yaw=.12)
            def add(d):
                d['designs'][self.bp.building_id]={'design_id':self.bp.building_id,'name':'Shared house'}
                d['placements'][p['placement_id']]=p
            city=city.edited(add)
            env,city=connect_placement(env,city,p['placement_id'],footprint(self.bp.to_dict()['parameters']),gid)
            self.inputs.append((env,city,EnvironmentGenerator().generate(env),{self.bp.building_id:footprint(self.bp.to_dict()['parameters'])}))

    def test_all_shared_sites_update_without_moving_instances(self):
        changed=self.bp.edited(lambda d:d['parameters'].update({'site.width':12.}))
        doc,_,_,_,_,_,planners=prepare(changed,self.plan,self.plan,self.inputs)
        for old,target,planner in zip(self.inputs,doc.environments,planners):
            self.assertEqual(old[1].dumps(),target.city.dumps())
            self.assertEqual(set(old[0].data['sites']),set(target.environment.data['sites']))
            for sid,site in target.environment.data['sites'].items():
                self.assertEqual(old[0].data['sites'][sid]['height'],site['height'])
                self.assertNotEqual(old[0].data['sites'][sid]['polygon'],site['polygon'])
            self.assertLess(planner.metrics['terrain_generated'],planner.metrics['terrain_reused'])

    def test_one_locked_shared_site_blocks_the_entire_proposal(self):
        env,city,plan,shapes=self.inputs[1]
        sid=next(iter(env.data['sites']))
        locked=env.edited(lambda d:d['sites'][sid].update(locked=True))
        self.inputs[1]=(locked,city,EnvironmentGenerator().generate(locked),shapes)
        before=[e.dumps() for e,_,_,_ in self.inputs]
        changed=self.bp.edited(lambda d:d['parameters'].update({'site.width':12.}))
        with self.assertRaisesRegex(ValueError,'보호된'):prepare(changed,self.plan,self.plan,self.inputs)
        self.assertEqual(before,[e.dumps() for e,_,_,_ in self.inputs])

    def test_bounds_conflict_does_not_replace_ground(self):
        changed=self.bp.edited(lambda d:d['parameters'].update({'site.width':110.}))
        with self.assertRaisesRegex(ValueError,'지면 범위'):prepare(changed,self.plan,self.plan,self.inputs)


if __name__=='__main__':unittest.main()
