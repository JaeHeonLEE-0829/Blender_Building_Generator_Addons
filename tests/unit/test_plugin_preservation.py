"""Absent plugin state survives ordinary slot regeneration and fails closed."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint,compile_blueprint
from building_creator.generators.building import BuildingGenerator
from building_creator.core.contracts.generation import GenerationContext


class PluginPreservationTests(unittest.TestCase):
    def test_unknown_component_extension_survives_auto_parameter_edit(self):
        blueprint=create_blueprint('HOUSE',parameters={'vegetation.count':0})
        cid=next(key for key,c in blueprint.to_dict()['components'].items() if c['component_type']=='OPENING')
        value={'schema_version':8,'opaque_data':{'nested':[1,{'retain':True}]}}
        def attach(document):
            document['components'][cid]['extensions']['org.absent.plugin']=value
        blueprint=blueprint.edited(attach)
        changed=blueprint.edited(lambda d:d['parameters'].update({'window.width':1.23}))
        compiled=compile_blueprint(changed)
        self.assertEqual(value,compiled.to_dict()['components'][cid]['extensions']['org.absent.plugin'])
        self.assertEqual(value,blueprint.to_dict()['components'][cid]['extensions']['org.absent.plugin'])

    def test_missing_custom_generator_is_not_replaced_by_builtin(self):
        blueprint=create_blueprint('HOUSE',parameters={'vegetation.count':0})
        cid=next(key for key,c in blueprint.to_dict()['components'].items() if c['component_type']=='OPENING')
        generator={'id':'org.absent.custom_window','version':'1.0.0','api_version':1}
        blueprint=blueprint.edited(lambda d:d['components'][cid].update(generator=generator))
        compiled=compile_blueprint(blueprint)
        self.assertEqual(generator,compiled.to_dict()['components'][cid]['generator'])
        with self.assertRaisesRegex(ValueError,'Missing generator'):
            BuildingGenerator().generate(GenerationContext(compiled))
        self.assertEqual(generator,blueprint.to_dict()['components'][cid]['generator'])


if __name__=='__main__':
    unittest.main()
