import math
import unittest
from building_creator.profiles.authoring import create_blueprint,compile_blueprint
from building_creator.profiles.architecture import STYLES
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.commands.designs import capture_preset,validate_preset,apply_preset
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.generators.massing.tiers import contains,layout,difference_tiles
from building_creator.core.values import stable_id
from building_creator.core.semantic.spatial import transform_point


class ArchitectureKitsTests(unittest.TestCase):
    def source(self,style='SEOUL_LOWRISE',shape='U',**values):
        return create_blueprint(building_id=stable_id('bldg','kit-test'),seed=41,
            parameters={'building.style':style,'building.archetype':shape,**values})

    def prepare(self,bp,previous=None):
        return BuildingService(None,Diagnostics()).prepare(bp,previous)

    def test_nine_finished_envelopes_deterministic(self):
        for style in STYLES:
            for shape in ('RECTANGLE','L','U'):
                with self.subTest(style=style,shape=shape):
                    bp=self.source(style,shape)
                    result,plan,_=self.prepare(bp)
                    again,next_plan,changes=self.prepare(result,plan)
                    self.assertEqual(plan.hash,next_plan.hash)
                    self.assertFalse(changes.changes)
                    parts=result.to_dict()['components'].values()
                    self.assertTrue(any(c['semantic']=='OPENING.DOOR.MAIN' for c in parts))
                    self.assertTrue(any(c['component_type']=='ROOF' for c in parts))
                    self.assertTrue(any(c['parameters'].get('module')==STYLES[style]['window'] for c in parts))

    def test_voids_are_never_capped(self):
        for shape,point in (('L',(6,4)),('U',(0,4))):
            bp=self.source(shape=shape,**{'architecture.setback_floors':1,'architecture.wing_drop':1})
            for c in bp.to_dict()['components'].values():
                p=c['parameters']
                if p.get('kit_kind')=='SLAB':
                    self.assertFalse(any(contains(point,poly) for poly in p['polygons']),c['slot_key'])
            self.prepare(bp)

    def test_exposed_terrace_area(self):
        low=[[-8,-6],[8,-6],[8,6],[-8,6]]
        high=[[-6,-4],[6,-4],[6,4],[-6,4]]
        tiles=difference_tiles(low,high)
        area=sum((poly[1][0]-poly[0][0])*(poly[2][1]-poly[1][1]) for poly in tiles)
        self.assertEqual(16*12-12*8,area)
        self.assertFalse(any(contains((0,0),poly) for poly in tiles))

    def test_narrow_inner_space_does_not_overlap_opposing_balconies(self):
        bp=self.source('CIVIC_BRUTALIST',**{'site.width':11,'architecture.wing_width':4.8})
        omissions=bp.to_dict()['extensions']['org.buildingcreator.architecture']['omitted']
        self.assertTrue(any(x['reason']=='OPPOSING_BALCONY_CLEARANCE' for x in omissions))
        _,plan,_=self.prepare(bp)
        balconies=[]
        for c in plan.components:
            if c.payload['component']['parameters'].get('kit_kind')=='BALCONY':
                vertices=[transform_point(v,c.payload['component']['transform']) for v in c.payload['geometry']['vertices']]
                balconies.append(([min(v[i] for v in vertices) for i in range(3)],
                                  [max(v[i] for v in vertices) for i in range(3)]))
        for i,(lo,hi) in enumerate(balconies):
            for other_lo,other_hi in balconies[i+1:]:
                self.assertFalse(all(min(hi[k],other_hi[k])-max(lo[k],other_lo[k])>1e-5 for k in range(3)))

    def test_short_wall_has_explicit_omission_and_entrance_failure(self):
        bp=self.source(**{'architecture.wing_width':2.1,'architecture.bar_depth':2.1,'site.setback':.4})
        self.assertTrue(bp.to_dict()['extensions']['org.buildingcreator.architecture']['omitted'])
        self.prepare(bp)
        with self.assertRaisesRegex(ValueError,'Entrance'):
            self.source(**{'architecture.wing_width':2.1,'site.setback':.4,
                           'entrance.facade':'back_left','architecture.bay_width':6})

    def test_floor_addition_retains_identity_and_override(self):
        bp=self.source()
        cid=next(cid for cid,c in bp.to_dict()['components'].items() if c['parameters'].get('module')=='SLIDING')
        bp=bp.edited(lambda d:d['components'][cid]['state'].update(override='OVERRIDDEN'))
        bp=bp.edited(lambda d:d['components'][cid]['parameters'].update(module='LATTICE'))
        compiled=compile_blueprint(bp.edited(lambda d:d['parameters'].update({'building.floor_count':5})))
        self.assertEqual(bp.to_dict()['components'][cid],compiled.to_dict()['components'][cid])

    def test_protected_topology_change_is_explicitly_blocked(self):
        bp=self.source()
        cid=next(cid for cid,c in bp.to_dict()['components'].items() if c['parameters'].get('module')=='SLIDING'
                 and c['parameters'].get('floor')==4)
        bp=bp.edited(lambda d:d['components'][cid]['state'].update(lock='LOCKED'))
        for key,value in (('building.archetype','RECTANGLE'),('architecture.wing_width',4),
                          ('building.style','TOKYO_SHOWA'),('building.floor_count',1)):
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'[Pp]rotected'):
                compile_blueprint(bp.edited(lambda d:d['parameters'].update({key:value})))

    def test_preset_roundtrip_preserves_style_seed_and_extensions(self):
        bp=self.source('TOKYO_SHOWA','L',**{'building.floor_count':3})
        bp=bp.edited(lambda d:d['extensions'].update({'example.future':{'opaque':[1,2,3]}}))
        preset=capture_preset(bp,'Tokyo')
        self.assertEqual(bp.hash,validate_preset(preset).hash)
        copied=apply_preset(create_blueprint(parameters={'vegetation.count':0}),preset)
        self.assertEqual('TOKYO_SHOWA',copied.to_dict()['parameters']['building.style'])
        self.assertEqual(41,copied.to_dict()['parameters']['building.seed'])
        self.assertEqual({'opaque':[1,2,3]},copied.to_dict()['extensions']['example.future'])
        self.prepare(copied)

    def test_future_extension_readonly_and_lossless(self):
        doc=self.source().to_dict()
        doc['extensions']['org.buildingcreator.architecture']['version']=99
        future=BuildingBlueprint(doc)
        self.assertTrue(future.read_only)
        self.assertEqual(doc,future.to_dict())

    def test_legacy_is_not_automatically_restyled(self):
        bp=create_blueprint(parameters={'vegetation.count':0})
        old=bp.to_dict()
        self.assertNotIn('building.style',old['parameters'])
        self.assertNotIn('org.buildingcreator.architecture',old['extensions'])
        self.assertEqual(old,compile_blueprint(bp).to_dict())

    def test_blockout_is_smaller_and_uses_same_levels(self):
        detailed=self.source()
        blockout=compile_blueprint(detailed.edited(lambda d:d['parameters'].update({'architecture.detail':'BLOCKOUT'})))
        self.assertLess(len(blockout.to_dict()['components']),len(detailed.to_dict()['components'])/2)
        self.assertEqual(layout(detailed.to_dict()['parameters']),layout(blockout.to_dict()['parameters']))
        self.prepare(blockout)

    def test_material_and_module_updates_are_local(self):
        bp,plan,_=self.prepare(self.source())
        material=bp.edited(lambda d:d['parameters'].update({'material.color':[.3,.3,.3,1]}))
        _,next_plan,changes=self.prepare(material,plan)
        self.assertTrue(changes.changes)
        for cid,c in plan.by_id.items():
            self.assertEqual(c.payload['geometry']['vertices'],next_plan.by_id[cid].payload['geometry']['vertices'])
        changed=bp.edited(lambda d:d['parameters'].update({'architecture.window_module':'LATTICE'}))
        _,_,changes=self.prepare(changed,plan)
        self.assertTrue(changes.changes)
        self.assertTrue(all(c.after.payload['component']['component_type']=='OPENING' for c in changes.changes))

    def test_subdivided_walls_and_terraces_have_no_duplicate_or_zero_area_faces(self):
        _,plan,_=self.prepare(self.source('CIVIC_BRUTALIST',**{
            'architecture.wing_drop':2,'architecture.setback_floors':1}))
        for c in plan.components:
            g=c.payload['geometry'];vertices=g['vertices'];seen=set()
            for face in g['faces']:
                points=[vertices[i] for i in face];normal=[0.,0.,0.]
                for a,b in zip(points,points[1:]+points[:1]):
                    normal[0]+=(a[1]-b[1])*(a[2]+b[2])
                    normal[1]+=(a[2]-b[2])*(a[0]+b[0])
                    normal[2]+=(a[0]-b[0])*(a[1]+b[1])
                self.assertGreater(sum(v*v for v in normal),1e-14,c.payload['component']['slot_key'])
                key=tuple(sorted(tuple(round(v,8) for v in pt) for pt in points))
                self.assertNotIn(key,seen,c.payload['component']['slot_key'])
                seen.add(key)

    def test_unsupported_combinations_fail_loudly(self):
        for params in ({'massing.penthouse':True},{'roof.slope':30},{'building.archetype':'COURTYARD'},
                       {'architecture.setback_floors':2,'architecture.setback':3},
                       {'site.polygon':[[0,0],[4,0],[4,4],[0,4]]}):
            with self.subTest(params=params),self.assertRaises(ValueError):
                self.source(**params)

    def test_single_window_module_override_and_locks(self):
        from building_creator.profiles.architecture import replace_window
        bp=self.source()
        cid=next(cid for cid,c in bp.to_dict()['components'].items()
                 if c['parameters'].get('module')=='SLIDING')
        replaced=replace_window(bp,cid,'LATTICE')
        next_bp=compile_blueprint(replaced.edited(lambda d:d['parameters'].update({'building.floor_count':5})))
        self.assertEqual(replaced.to_dict()['components'][cid],next_bp.to_dict()['components'][cid])
        self.assertEqual('OVERRIDDEN',next_bp.to_dict()['components'][cid]['state']['override'])
        self.prepare(next_bp)
        for state in ({'lock':'LOCKED'},{'generation':'DETACHED'},{'override':'LOCKED_OVERRIDE'}):
            with self.subTest(state=state),self.assertRaises(ValueError):
                replace_window(bp.edited(lambda d:d['components'][cid]['state'].update(state)),cid,'LATTICE')
        locked=bp.edited(lambda d:[n.update(state='LOCKED') for n in d['stage_graph']['nodes'].values()
                                  if n['stage_type']=='OPENINGS'])
        with self.assertRaises(ValueError):
            replace_window(locked,cid,'LATTICE')


if __name__=='__main__':
    unittest.main()
