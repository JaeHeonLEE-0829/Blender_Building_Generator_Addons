from copy import deepcopy
import struct,unittest
from building_creator.core.compositor_plates import header
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.lighting_presets import LightingPreset
from test_compositing import ready


def part(name='',*,pixel=2,size=(8,8)):
    def attr(key,kind,value):return key.encode()+b'\0'+kind.encode()+b'\0'+struct.pack('<I',len(value))+value
    channel=(name+'.' if name else '')+'R'
    return attr('channels','chlist',channel.encode()+b'\0'+struct.pack('<iB3xii',pixel,0,1,1)+b'\0')+attr('compression','compression',b'\x03')+attr('dataWindow','box2i',struct.pack('<4i',0,0,size[0]-1,size[1]-1))+attr('type','string',b'scanlineimage')+(attr('name','string',name.encode()) if name else b'')+b'\0'


class CompositingBindingTests(unittest.TestCase):
    def test_native_flat_multipart_domain_and_float32_are_checked(self):
        encoded=b'v/1\x01'+struct.pack('<I',0x1402)+part('ViewLayer.Combined')+part('ViewLayer.Depth')+b'\0'+b'encoded pixels'
        parsed=header(encoded);self.assertEqual([8,8],parsed['size']);self.assertEqual(2,len(parsed['parts']))
        for broken in (encoded[:-len(b'encoded pixels')],b'v/1\x01'+struct.pack('<I',2)+part(pixel=1)+b'pixels',b'v/1\x01'+struct.pack('<I',0x1402)+part('a')+part('b',size=(16,8))+b'\0pixels'):
            with self.assertRaises(ValueError):header(broken)

    def test_capture_replaces_all_explicit_role_bindings_without_stale_emission(self):
        c=ready();c['inputs']['EMISSION']={**c['inputs']['FULL'],'image_id':c['inputs']['BACKGROUND']['image_id']};old=SceneLookDocument().composite(c,lighting_active=False);updated=old.composite({'inputs':ready()['inputs']},lighting_active=False)
        self.assertNotIn('EMISSION',updated.data['compositing']['inputs']);self.assertIn('EMISSION',old.data['compositing']['inputs'])
        c=deepcopy(c);c['inputs']['FULL']['future']={'keep':True};old=SceneLookDocument().composite(c,lighting_active=False)
        with self.assertRaisesRegex(ValueError,'미지 데이터'):old.composite({'inputs':ready()['inputs']},lighting_active=False)

    def test_lighting_template_does_not_transport_captured_inputs_or_replace_active_effects(self):
        c=ready();c['background']['color']['future']={'keep':True};doc=SceneLookDocument().composite(c,lighting_active=True);raw=doc.dumps();template=LightingPreset.capture(doc,'Only lighting');self.assertEqual('1.1.0',template.data['look']['version']);self.assertFalse(template.data['look']['compositing']['enabled']);self.assertNotIn('inputs',template.data['look']['compositing']);self.assertEqual(raw,doc.dumps())
        target=SceneLookDocument().composite(ready(),lighting_active=True);updated=template.apply(target);self.assertTrue(updated.data['compositing']['enabled']);self.assertEqual(target.data['compositing']['inputs'],updated.data['compositing']['inputs']);self.assertEqual({'keep':True},updated.data['compositing']['background']['color']['future'])

    def test_compositor_only_does_not_export_unrealized_default_lighting(self):
        doc=SceneLookDocument().composite(ready(),lighting_active=False)
        with self.assertRaisesRegex(ValueError,'비활성 조명'):LightingPreset.capture(doc,'No default lighting')
