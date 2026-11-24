from copy import deepcopy
from pathlib import Path
import unittest,zipfile,types,sys
from unittest.mock import patch
from building_creator.core.values import new_id
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.compositing import validate
from test_compositing import ready


def config():
    c=ready();c['tail_inputs']=[{'source_id':new_id('csrc'),'node_path':[1,2],'layer':'Actual Layer','inputs':{'Image':{**c['inputs']['FULL'],'layer':'Actual Layer','channel':'Combined'}}}];return c


class CompositorTailAuthorityTests(unittest.TestCase):
    def test_authoring_is_deterministic_and_keeps_extensions_and_ids(self):
        c=config();c['tail_inputs'][0]['future']={'keep':[1,False]};doc=SceneLookDocument().composite(c,lighting_active=False);raw=doc.dumps();plan=doc.plan()
        self.assertEqual(plan,doc.plan());self.assertEqual(raw,doc.dumps());self.assertEqual(raw,SceneLookDocument.loads(raw).dumps())
        updated=doc.composite({'background':{'color':{'ev':1.}}},lighting_active=False)
        self.assertEqual(c['tail_inputs'],updated.data['compositing']['tail_inputs'])
        with self.assertRaisesRegex(ValueError,'미지 데이터'):doc.composite({'tail_inputs':[]},lighting_active=False)

    def test_duplicate_paths_ids_domains_and_legacy_auxiliary_are_blocked(self):
        c=config();validate(c)
        for mutate in (lambda d:d['tail_inputs'].append(deepcopy(d['tail_inputs'][0])),lambda d:d['tail_inputs'][0].update(node_path=[True]),lambda d:d['tail_inputs'][0]['inputs']['Image'].update(size=[8,16]),lambda d:d.update(composition_version='1.0.0'),lambda d:d['tail_inputs'][0]['inputs']['Image'].update(channel='Alpha'),lambda d:d['tail_inputs'][0]['inputs']['Image'].update(layer='Wrong'),lambda d:d['tail_inputs'][0]['inputs']['Image'].update(alpha='DATA')):
            d=deepcopy(c);mutate(d)
            with self.assertRaises(ValueError):validate(d)

    def test_actual_229_reader_keeps_new_document_readonly_and_old_bytes_unchanged(self):
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.229.zip'
        with zipfile.ZipFile(archive) as z:code=z.read('building_creator/core/scene_look.py');old_comp=z.read('building_creator/core/compositing.py')
        scope={'__name__':'actual_229_look_reader'};exec(compile(code,'actual229ZIP/core/scene_look.py','exec'),scope)
        doc=SceneLookDocument().composite(config(),lighting_active=False);copy=scope['SceneLookDocument'].loads(doc.dumps());self.assertTrue(copy.read_only);self.assertEqual(doc.dumps(),copy.dumps())
        with self.assertRaises(ValueError):copy.plan()
        legacy=deepcopy(doc.data);legacy['version']='1.2.0';legacy['compositing']['composition_version']='1.0.0';legacy['compositing'].pop('tail_inputs')
        module=types.ModuleType('building_creator.core.compositing');exec(compile(old_comp,'actual229ZIP/core/compositing.py','exec'),module.__dict__)
        with patch.dict(sys.modules,{'building_creator.core.compositing':module}):previous=scope['SceneLookDocument'](legacy)
        current=SceneLookDocument.loads(previous.dumps())
        self.assertEqual(previous.dumps(),current.dumps());self.assertEqual(previous.plan(),current.plan())


if __name__=='__main__':unittest.main()
