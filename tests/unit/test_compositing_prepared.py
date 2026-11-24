from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import sys,types,unittest,zipfile
from building_creator.core.compositing import validate
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.values import new_id
from building_creator.generators.compositing import compile_graph
from test_compositing import ready


def config():
    c=ready();c['capture']={'version':2,'mode':'FIXED_FRAME','source_set_id':new_id('cset'),'engine':'BLENDER_EEVEE','layer':'ViewLayer','frame':20,'subframe':0.,'output':'ISOLATED','output_scene_id':new_id('cscene'),'size':[16,16]};c['prepared_tail']={'version':1,'tree_id':new_id('ctail'),'sha256':'1'*64,'inputs':{}};return c


class PreparedCompositingTests(unittest.TestCase):
    def test_actual_stages_keep_global_correction_after_preserved_vfx_tail(self):
        c=config();c['background']['color']['ev']=1.;c['global']['color']['ev']=2.;raw=deepcopy(c);owner=new_id('look');graph=compile_graph(owner,c)
        self.assertEqual(c,raw);self.assertEqual(graph,compile_graph(owner,c));self.assertEqual(['BACKGROUND','VFX_BODY_TRANSMISSION_EMISSION','PRESERVED_SOURCE_TAIL','GLOBAL','OUTPUT_COLOR_MANAGEMENT'],graph['order'])
        pre=graph['stages']['PRE'];post=graph['stages']['POST'];self.assertTrue(any(n['role']=='background/ev' for n in pre['nodes']));self.assertFalse(any(n['role']=='global/ev' for n in pre['nodes']));self.assertTrue(any(n['role']=='global/ev' for n in post['nodes']));self.assertFalse(any(n['role'].startswith('background/') for n in post['nodes']));self.assertFalse({n['node_id'] for n in pre['nodes']}&{n['node_id'] for n in post['nodes']})

    def test_output_and_prepared_resource_contracts_are_explicit(self):
        c=config();validate(c)
        for mutate in (lambda d:d['capture'].update(output='GUESS'),lambda d:d['capture'].update(size=[32,16]),lambda d:d.update(prepared_tail={}),lambda d:d.update(composition_version='1.1.0'),lambda d:d['prepared_tail'].update(sha256='invalid')):
            changed=deepcopy(c);mutate(changed)
            with self.assertRaises(ValueError):validate(changed)

    def test_unknown_prepared_fields_survive_controls_and_block_replacement(self):
        c=config();c['prepared_tail']['future']={'keep':True};doc=SceneLookDocument().composite(c,lighting_active=False);raw=doc.dumps();updated=doc.composite({'global':{'color':{'ev':1.}}},lighting_active=False)
        self.assertEqual(c['prepared_tail'],updated.data['compositing']['prepared_tail']);self.assertEqual(raw,doc.dumps())
        with self.assertRaisesRegex(ValueError,'미지 데이터'):doc.composite({'prepared_tail':{}},lighting_active=False)

    def test_provider_default_profile_requires_new_reader_and_preserves_extensions(self):
        c=config();c['prepared_tail']['version']=2;validate(c)
        old=deepcopy(c);old['composition_version']='1.2.0'
        with self.assertRaisesRegex(ValueError,'새 공개'):validate(old)
        doc=SceneLookDocument().composite(c,lighting_active=False)
        self.assertEqual('1.7.0',doc.data['version'])
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.239.zip'
        with zipfile.ZipFile(archive) as z:code=z.read('building_creator/core/scene_look.py')
        scope={'__name__':'actual239_look_reader'};exec(compile(code,'actual239ZIP/core/scene_look.py','exec'),scope)
        previous=scope['SceneLookDocument'].loads(doc.dumps());self.assertTrue(previous.read_only);self.assertEqual(doc.dumps(),previous.dumps())

    def test_captured_color_requires_new_format_and_actual246_reader_is_readonly(self):
        c=config();c['prepared_tail']['version']=3;validate(c);older=deepcopy(c);older['composition_version']='1.3.0'
        with self.assertRaisesRegex(ValueError,'출력 색'):validate(older)
        doc=SceneLookDocument().composite(c,lighting_active=False)
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.246.zip') as z:code=z.read('building_creator/core/scene_look.py')
        scope={'__name__':'actual246_look_reader'};exec(compile(code,'actual246ZIP/core/scene_look.py','exec'),scope)
        previous=scope['SceneLookDocument'].loads(doc.dumps());self.assertTrue(previous.read_only);self.assertEqual(doc.dumps(),previous.dumps())
        raw=deepcopy(doc.data);raw['version']='1.5.0';raw['compositing']['composition_version']='1.3.0';raw['compositing']['prepared_tail']['version']=2
        legacy=SceneLookDocument(raw);self.assertEqual(raw,legacy.data);self.assertFalse(legacy.read_only);self.assertEqual(legacy.dumps(),SceneLookDocument.loads(legacy.dumps()).dumps())

    def test_actual232_reader_preserves_new_document_readonly(self):
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.232.zip'
        with zipfile.ZipFile(archive) as z:code=z.read('building_creator/core/scene_look.py')
        scope={'__name__':'actual232_look_reader'};exec(compile(code,'actual232ZIP/core/scene_look.py','exec'),scope);doc=SceneLookDocument().composite(config(),lighting_active=False);old=scope['SceneLookDocument'].loads(doc.dumps());self.assertTrue(old.read_only);self.assertEqual(doc.dumps(),old.dumps())
        with self.assertRaises(ValueError):old.plan()
