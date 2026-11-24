from array import array
from copy import deepcopy
import base64,hashlib,unittest,zlib

from building_creator.application.commands import material_resources as resources
from building_creator.core.values import digest


def node(kind,inputs=(),outputs=(),references=None):
    socket=lambda name:{'name':name,'type':'NodeSocketFloat'}
    return {'type':kind,'settings':{'properties':{},'custom':{}},'inputs':list(map(socket,inputs)),'outputs':list(map(socket,outputs)),
            'references':references or {},'extra':{}}


def graph():
    return {'backend':{'family':'Blender','version':[5,2],'kind':'SHADER'},'material':{'properties':{},'custom':{}},'root':'t0',
            'trees':{'t0':{'settings':{'properties':{},'custom':{}},'interface':[],
                'nodes':[node('ShaderNodeBsdfPrincipled',outputs=['BSDF']),node('ShaderNodeOutputMaterial',inputs=['Surface'])],
                'links':[[0,0,1,0]]}},'images':{},'extensions':{'vendor':{'opaque':['never rewrite',1]}}}


class MaterialResources(unittest.TestCase):
    def test_image_metadata_is_versioned_hashed_and_requires_explicit_reader_capability(self):
        metadata={'properties':{'display_aspect':[.75,1.25],'use_view_as_render':True,'seam_margin':12},'custom':{'vendor':{'unknown':['retain',3]}}}
        item=resources.image(bytes(16),1,1,color_space='sRGB',metadata=metadata);g=graph();key='img_'+digest(item);g['images'][key]=item
        g['trees']['t0']['nodes'].append(node('ShaderNodeTexImage',references={'image':key}))
        record=resources.record(g);self.assertEqual('1.1.0',record['version']);self.assertIn(resources.IMAGE_METADATA_CAPABILITY,resources.required_capabilities([record]));self.assertEqual(g,resources.validate(record))
        old=deepcopy(record);old['version']='1.0.0'
        with self.assertRaisesRegex(ValueError,'1.1'):resources.validate(old)
        self.assertEqual('1.0.0',resources.record(graph())['version'])
        for properties,custom in (({'filepath':'never resolve this'},{}),({}, {'bc_static_material_image_v1':'never inject'}),({'display_aspect':[0,1]},{})):
            with self.assertRaises(ValueError):resources.image(bytes(16),1,1,color_space='sRGB',metadata={'properties':properties,'custom':custom})
    def test_graph_roundtrip_is_defensive_deterministic_and_preserves_unknown_extensions(self):
        original=graph();before=deepcopy(original);record=resources.record(original);copy=resources.validate(record)
        self.assertEqual(before,copy);copy['extensions']['vendor']['opaque'][0]='changed'
        self.assertEqual(before,original);self.assertEqual(resources.record(before),record)
    def test_HDR_negative_and_alpha_pixels_are_exact_content_dependencies(self):
        raw=array('f',[-.5,12.25,2.,.375]).tobytes();image=resources.image(raw,1,1,color_space='Linear Rec.709')
        self.assertEqual(raw,resources.image_bytes(image));g=graph();key='img_'+digest(image);g['images'][key]=image
        g['trees']['t0']['nodes'].append(node('ShaderNodeTexImage',outputs=['Color'],references={'image':key}))
        self.assertEqual(g,resources.validate(resources.record(g)))
    def test_changed_payload_or_graph_never_accepts_old_hash(self):
        g=resources.record(graph());g['graph']['material']['diffuse_color']=[.1,.2,.3,1]
        with self.assertRaisesRegex(ValueError,'hash'):resources.validate(g)
        image=resources.image(bytes(16),1,1,color_space='sRGB');image['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'hash'):resources.image_bytes(image)
    def test_compression_bomb_trailing_stream_and_partial_pixels_are_blocked(self):
        image=resources.image(bytes(16),1,1,color_space='sRGB')
        for raw in (zlib.compress(bytes(1000000)),zlib.compress(bytes(16))+b'user data',zlib.compress(bytes(15))):
            bad=deepcopy(image);bad['payload']=base64.b64encode(raw).decode()
            with self.assertRaisesRegex(ValueError,'bytes'):resources.image_bytes(bad)
        bad=deepcopy(image);bad['width']=2**30
        with self.assertRaisesRegex(ValueError,'64MiB'):resources.image_bytes(bad)
    def test_missing_group_socket_or_image_and_group_cycles_block_without_mutation(self):
        for change in (lambda g:g['trees']['t0']['nodes'].append(node('ShaderNodeGroup',references={'tree':'missing'})),
                       lambda g:g['trees']['t0']['links'].append([0,999,1,0]),
                       lambda g:g['trees']['t0']['nodes'].append(node('ShaderNodeTexImage',references={'image':'missing'})),
                       lambda g:g['trees']['t0']['nodes'].append(node('ShaderNodeGroup',references={'tree':'t0'}))):
            g=graph();change(g);before=deepcopy(g)
            with self.assertRaises(ValueError):resources.record(g)
            self.assertEqual(before,g)
    def test_script_nodes_future_formats_and_unused_payloads_fail_explicitly(self):
        g=graph();g['trees']['t0']['nodes'].append(node('ShaderNodeScript'))
        with self.assertRaisesRegex(ValueError,'Executable'):resources.record(g)
        value=resources.record(graph());value['version']='9.0.0'
        with self.assertRaisesRegex(ValueError,'version'):resources.validate(value)
        g=graph();g['trees']['unused']=deepcopy(g['trees']['t0'])
        with self.assertRaisesRegex(ValueError,'Unused'):resources.record(g)
        with self.assertRaisesRegex(ValueError,'non-finite'):
            resources.image(array('f',[0,float('nan'),0,1]).tobytes(),1,1,color_space='sRGB')


if __name__=='__main__':unittest.main()
