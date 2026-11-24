from copy import deepcopy
import json
import unittest
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.lighting_presets import LightingPreset

class LightingPresets(unittest.TestCase):
    def test_template_never_adopts_source_scene_identity_or_changes_either_input(self):
        source=SceneLookDocument().controls({'strength':.7,'sun_energy':3});target=SceneLookDocument();a,b=source.dumps(),target.dumps();preset=LightingPreset.capture(source,'저녁');raw=preset.dumps();desired=preset.apply(target);self.assertEqual(target.building_id,desired.building_id);self.assertNotEqual(source.building_id,desired.building_id);self.assertEqual(.7,desired.data['lighting']['strength']);self.assertEqual(a,source.dumps());self.assertEqual(b,target.dumps());self.assertEqual(raw,preset.dumps());self.assertEqual(raw,LightingPreset.loads(raw).dumps())
    def test_opaque_metadata_retained_and_conflict_is_explicit(self):
        source=SceneLookDocument().edited(lambda d:(d.update(future_root={'a':1}),d['extensions'].update(future={'x':[1,2]}),d['lighting'].update(future_setting={'keep':True})));preset=LightingPreset.capture(source,'opaque');target=SceneLookDocument().edited(lambda d:d['extensions'].update(another='keep'));result=preset.apply(target);self.assertEqual({'a':1},result.data['future_root']);self.assertEqual({'x':[1,2]},result.data['extensions']['future']);self.assertEqual('keep',result.data['extensions']['another']);self.assertEqual({'keep':True},result.data['lighting']['future_setting'])
        conflict=target.edited(lambda d:d['extensions'].update(future={'x':[3]}))
        with self.assertRaisesRegex(ValueError,'충돌'):preset.apply(conflict)
        self.assertEqual({'x':[3]},conflict.data['extensions']['future'])
    def test_resolved_hdri_is_explicit_verified_binding_is_retained(self):
        src=SceneLookDocument().controls({'preset':'HDRI','hdri':'assets/source.exr','hdri_source':{'sha256':'a'*64,'size':128}});preset=LightingPreset.capture(src,'HDRI');desired=preset.apply(SceneLookDocument(),resolved_hdri='C:/explicit/source.exr');self.assertEqual('C:/explicit/source.exr',desired.data['lighting']['hdri']);self.assertEqual(src.data['lighting']['hdri_source'],desired.data['lighting']['hdri_source']);self.assertEqual('assets/source.exr',preset.data['look']['lighting']['hdri'])
    def test_newer_format_raw_exact_and_invalid_or_duplicate_keys_blocked(self):
        p=LightingPreset.capture(SceneLookDocument(),'future');d=deepcopy(p.data);d['version']='2.0.0';raw='\n '+__import__('json').dumps(d,ensure_ascii=False,indent=3)+'\n';future=LightingPreset.loads(raw);self.assertTrue(future.read_only);self.assertEqual(raw,future.dumps())
        with self.assertRaises(ValueError):future.apply(SceneLookDocument())
        with self.assertRaisesRegex(ValueError,'중복'):LightingPreset.loads('{"format":"a","format":"b"}')
        with self.assertRaises(ValueError):LightingPreset.capture(SceneLookDocument(),' ')
        with self.assertRaises(ValueError):LightingPreset.capture(SceneLookDocument().edited(lambda d:d.update(active=False)),'Restore')
    def test_lighting_template_cannot_enable_compositing(self):
        src=SceneLookDocument().edited(lambda d:d['compositing'].update(enabled=True));p=LightingPreset.capture(src,'unsupported composition')
        with self.assertRaisesRegex(ValueError,'합성'):p.apply(SceneLookDocument())

    def test_all_supported_compositor_looks_make_portable_lighting(self):
        from test_compositing import ready
        from test_compositing_prepared import config
        from test_compositor_sequence import results
        from building_creator.core.compositor_sequence import assemble
        from building_creator.core.values import new_id
        target=SceneLookDocument().composite(config(),lighting_active=True)
        rows=results()
        for row in rows:
            row.pop('extensions')
            row['settings']['prepared_tail']['tree_id']=new_id('ctail')
        series=assemble(rows[0]['settings'],1,5,2,rows,source_set_id=new_id('cset'),source_frame=1,
                        frame_rate={'fps':24,'fps_base':1.})
        for minor in range(2,8):
            with self.subTest(minor=minor):
                settings=ready() if minor<4 else config()
                if minor==7:settings=series
                elif minor>=4:settings['prepared_tail']['version']=minor-3
                elif minor==3:
                    ref=dict(settings['inputs']['FULL'],layer='ViewLayer',channel='Combined')
                    settings['tail_inputs']=[dict(source_id=new_id('csrc'),node_path=[0],layer='ViewLayer',
                                                  inputs={'Image':ref})]
                settings['composition_version']=f'1.{minor-2}.0'
                source=deepcopy(target.data)
                source.update(version=f'1.{minor}.0',compositing=settings)
                source['lighting']['strength']=.81
                doc=SceneLookDocument(source)
                template=LightingPreset.capture(doc,'Lights only')
                self.assertEqual('1.1.0',template.data['look']['version'])
                self.assertEqual({'enabled':False,'scope':'BACKGROUND'},template.data['look']['compositing'])
                updated=LightingPreset.loads(template.dumps()).apply(target)
                self.assertEqual(.81,updated.data['lighting']['strength'])
                self.assertEqual(target.data['compositing'],updated.data['compositing'])
                self.assertEqual(source,doc.data)
        series['sequence']['frames'][0]['extensions']={'vendor':{'keep':True}}
        opaque=SceneLookDocument(dict(source,compositing=series))
        with self.assertRaisesRegex(ValueError,'미지 데이터'):LightingPreset.capture(opaque,'Opaque frame')

    def test_unknown_frame_data_blocks_capture_and_old_bound_presets_stay_read_only(self):
        from test_compositing_prepared import config
        for key in ('capture','prepared_tail','inputs'):
            with self.subTest(key=key):
                settings=config()
                record=settings[key]['FULL'] if key=='inputs' else settings[key]
                record['vendor']={'keep':[1,2]}
                doc=SceneLookDocument().composite(settings,lighting_active=True)
                before=doc.dumps()
                with self.assertRaisesRegex(ValueError,'미지 데이터'):LightingPreset.capture(doc,'Bound')
                data=LightingPreset.capture(SceneLookDocument(),'Existing').data
                data['look']=doc.data
                raw='\n'+json.dumps(data,indent=2)
                old=LightingPreset.loads(raw)
                self.assertTrue(old.read_only)
                self.assertEqual(raw,old.dumps())
                with self.assertRaises(ValueError):old.apply(SceneLookDocument())
                self.assertEqual(before,doc.dumps())

    def test_old_empty_placeholders_still_apply_and_wrong_container_is_protected(self):
        data=LightingPreset.capture(SceneLookDocument(),'Existing').data
        comp=data['look']['compositing']
        comp.update(inputs={},prepared_tail={},tail_inputs=[],sequence={},extensions={'vendor':{'keep':True}})
        target=SceneLookDocument()
        preset=LightingPreset.loads(json.dumps(data))
        self.assertFalse(preset.read_only)
        self.assertEqual(comp['extensions'],preset.apply(target).data['compositing']['extensions'])
        self.assertEqual(data,preset.data)
        comp['tail_inputs']={}
        raw=json.dumps(data,indent=3)
        malformed=LightingPreset.loads(raw)
        self.assertTrue(malformed.read_only)
        self.assertEqual(raw,malformed.dumps())
        with self.assertRaises(ValueError):malformed.apply(target)
