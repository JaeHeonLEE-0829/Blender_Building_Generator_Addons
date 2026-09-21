"""Resolved controls must change real logical population and geometry."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint,compile_blueprint
from building_creator.generators.building import BuildingGenerator
from building_creator.core.contracts.generation import GenerationContext
from building_creator.core.values import stable_id
from building_creator.validation.schema import validate
from building_creator.validation.plans import validate_plan
from building_creator.core.semantic.spatial import transform_point
from building_creator.generators.building import massing_point


def distribution(key,value):
    return {'distribution_id':stable_id('dist',key),'input_ref':'floor.normalized_height',
            'output_ref':key,'curve':{'type':'CONSTANT','parameters':{'value':value}},
            'strength':1,'blend_mode':'REPLACE'}


def layer(**fields):
    result={'profile_id':stable_id('prof','control-test'),'version':'1.0.0','kind':'USER',
            'priority':900,'enabled':True,'display_name':'Control test','capabilities':[],'parameters':{}}
    result.update(fields)
    return result


def plan(blueprint):
    result=BuildingGenerator().generate(GenerationContext(blueprint))
    validate_plan(blueprint,result)
    return result


class AuthoringControlsTests(unittest.TestCase):
    def test_window_probability_removes_population_and_facade_holes(self):
        bp=create_blueprint(distributions=[distribution('window.probability',0)])
        self.assertFalse(any('WINDOW' in c['semantic'] for c in bp.to_dict()['components'].values()))
        generated=plan(bp)
        holes=sum(len(c.payload['geometry'].get('evidence',{}).get('opening_rectangles',[])) for c in generated.components)
        self.assertEqual(1,holes)
        self.assertFalse(any('BALCONY' in c.payload['component']['semantic'] for c in generated.components))

    def test_slot_population_deterministic_and_component_seed_locked(self):
        bp=create_blueprint(distributions=[distribution('window.probability',.5)])
        original=bp.to_dict()
        self.assertEqual(set(original['components']),set(compile_blueprint(bp).to_dict()['components']))
        window=next(c for c in original['components'].values() if 'WINDOW' in c['semantic'])
        cid=window['component_id']; old_seed=window['seed']
        def edit(doc):
            doc['components'][cid]['extensions']['org.buildingcreator.authoring']['seed_locked']=True
            doc['parameters']['building.seed']=123
        edited=compile_blueprint(bp.edited(edit))
        self.assertEqual(old_seed,edited.to_dict()['components'][cid]['seed'])
        self.assertEqual(plan(edited).hash,plan(edited).hash)

    def test_fixture_density_removes_ports_dependents_and_scale_changes_vertices(self):
        zero=create_blueprint(distributions=[distribution('fixture.density',0)])
        self.assertFalse(any(c['component_type'] in ('FIXTURE','MEP_ROUTE') for c in zero.to_dict()['components'].values()))
        plan(zero)
        base=create_blueprint()
        enlarged=create_blueprint(distributions=[distribution('fixture.scale',2)])
        def span(bp):
            mesh=next(c.payload['geometry'] for c in plan(bp).components if c.payload['component']['component_type']=='FIXTURE')
            return max(v[0] for v in mesh['vertices'])-min(v[0] for v in mesh['vertices'])
        self.assertAlmostEqual(2*span(base),span(enlarged))

    def test_roof_density_changes_real_mesh_detail(self):
        def roof(value):
            bp=create_blueprint(distributions=[distribution('roof.detail_density',value)])
            return next(c.payload['geometry'] for c in plan(bp).components if c.payload['component']['component_type']=='ROOF')
        zero,full=roof(0),roof(1)
        self.assertEqual([],zero['evidence']['detail_positions'])
        self.assertGreater(len(full['evidence']['detail_positions']),0)
        self.assertGreater(len(full['vertices']),len(zero['vertices']))

    def test_disabling_existing_stage_does_not_resurrect_its_hosts(self):
        bp=create_blueprint('HOUSE')
        def disable(doc):
            document=doc['extensions']['org.buildingcreator.profiles']['documents'][0]
            document['stage_configuration']=[{'stage_type':'ROOF','enabled':False}]
        edited=compile_blueprint(bp.edited(disable))
        types={c['component_type'] for c in edited.to_dict()['components'].values()}
        self.assertFalse(types & {'ROOF','FIXTURE','MEP_ROUTE'})
        self.assertIn('FACADE',types)
        plan(edited)

    def test_disabled_stage_retains_required_host_of_committed_override(self):
        bp=create_blueprint()
        fixture=next(c['component_id'] for c in bp.to_dict()['components'].values() if c['component_type']=='FIXTURE')
        def disable(doc):
            doc['components'][fixture]['state']['override']='OVERRIDDEN'
            doc['extensions']['org.buildingcreator.profiles']['documents'][0]['stage_configuration']=[{'stage_type':'ROOF','enabled':False}]
        edited=compile_blueprint(bp.edited(disable))
        document=edited.to_dict()
        self.assertIn(document['components'][fixture]['host_id'],document['components'])
        plan(edited)

    def test_profile_reference_documents_and_stage_generator_are_resolved(self):
        dist=distribution('window.probability',0)
        rule={'rule_id':stable_id('rule','fixture-scale'),'version':'1.0.0','enabled':True,'priority':1,
              'condition':{'literal':True},'actions':[{'op':'SET','target':'fixture.scale','value':2}]}
        custom=layer(rule_refs=[rule['rule_id']],distribution_refs=[dist['distribution_id']],
                     stage_configuration=[{'stage_type':'FIXTURES','enabled':True,'generator_id':'example.provider.fixture','order':5}])
        bp=create_blueprint(profile_layers=[custom],rules=[rule],distributions=[dist])
        validate(bp.to_dict(),'blueprint')
        self.assertEqual('example.provider.fixture',next(c['generator']['id'] for c in bp.to_dict()['components'].values() if c['component_type']=='FIXTURE'))
        with self.assertRaisesRegex(ValueError,'unresolved'):
            create_blueprint(profile_layers=[custom])

    def test_exact_retains_slots_and_seed_lock_only_locks_seed(self):
        bp=create_blueprint()
        original=bp.to_dict()
        def exact(doc):
            doc['parameters']['authoring.mode']='EXACT'
            doc['parameters']['window.probability']=0
            doc['parameters']['building.floor_count']=50
        exact_bp=compile_blueprint(bp.edited(exact))
        self.assertEqual(original['components'],exact_bp.to_dict()['components'])
        self.assertFalse(any(c.payload['geometry'].get('visible') is False for c in plan(exact_bp).components))
        cid=next(c['component_id'] for c in original['components'].values() if c['component_type']=='ROOF')
        def seed_lock(doc):
            doc['components'][cid]['extensions']['org.buildingcreator.authoring']['seed_locked']=True
            doc['parameters'].update({'building.seed':999,'roof.slope':20})
        changed=compile_blueprint(bp.edited(seed_lock)).to_dict()['components'][cid]
        self.assertEqual(original['components'][cid]['seed'],changed['seed'])
        self.assertEqual(20,changed['parameters']['slope_deg'])

    def test_taper_offset_keeps_openings_and_roof_on_same_envelope(self):
        bp=create_blueprint(parameters={'massing.taper':.3,'massing.offset':.4,'vegetation.count':0})
        document=bp.to_dict(); generated=plan(bp)
        for c in document['components'].values():
            if c['component_type'] in ('OPENING','ROOF'):
                nominal=c['extensions']['org.buildingcreator.authoring']['nominal_position']
                expected=massing_point(nominal,2.8,5,.3,.4)
                self.assertEqual(expected,c['transform']['position'])
        roof=next(c for c in generated.components if c.payload['component']['component_type']=='ROOF')
        payload=roof.payload
        world=[transform_point(v,payload['component']['transform']) for v in payload['geometry']['vertices']]
        # Top footprint shrinks from width 18 to 12.6 and shifts right by 2m.
        self.assertAlmostEqual(-9*.7+2,min(v[0] for v in world),delta=.1)
        self.assertAlmostEqual(9*.7+2,max(v[0] for v in world),delta=.1)
        facade=next(c for c in generated.components if c.payload['component']['semantic']=='FACADE.REGION.FRONT')
        mesh=facade.payload
        at_top=[transform_point(v,mesh['component']['transform']) for v in mesh['geometry']['vertices'] if abs(v[2]-14)<1e-5]
        self.assertTrue(at_top)
        self.assertAlmostEqual(-5*.7,min(v[1] for v in at_top),delta=.1)

    def test_concave_footprint_columns_and_pitched_roof_avoid_missing_quadrant(self):
        bp=create_blueprint('HOUSE',parameters={'building.archetype':'L','vegetation.count':0})
        generated=plan(bp)
        mass=next(c.payload['geometry'] for c in generated.components if c.payload['component']['component_type']=='MASSING')
        self.assertTrue(all(not (x>0 and y>0) for x,y in mass['evidence']['column_centers']))
        roof=next(c.payload for c in generated.components if c.payload['component']['component_type']=='ROOF')
        for face in roof['geometry']['faces']:
            vertices=[roof['geometry']['vertices'][i] for i in face]
            if all(v[2]>.1 for v in vertices):
                centroid=[sum(v[axis] for v in vertices)/len(vertices) for axis in (0,1)]
                self.assertFalse(centroid[0]>.15 and centroid[1]>.15)

    def test_rotated_door_drives_porch_fixture_and_lighting_orientation(self):
        bp=create_blueprint('HOUSE',parameters={'site.orientation':90,'vegetation.count':0})
        components=bp.to_dict()['components'].values()
        door=next(c for c in components if c['semantic']=='OPENING.DOOR.MAIN')
        porch=next(c for c in components if c['semantic']=='EXTERIOR.PORCH')
        self.assertEqual(door['transform']['rotation_quaternion'],porch['transform']['rotation_quaternion'])
        self.assertAlmostEqual(door['transform']['position'][0]+1,porch['transform']['position'][0])
        self.assertAlmostEqual(door['transform']['position'][1],porch['transform']['position'][1])
        fixture=next(c for c in components if c['component_type']=='FIXTURE')
        self.assertEqual(door['transform']['rotation_quaternion'],fixture['transform']['rotation_quaternion'])
        plan(bp)


if __name__=='__main__':
    unittest.main()
