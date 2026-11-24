import unittest
from collections import Counter
from building_creator.profiles.authoring import create_blueprint,compile_blueprint
from building_creator.application.commands.designs import switch_profile
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.generators.facade.detail_modules import pitched_cap


class OccupancyTests(unittest.TestCase):
    def test_showa_house_is_residential_for_all_footprints(self):
        for shape in ('RECTANGLE','L','U'):
            bp=create_blueprint('HOUSE',parameters={'building.style':'TOKYO_SHOWA','building.archetype':shape})
            p=bp.to_dict()['parameters'];parts=bp.to_dict()['components'].values()
            self.assertEqual('HOUSE',p['building.type']);self.assertEqual(2,p['architecture.version'])
            self.assertTrue(any(c['semantic']=='ROOF.RESIDENTIAL.GABLE' for c in parts))
            self.assertTrue(any(c['parameters'].get('door_panel')=='TIMBER' for c in parts))
            self.assertFalse(any(c['semantic'] in ('ROOF.KANBAN.CREST','EXTERIOR.SIGNBOARD','OPENING.WINDOW.SHOP') for c in parts))
            service=BuildingService(None,Diagnostics());result,plan,_=service.prepare(bp)
            _,again,changes=service.prepare(result,plan)
            self.assertFalse(changes.changes);self.assertEqual(plan.hash,again.hash)

    def test_occupancy_transition_and_authored_values(self):
        bp=create_blueprint(parameters={'building.style':'TOKYO_SHOWA','site.width':19.,'vegetation.count':7})
        house=switch_profile(bp,'HOUSE');p=house.to_dict()['parameters']
        self.assertEqual('TOKYO_SHOWA',p['building.style']);self.assertEqual(19.,p['site.width'])
        self.assertEqual(7,p['vegetation.count']);self.assertEqual(.95,p['door.width'])
        self.assertFalse(any(c['semantic']=='EXTERIOR.SIGNBOARD' for c in house.to_dict()['components'].values()))

    def test_old_assembly_does_not_silently_change_and_upgrade_is_guarded(self):
        old=create_blueprint('HOUSE',parameters={'building.style':'TOKYO_SHOWA','architecture.version':1})
        self.assertEqual(old.to_dict(),compile_blueprint(old).to_dict())
        cid=next(c['component_id'] for c in old.to_dict()['components'].values() if c['component_type']=='OPENING')
        locked=old.edited(lambda d:d['components'][cid]['state'].update(lock='LOCKED'))
        with self.assertRaisesRegex(ValueError,'Protected'):
            compile_blueprint(locked.edited(lambda d:d['parameters'].update({'architecture.version':2})))

    def test_gable_shell_is_closed_and_preserves_u_void(self):
        from building_creator.generators.massing.tiers import footprint
        poly,_=footprint('U',16,13,4.5,4.5)
        mesh=pitched_cap({'polygon':poly,'pitch_deg':28,'seams':False})
        edges=Counter(tuple(sorted((a,b))) for f in mesh['faces'] for a,b in zip(f,f[1:]+f[:1]))
        self.assertTrue(all(n==2 for n in edges.values()))
        for face in mesh['faces']:
            vertices=[mesh['vertices'][i] for i in face]
            x=sum(v[0] for v in vertices)/len(vertices);y=sum(v[1] for v in vertices)/len(vertices)
            self.assertFalse(-3.4<x<3.4 and y>-1.9)

    def test_shop_option_is_explicit_and_details_can_be_disabled(self):
        bp=create_blueprint('HOUSE',parameters={'building.style':'TOKYO_SHOWA','architecture.ground_use':'SHOP'})
        self.assertTrue(any(c['semantic']=='OPENING.WINDOW.SHOP' for c in bp.to_dict()['components'].values()))
        plain=compile_blueprint(bp.edited(lambda d:d['parameters'].update({'architecture.facade_detail':False})))
        self.assertLess(len(plain.to_dict()['components']),len(bp.to_dict()['components']))

    def test_flat_house_setbacks_keep_terrace_clear(self):
        for style in ('SEOUL_LOWRISE','CIVIC_BRUTALIST'):
            for shape in ('RECTANGLE','L','U'):
                bp=create_blueprint('HOUSE',parameters={'building.style':style,'building.archetype':shape})
                self.assertFalse(any(c['semantic']=='EXTERIOR.BALCONY' for c in bp.to_dict()['components'].values()))
                self.assertTrue(any(c['semantic']=='ROOF.TERRACE' for c in bp.to_dict()['components'].values()))
            single=create_blueprint('HOUSE',parameters={'building.style':style,'building.floor_count':1})
            self.assertEqual(0,single.to_dict()['parameters']['architecture.setback_floors'])


if __name__=='__main__':unittest.main()
