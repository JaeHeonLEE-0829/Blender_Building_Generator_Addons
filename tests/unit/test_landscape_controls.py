import math
import unittest
from building_creator.profiles.authoring import create_blueprint,compile_blueprint
from building_creator.profiles.architecture import STYLES
from building_creator.application.commands.designs import switch_profile,capture_preset,validate_preset
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.generators.vegetation.placement import scatter,_inside,_distance
from building_creator.generators.vegetation.urban import geometry
from building_creator.generators.vegetation.controls import reshape

class LandscapeControlsTests(unittest.TestCase):
    def test_archived_access_clearance_does_not_reposition_vegetation(self):
        source=create_blueprint('HOUSE')
        def archived(doc):
            doc['generator']['addon_version']='0.7.4'
            doc['parameters'].pop('entrance.clearance_version')
            for profile in doc['extensions']['org.buildingcreator.profiles']['documents']:
                profile['parameters'].pop('entrance.clearance_version',None)
        archived_source=source.edited(archived)
        old=compile_blueprint(archived_source)
        door=next(c for c in old.to_dict()['components'].values() if c['semantic']=='OPENING.DOOR.MAIN')
        self.assertEqual([0,-1,-1.1],door['clearances'][0]['transform']['position'])
        self.assertEqual(2.,door['clearances'][0]['dimensions'][1])
        self.assertEqual(self.plants(old),self.plants(compile_blueprint(old)))
        self.assertNotIn('entrance.clearance_version',old.to_dict()['parameters'])
        corrected=compile_blueprint(archived_source.edited(lambda d:d['parameters'].update({'entrance.clearance_version':2})))
        door=next(c for c in corrected.to_dict()['components'].values() if c['semantic']=='OPENING.DOOR.MAIN')
        self.assertEqual([0,-1.6,0],door['clearances'][0]['transform']['position'])
        self.assertEqual(3.2,door['clearances'][0]['dimensions'][1])
        with self.assertRaisesRegex(ValueError,'clearance version'):
            compile_blueprint(source.edited(lambda d:d['parameters'].update({'entrance.clearance_version':999})))

    def source(self,**p):
        return create_blueprint(parameters={'building.style':'TOKYO_SHOWA','building.archetype':'U',**p})

    def plants(self,bp):return [c for c in bp.to_dict()['components'].values() if c['component_type']=='VEGETATION']

    def test_all_kits_get_shared_landscape_and_real_plan_geometry(self):
        for style in STYLES:
            bp=self.source(**{'building.style':style})
            bp=compile_blueprint(bp.edited(lambda d:d['parameters'].update({'vegetation.count':7,'vegetation.kind':'SHRUB'})))
            plants=self.plants(bp);self.assertTrue(plants)
            self.assertEqual({'SHRUB'},{c['parameters']['plant_kind'] for c in plants})
            polygon=next(c['parameters']['polygon'] for c in bp.to_dict()['components'].values() if c['component_type']=='FOOTPRINT')
            for c in plants:
                self.assertFalse(_inside(c['transform']['position'],polygon))
                self.assertGreaterEqual(min(_distance(c['transform']['position'],a,b) for a,b in zip(polygon,polygon[1:]+polygon[:1])),1.65)
            _,plan,_=BuildingService(None,Diagnostics()).prepare(bp)
            self.assertTrue(all(plan.by_id[c['component_id']].payload['geometry']['vertices'] for c in plants))
            self.assertEqual(bp.hash,validate_preset(capture_preset(bp,'Landscape')).hash)

    def test_side_filter_rotates_with_footprint_and_keeps_u_void_clear(self):
        poly=[[-8,-6],[8,-6],[8,6],[4,6],[4,-2],[-4,-2],[-4,6],[-8,6]]
        for side,axis,sign in (('FRONT',1,-1),('BACK',1,1),('LEFT',0,-1),('RIGHT',0,1)):
            result=scatter(poly,3,side=side,radius=.5,pattern='STREET')
            self.assertTrue(result['positions'])
            self.assertTrue(all(p[axis]*sign>(8 if axis==0 else 6) for p in result['positions']))

    def test_dimensions_and_planters_independent(self):
        mesh=geometry('TREE',1);high=reshape(geometry('TREE',1),{'plant_kind':'TREE','tree_height':1.8})
        self.assertGreater(max(v[2] for v in high['vertices']),max(v[2] for v in mesh['vertices'])*1.6)
        for fi,mi in enumerate(mesh['face_materials']):
            if mesh['materials'][mi] in ('planter','planter_rim','soil'):
                self.assertEqual([mesh['vertices'][i] for i in mesh['faces'][fi]],[high['vertices'][i] for i in mesh['faces'][fi]])
        self.assertNotIn('planter',geometry('TREE',0,planters=False)['materials'])

    def test_seed_only_changes_landscape_and_weights_are_validated(self):
        bp=self.source(**{'vegetation.count':6,'vegetation.kind':'TREE'})
        changed=compile_blueprint(bp.edited(lambda d:d['parameters'].update({'vegetation.seed':42})))
        original=bp.to_dict()['components'];after=changed.to_dict()['components']
        self.assertTrue(self.plants(changed))
        self.assertNotEqual(self.plants(bp),self.plants(changed))
        for cid,c in original.items():
            if c['component_type']!='VEGETATION':self.assertEqual(c,after[cid])
        with self.assertRaisesRegex(ValueError,'weight'):
            self.source(**{'vegetation.tree_weight':0,'vegetation.shrub_weight':0,'vegetation.grass_weight':0})

    def test_legacy_return_and_kit_profile_transition(self):
        bp=self.source()
        legacy=compile_blueprint(bp.edited(lambda d:d['parameters'].update({'building.style':'LEGACY'})))
        self.assertFalse(any(c['parameters'].get('kit_kind') for c in legacy.to_dict()['components'].values()))
        again=compile_blueprint(legacy.edited(lambda d:d['parameters'].update({'building.style':'SEOUL_LOWRISE'})))
        self.assertEqual('SEOUL_LOWRISE',again.to_dict()['parameters']['building.style'])
        house=switch_profile(bp,'HOUSE')
        self.assertEqual('TOKYO_SHOWA',house.to_dict()['parameters']['building.style'])
        self.assertEqual(0,house.to_dict()['parameters']['roof.slope'])
        factory=switch_profile(bp,'FACTORY')
        self.assertEqual('FACTORY',factory.to_dict()['parameters']['building.type'])
        self.assertEqual('LEGACY',factory.to_dict()['parameters']['building.style'])
        _,plan,_=BuildingService(None,Diagnostics()).prepare(factory)
        self.assertTrue(plan.components)

    def test_legacy_transition_blocks_protected_parts_and_retains_unknown_data(self):
        bp=self.source()
        bp=bp.edited(lambda d:d['extensions']['org.buildingcreator.architecture'].update(future_payload={'x':5}))
        changed=compile_blueprint(bp.edited(lambda d:d['parameters'].update({'building.style':'LEGACY'})))
        self.assertEqual({'x':5},changed.to_dict()['extensions']['org.buildingcreator.architecture']['future_payload'])
        cid=next(iter(bp.to_dict()['components']))
        protected=bp.edited(lambda d:d['components'][cid]['state'].update(lock='LOCKED'))
        with self.assertRaisesRegex(ValueError,'Protected'):
            compile_blueprint(protected.edited(lambda d:d['parameters'].update({'building.style':'LEGACY'})))
        future=bp.edited(lambda d:d['extensions']['org.buildingcreator.architecture'].update(version=999))
        with self.assertRaisesRegex(ValueError,'read-only'):
            compile_blueprint(future.edited(lambda d:d['parameters'].update({'building.style':'LEGACY'})))
        from building_creator.profiles.architecture import deactivate_style
        with self.assertRaisesRegex(ValueError,'Newer architectural kit'):
            deactivate_style(future.to_dict())

if __name__=='__main__':unittest.main()
