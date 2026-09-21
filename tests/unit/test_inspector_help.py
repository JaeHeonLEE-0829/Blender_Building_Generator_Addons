"""Inspection and help use authoritative data without changing it."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.authoring import create_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.ui.help.content import HELP,stage_help
from building_creator.ui.inspectors.report import inspector_report,stage_overview
from building_creator.core.values import stable_id


class InspectorHelpTests(unittest.TestCase):
    def test_stage_overview_orders_dependencies_and_preserves_disabled_locked_states(self):
        blueprint=create_blueprint('HOUSE',parameters={'vegetation.count':0,'building.floor_count':1,'facade.bays':1})
        def edit(document):
            for node in document['stage_graph']['nodes'].values():
                node['state']='GENERATED'
                if node['stage_type']=='AGING':
                    node['extensions']['org.buildingcreator.profile']={'enabled':False}
                if node['stage_type']=='ROOF':
                    node['state']='LOCKED'; node['dirty_domains']=['GEOMETRY']
        blueprint=blueprint.edited(edit)
        before=blueprint.dumps()
        overview=stage_overview(blueprint)
        rows=overview['stages']; by_id={row['stage_id']:index for index,row in enumerate(rows)}
        for row in rows:
            self.assertTrue(all(by_id[parent]<by_id[row['stage_id']] for parent in row['depends_on']))
        by_type={row['stage_type']:row for row in rows}
        self.assertLess(by_id[by_type['ROOF']['stage_id']],by_id[by_type['FACADE']['stage_id']])
        self.assertTrue(by_type['AGING']['disabled'])
        self.assertEqual('GENERATED',by_type['AGING']['state'])
        self.assertFalse(by_type['AGING']['ready'])
        self.assertTrue(by_type['ROOF']['locked'])
        self.assertTrue(by_type['ROOF']['dirty'])
        self.assertFalse(by_type['ROOF']['ready'])
        self.assertEqual(16,overview['total'])
        self.assertEqual(15,overview['enabled'])
        self.assertEqual(14,overview['ready'])
        self.assertEqual(before,blueprint.dumps())

    def test_pack_localization_and_contextual_help_reach_ui(self):
        from building_creator.sdk import DataPack,runtime_packs
        from building_creator.core.values import canonical_json,digest
        from building_creator.ui.localization.strings import tr
        document={'localization':[{'org.test.ui.caption':{'en':'Custom label','ko':'사용자 문구'}}],
                  'help':[{'org.buildingcreator.help.roof.brief':{'en':'Custom roof help','ko':'사용자 지붕 도움말'}}]}
        manifest={'id':'org.test.ui','name':'UI pack','version':'1.0.0','type':'DATA_PACK',
                  'requires':{'building_creator':'^0.7.0'},'provides':['LOCALIZATION','HELP']}
        runtime_packs.register(DataPack(canonical_json(manifest),canonical_json(document),digest(document)))
        try:
            self.assertEqual('사용자 문구',tr('org.test.ui.caption','KO'))
            self.assertEqual('Custom label',tr('org.test.ui.caption','EN'))
            self.assertEqual('사용자 지붕 도움말',stage_help('ROOF','KO')[0])
        finally:
            runtime_packs.unregister('org.test.ui')
        self.assertEqual('org.test.ui.caption',tr('org.test.ui.caption','KO'))

    def test_all_stage_help_bilingual_detail_and_dependencies(self):
        blueprint=create_blueprint()
        stages=blueprint.to_dict()['stage_graph']['nodes']
        self.assertEqual(set(HELP),{node['stage_type'] for node in stages.values()})
        stage=next(node for node in stages.values() if node['stage_type']=='OPENINGS')
        names={key:node['stage_type'] for key,node in stages.items()}
        for language in ('EN','KO'):
            brief=stage_help('OPENINGS',language,'BRIEF')
            detailed=stage_help('OPENINGS',language,'DETAILED',stage,names)
            self.assertGreater(len(detailed),len(brief))
            self.assertTrue(any('04' in line for line in detailed))
        self.assertNotEqual(stage_help('OPENINGS','EN'),stage_help('OPENINGS','KO'))

    def test_inspectors_preserve_blueprint_and_report_real_sources(self):
        blueprint=create_blueprint(parameters={'vegetation.count':0,'building.floor_count':1,'facade.bays':1})
        blueprint=blueprint.edited(lambda d:d['overrides'].update({'lighting.energy':{'state':'OVERRIDDEN','source':'USER','value':123}}))
        before=blueprint.dumps()
        report=inspector_report(blueprint,kind='PROVENANCE')
        self.assertEqual(123,report['parameters']['lighting.energy']['resolved_value'])
        self.assertEqual('PROPERTY_OVERRIDE',report['parameters']['lighting.energy']['sources'][-1]['source'])
        cid=next(key for key,c in blueprint.to_dict()['components'].items() if c['component_type']=='MASSING')
        dependencies=inspector_report(blueprint,component_id=cid,kind='DEPENDENCIES')
        self.assertGreater(len(dependencies['dependents']),0)
        self.assertEqual(before,blueprint.dumps())

    def test_rule_inspector_includes_saved_effects(self):
        blueprint=create_blueprint(parameters={'vegetation.count':0,'building.floor_count':1,'facade.bays':1})
        rule_id=stable_id('rule','inspector')
        def edit(document):
            document['rules'][rule_id]={'rule_id':rule_id,'version':'1.0.0','priority':1,'enabled':True,
                'condition':{'literal':True},'actions':[{'op':'SET','target':'window.width','value':.4}]}
        blueprint=blueprint.edited(edit)
        compiled,plan,_=BuildingService(None,None).prepare(blueprint)
        report=inspector_report(compiled,plan,kind='RULES')
        self.assertIn(rule_id,report['rules'])
        self.assertTrue(report['plan_matches_blueprint'])
        self.assertTrue(any(values.get('window.width')==.4 for values in report['saved_rule_results'].values()))

    def test_finish_report_counts_saved_geometry_without_changes(self):
        blueprint=create_blueprint(parameters={'vegetation.count':0,'building.floor_count':1,'facade.bays':1})
        compiled,plan,_=BuildingService(None,None).prepare(blueprint)
        before=(compiled.dumps(),plan.hash)
        report=inspector_report(compiled,plan,kind='PERFORMANCE')
        self.assertEqual(len(plan.components),report['validation_metrics']['components'])
        meshes=[c.payload['geometry'] for c in plan.components if c.payload['geometry']['kind']=='MESH']
        self.assertEqual(sum(len(g['vertices']) for g in meshes),report['validation_metrics']['vertices'])
        self.assertEqual(sum(len(g['faces']) for g in meshes),report['metrics']['faces'])
        self.assertGreater(report['metrics']['plan_payload_bytes'],0)
        self.assertTrue(report['guidance'])
        self.assertEqual(before,(compiled.dumps(),plan.hash))

    def test_incident_inspector_keeps_root_and_consequences_distinct(self):
        from building_creator.application.services.diagnostics import Diagnostics
        from building_creator.ui.inspectors.report import incident_report
        collector=Diagnostics()
        context=collector.operation()
        root=collector.report('BC.ASSET.MISSING',context,actual='Unavailable exact version')
        child=collector.report('BC.GEN.POSTCONDITION_FAILED',context,cause=root)
        before=collector.records
        report=incident_report(collector)
        self.assertEqual(root,report['root_diagnostic']['diagnostic_id'])
        self.assertEqual([child],[record['diagnostic_id'] for record in report['consequences']])
        self.assertEqual('ERROR',report['system_status']['health'])
        self.assertEqual(2,report['system_status']['counts']['ERROR'])
        self.assertEqual(before,collector.records)


if __name__=='__main__':
    unittest.main()
