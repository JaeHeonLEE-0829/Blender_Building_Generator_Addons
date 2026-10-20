"""Real materials, image channels, shared trims and protected incremental edits."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
import bpy
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,material_facts,object_facts
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.values import digest


class SurfaceTests(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.data.scenes.new('Surface test')
        self.adapter=BlenderExecutionAdapter(self.scene)
        self.service=BuildingService(self.adapter,Diagnostics())
        self.temp=tempfile.TemporaryDirectory()
        im=bpy.data.images.new('Test color and data',width=8,height=8)
        im.pixels[:]=[.2,.4,.8,1]*64
        im.filepath_raw=str(Path(self.temp.name)/'texture.png')
        im.file_format='PNG'; im.save()
        self.path=im.filepath_raw

    def tearDown(self):
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        self.temp.cleanup()

    def test_procedural_finishes_and_mapping_generate_usable_surfaces(self):
        for finish in ('SMOOTH','PLASTER','BRICK','CONCRETE','STONE','WOOD','TILE'):
            for mapping in ('UV','OBJECT','GENERATED','TRIPLANAR'):
                mat=self.adapter.material('wall',{'material.surface_version':2,'material.wall_texture':finish,
                    'material.mapping':mapping,'material.texture_width':.6,'material.texture_height':.24})
                shader=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
                self.assertTrue(shader.inputs['Base Color'].is_linked)
                if finish!='SMOOTH':
                    self.assertTrue(shader.inputs['Normal'].is_linked)
                self.assertEqual(2,mat.get('bc_surface_version'))
        brick=self.adapter.material('wall',{'material.surface_version':2,'material.wall_texture':'BRICK'})
        shader=next(n for n in brick.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        bump=shader.inputs['Normal'].links[0].from_node
        self.assertAlmostEqual(.008,bump.inputs['Distance'].default_value)
        self.assertEqual('SUBTRACT',bump.inputs['Height'].links[0].from_node.operation)

    def test_image_data_spaces_and_observed_pixel_edits(self):
        p={'material.surface_version':2,'material.wall_texture':'IMAGE'}
        p.update({'material.texture_'+channel+'_image':self.path for channel in ('color','roughness','normal','height')})
        mat=self.adapter.material('wall',p)
        images=[n.image for n in mat.node_tree.nodes if n.type=='TEX_IMAGE']
        self.assertEqual({'sRGB','Non-Color'},{im.colorspace_settings.name for im in images})
        color=next(im for im in images if im.colorspace_settings.name=='sRGB')
        data=next(im for im in images if im.colorspace_settings.name=='Non-Color')
        self.assertNotEqual(color.as_pointer(),data.as_pointer())
        before=digest(material_facts(mat))
        color.pixels[0]=.95
        self.assertNotEqual(before,digest(material_facts(mat)))
        self.assertNotEqual(mat.as_pointer(),self.adapter.material('wall',p).as_pointer())

    def test_trim_shares_opaque_material_and_records_face_rows(self):
        bp=create_blueprint('HOUSE',parameters={'vegetation.count':0,'material.surface_version':2,
            'material.wall_texture':'TRIM','material.texture_color_image':self.path,'building.floor_count':1})
        bp,plan,_=self.service.generate(bp)
        materials={m.as_pointer() for o in self.scene.objects if o.type=='MESH'
                   for m in o.data.materials if m.get('bc_surface_version')==2}
        self.assertEqual(1,len(materials))
        wall=next(o for o in self.scene.objects if o.get('bc_semantic','').startswith('FACADE.REGION'))
        roof=next(o for o in self.scene.objects if o.get('bc_semantic','').startswith(('ROOF.PITCHED','ROOF.FLAT')))
        self.assertEqual(wall.data.materials[0],roof.data.materials[0])
        self.assertTrue(all(v.value==0 for v in wall.data.attributes['bc_trim_row'].data))
        # Pitched roof end caps use wall material; slopes use the roof strip.
        self.assertIn(2,{v.value for v in roof.data.attributes['bc_trim_row'].data})
        self.assertTrue({v.value for v in roof.data.attributes['bc_trim_row'].data}.issubset({0,2,4}))
        self.assertEqual([],self.service.health(bp,plan))
        wall.data.attributes['bc_trim_row'].data[0].value=4
        self.assertTrue(self.service.health(bp,plan))
        from building_creator.blender.adapters.editing import resolve_edit
        bp,plan=resolve_edit(self.scene,wall,bp,plan,'ACCEPT',Diagnostics())
        bp,plan,_=self.service.generate(bp.edited(lambda d:d['parameters'].update({'aging.strength':.25})),plan)
        self.assertEqual(4,wall.data.attributes['bc_trim_row'].data[0].value)
        self.assertEqual([],self.service.health(bp,plan))

    def test_incremental_surface_edits_preserve_objects_uvs_and_rollback_missing_image(self):
        bp=create_blueprint('HOUSE',parameters={'vegetation.count':0,'building.floor_count':1})
        bp,plan,_=self.service.generate(bp)
        before={o['bc_component_id']:(o.as_pointer(),object_facts(o)) for o in self.scene.objects}
        bp,plan,_=self.service.generate(bp.edited(lambda d:d['parameters'].update({'material.wall_texture':'BRICK'})),plan)
        for o in self.scene.objects:
            pointer,facts=before[o['bc_component_id']]
            self.assertEqual(pointer,o.as_pointer())
            if o.type=='MESH':
                self.assertEqual(facts['vertices'],object_facts(o)['vertices'])
                self.assertEqual(facts['uv_layers'],object_facts(o)['uv_layers'])
        signature=self.adapter.snapshot_signature(bp.building_id)
        invalid=bp.edited(lambda d:d['parameters'].update({'material.wall_texture':'IMAGE',
            'material.texture_color_image':str(Path(self.temp.name)/'absent.png')}))
        with self.assertRaises(TransactionFailure):
            self.service.generate(invalid,plan)
        self.assertEqual(signature,self.adapter.snapshot_signature(bp.building_id))
        self.assertEqual([],self.service.health(bp,plan))

    def test_toon_lighting_is_separate_from_texture_and_has_real_eevee_option(self):
        for lighting in ('ART','SCENE'):
            mat=self.adapter.material('wall',{'material.surface_version':2,'material.wall_texture':'BRICK',
                'material.style':'NPR','material.toon_lighting':lighting,'material.toon_steps':4})
            output=next(n for n in mat.node_tree.nodes if n.type=='OUTPUT_MATERIAL')
            self.assertEqual('EMISSION',output.inputs['Surface'].links[0].from_node.type)
            self.assertEqual(lighting=='SCENE',any(n.bl_idname=='ShaderNodeShaderToRGB' for n in mat.node_tree.nodes))
            ramp=next(n for n in mat.node_tree.nodes if n.type=='VALTORGB')
            self.assertEqual(4,len(ramp.color_ramp.elements))


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful():
        raise SystemExit(1)
