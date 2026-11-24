"""Save As path remapping is equivalent; different files and real edits are not."""
from pathlib import Path
import unittest
import bpy
from building_creator.blender.observation import fingerprint
from building_creator.blender.adapters.execution import material_fingerprint,stamp_material


class ObservationPathTests(unittest.TestCase):
    root=None

    def fixture(self,version):
        root=self.root;root.mkdir(exist_ok=True)
        image=bpy.data.images.new('Prepared path test PNG',width=2,height=2,alpha=True)
        image.pixels[:]=[.2,.4,.6,1]*4
        path=root/('source-'+str(version)+'.png');image.save_render(str(path))
        image=bpy.data.images.load(str(path),check_existing=False)
        other=root/('different-file-'+str(version)+'.png');other.write_bytes(path.read_bytes())
        material=bpy.data.materials.new('Path material '+str(version));material.use_nodes=True
        node=material.node_tree.nodes.new('ShaderNodeTexImage');node.image=image
        shader=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        material.node_tree.links.new(node.outputs['Color'],shader.inputs['Base Color'])
        mesh=bpy.data.meshes.new('Path mesh '+str(version));mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)]);mesh.materials.append(material)
        obj=bpy.data.objects.new('Path object '+str(version),mesh);bpy.context.scene.collection.objects.link(obj)
        obj['bc_observation_version']=version
        if version==3:stamp_material(material)
        else:
            material['bc_material_observation_version']=2
            material['bc_material_fingerprint']=material_fingerprint(material)
        obj['bc_realized_hash']=fingerprint(obj)
        return obj,path,other

    def roundtrip(self,version):
        obj,path,other=self.fixture(version);name=obj.name;expected=obj['bc_realized_hash'];material_expected=obj.data.materials[0]['bc_material_fingerprint']
        marker='raw-document-and-plan-stay-byte-exact';bpy.context.scene['path-test-raw']=marker
        first=self.root/('first-'+str(version)+'.blend')
        self.assertEqual({'FINISHED'},bpy.ops.wm.save_as_mainfile(filepath=str(first),check_existing=False))
        self.assertEqual(expected,fingerprint(obj));self.assertEqual(material_expected,material_fingerprint(obj.data.materials[0]))
        second=self.root/('different-directory-'+str(version))/first.name;second.parent.mkdir(exist_ok=True)
        self.assertEqual({'FINISHED'},bpy.ops.wm.save_as_mainfile(filepath=str(second),check_existing=False))
        self.assertEqual(expected,fingerprint(obj))
        self.assertEqual({'FINISHED'},bpy.ops.wm.open_mainfile(filepath=str(second)))
        obj=bpy.data.objects[name];material=obj.data.materials[0];image=next(n.image for n in material.node_tree.nodes if n.type=='TEX_IMAGE')
        self.assertEqual(version,obj['bc_observation_version']);self.assertEqual(expected,obj['bc_realized_hash']);self.assertEqual(expected,fingerprint(obj))
        self.assertEqual(material_expected,material_fingerprint(material));self.assertEqual(marker,bpy.context.scene['path-test-raw'])
        previous=image.filepath;image.filepath=str(other)
        self.assertNotEqual(expected,fingerprint(obj),'Different path is a real input change, even with identical pixel bytes')
        self.assertNotEqual(material_expected,material_fingerprint(material))
        image.filepath=previous;self.assertEqual(expected,fingerprint(obj))
        pixels=list(image.pixels);image.pixels[0]=.9;self.assertNotEqual(expected,fingerprint(obj));image.pixels[:]=pixels
        self.assertEqual(expected,fingerprint(obj))
        shader=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED');shader.inputs['Roughness'].default_value=.12
        self.assertNotEqual(expected,fingerprint(obj))
        obj.data.vertices[0].co.z=.25;self.assertNotEqual(expected,fingerprint(obj))

    def test_v3_save_as_and_reopen_same_file_identity_full_edit_detection(self):self.roundtrip(3)

    def test_legacy_v2_exact_absolute_digest_without_restamping(self):self.roundtrip(2)
