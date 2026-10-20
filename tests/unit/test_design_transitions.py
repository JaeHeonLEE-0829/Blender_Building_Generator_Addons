import copy
import math
import unittest
from building_creator.application.commands.designs import capture_preset,apply_preset,switch_profile,validate_preset
from building_creator.profiles.authoring import create_blueprint,compile_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.generators.vegetation.painterly import geometry
from building_creator.generators.openings.entrance import entrance


class DesignTransitionsTests(unittest.TestCase):
    def test_profile_retains_identity_custom_values_and_protection(self):
        bp=create_blueprint(parameters={'building.floor_count':3,'material.color':[.3,.4,.5,1]})
        c=next(c for c in bp.to_dict()['components'].values() if c['semantic']=='OPENING.DOOR.MAIN')
        cid=c['component_id']
        def protect(d):
            d['components'][cid]['state']['lock']='LOCKED'
            d['extensions']['user.example']={'payload':42}
        bp=bp.edited(protect)
        changed=switch_profile(bp,'HOUSE')
        d=changed.to_dict()
        self.assertEqual(bp.building_id,changed.building_id)
        self.assertEqual(3,d['parameters']['building.floor_count'])
        self.assertEqual(11.,d['parameters']['site.width'])
        self.assertEqual(32,d['parameters']['roof.slope'])
        self.assertEqual(bp.to_dict()['components'][cid],d['components'][cid])
        self.assertEqual({'payload':42},d['extensions']['user.example'])
        self.assertEqual({'ROOF_PITCHED','PORCH'},set(d['capabilities']))
        _,plan,changes=BuildingService(None,Diagnostics()).prepare(changed)
        self.assertEqual(changed.building_id,plan.building_id)

    def test_profile_round_trip_returns_base_defaults(self):
        bp=create_blueprint()
        changed=switch_profile(switch_profile(bp,'FACTORY'),'APARTMENT')
        self.assertEqual(bp.to_dict()['parameters'],changed.to_dict()['parameters'])
        self.assertEqual(set(bp.to_dict()['components']),set(changed.to_dict()['components']))
        manual=bp.edited(lambda d:d['parameters'].update({'authoring.mode':'EXACT'}))
        with self.assertRaises(ValueError):
            switch_profile(manual,'HOUSE')

    def test_preset_captures_pending_full_design_and_rebases_references(self):
        source=create_blueprint('HOUSE')
        source=source.edited(lambda d:d['parameters'].update({'building.floor_count':4,'vegetation.style':'PAINTERLY'}))
        preset=capture_preset(source,'Four floors')
        self.assertEqual(4,validate_preset(preset).to_dict()['parameters']['building.floor_count'])
        target=create_blueprint('FACTORY')
        applied=apply_preset(target,preset)
        self.assertEqual(target.building_id,applied.building_id)
        self.assertEqual('HOUSE',applied.to_dict()['parameters']['building.type'])
        self.assertEqual(4,applied.to_dict()['parameters']['building.floor_count'])
        self.assertFalse(set(source.to_dict()['components']) & set(applied.to_dict()['components']))
        applied.check_references()
        self.assertEqual(preset,capture_preset(source,'Four floors') | {'created_at':preset['created_at']})

    def test_preset_preserves_target_detach_overrides_and_extensions(self):
        target=create_blueprint()
        cid=next(c['component_id'] for c in target.to_dict()['components'].values() if c['semantic']=='ROOF.FLAT')
        def protect(d):
            d['components'][cid]['state']['generation']='DETACHED'
            d['components'][cid]['extensions']['future.plugin']={'opaque':[1,2]}
            d['extensions']['future.plugin']={'schema':9}
        target=target.edited(protect)
        result=apply_preset(target,capture_preset(create_blueprint('HOUSE'),'House')).to_dict()
        self.assertEqual(target.to_dict()['components'][cid],result['components'][cid])
        self.assertEqual({'schema':9},result['extensions']['future.plugin'])

    def test_future_and_corrupt_presets_are_rejected(self):
        preset=capture_preset(create_blueprint(),'Good')
        future=copy.deepcopy(preset); future['version']='2.0.0'
        corrupt=copy.deepcopy(preset); corrupt['blueprint']['parameters']['site.width']=123
        for bad in (future,corrupt):
            with self.assertRaises(ValueError):
                validate_preset(bad)

    def test_exact_asset_binding_survives_slots_removed_by_profile_or_preset(self):
        bp=create_blueprint()
        c=next(c for c in bp.to_dict()['components'].values() if c['slot_key']=='facade.front.floor.05.bay.04.window')
        cid=c['component_id']
        def bind(d):
            d['asset_bindings'][cid]={'binding_mode':'EXACT','asset_id':'user-asset-reference'}
        bp=bp.edited(bind)
        for changed in (switch_profile(bp,'HOUSE'),apply_preset(bp,capture_preset(create_blueprint('HOUSE'),'House'))):
            self.assertEqual(c,changed.to_dict()['components'][cid])
            self.assertEqual(bp.to_dict()['asset_bindings'][cid],changed.to_dict()['asset_bindings'][cid])
            changed.check_references()

    def test_all_door_profiles_have_distinct_assemblies_and_live_bevel(self):
        meshes=[entrance(1.8,2.2,.07,p) for p in ('APARTMENT','HOUSE','FACTORY','TRADITIONAL')]
        self.assertEqual(4,len({len(m['vertices']) for m in meshes}))
        for m in meshes:
            self.assertGreater(len(m['vertices']),100)
            self.assertLessEqual(max(abs(v[0]) for v in m['vertices']),.9+1e-7)
            self.assertGreater(m['edge_bevel_m'],0)
        self.assertIn('glass',meshes[0]['materials'])
        self.assertIn('paper',meshes[3]['materials'])

    def test_legacy_door_shape_is_opt_in_to_upgrade(self):
        bp=create_blueprint(parameters={'vegetation.count':0})
        def legacy(d):
            d['parameters'].pop('door.design',None)
            d['extensions']['org.buildingcreator.profiles']['documents'][0]['parameters'].pop('door.design',None)
        bp=bp.edited(legacy)
        _,plan,_=BuildingService(None,Diagnostics()).prepare(bp)
        door=next(c.payload for c in plan.components if c.payload['component']['semantic']=='OPENING.DOOR.MAIN')
        self.assertNotIn('edge_bevel_m',door['geometry'])

    def test_entrance_canopy_and_lights_follow_all_sides(self):
        for side in ('front','right','back','left'):
            d=create_blueprint('HOUSE',parameters={'entrance.facade':side,'entrance.canopy':True,
                                                   'site.orientation':27}).to_dict()
            door=next(c for c in d['components'].values() if c['semantic']=='OPENING.DOOR.MAIN')
            canopy=next(c for c in d['components'].values() if c['semantic']=='EXTERIOR.CANOPY')
            self.assertEqual(door['transform']['rotation_quaternion'],canopy['transform']['rotation_quaternion'])
            q=door['transform']['rotation_quaternion']; a=2*math.atan2(q[3],q[0])
            displacement=[canopy['transform']['position'][i]-door['transform']['position'][i] for i in (0,1)]
            self.assertAlmostEqual(displacement[0],.8*math.sin(a))
            self.assertAlmostEqual(displacement[1],-.8*math.cos(a))
            porch=next(c for c in d['components'].values() if c['semantic']=='EXTERIOR.PORCH')
            self.assertEqual(.09,porch['parameters']['step_rise_total_m'])
            for edge in porch['parameters']['edges']:
                # No front railing segment spans across the stair opening.
                self.assertTrue(all(p[0]<0 for p in edge) or all(p[0]>0 for p in edge))

    def test_cards_have_uv_normals_budget_and_multiview_silhouette(self):
        for kind in ('TREE','SHRUB','GRASS'):
            for variant in range(3):
                m=geometry(kind,variant)
                self.assertEqual(m,geometry(kind,variant))
                self.assertEqual(len(m['faces']),len(m['corner_uvs']))
                self.assertEqual(len(m['faces']),len(m['corner_normals']))
                if kind!='GRASS':
                    self.assertLess(len(geometry(kind,variant,'LOW')['vertices']),len(m['vertices']))
                self.assertLess(max(math.hypot(v[0],v[1]) for v in m['vertices']),1.65)
                self.assertLess(max(v[2] for v in m['vertices']),4.4)
                normals=[n for face in m['corner_normals'] for n in face if any(n)]
                self.assertTrue(all(abs(sum(v*v for v in n)-1)<1e-7 for n in normals))
                self.assertFalse(m['evidence']['camera_facing'])
        natural=geometry('GRASS',planters=False)
        self.assertNotIn('planter',natural['materials'])
        self.assertGreater(len(natural['faces']),0)


if __name__=='__main__':
    unittest.main()
