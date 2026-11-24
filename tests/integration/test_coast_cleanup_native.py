import unittest,bpy
from building_creator.blender import coast_materials

class CoastCleanupNative(unittest.TestCase):
    def test_later_opaque_material_and_motion_metadata_is_never_deleted(self):
        mat=coast_materials.material('sea_shallow','ANIME',reuse=False)
        mesh=bpy.data.meshes.new('Owned cleanup receipt fixture');mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)]);mesh.materials.append(mat)
        obj=bpy.data.objects.new('Owned cleanup receipt fixture',mesh);bpy.context.scene.collection.objects.link(obj);obj['bc_coast_surface']='explicit-test-reference'
        coast_materials.motion(obj,{'shallow_width':12.,'wave_amplitude':.35,'wave_length':10.,'wave_speed':1.2},'ANIME');group=obj.modifiers[0].node_group
        candidates=coast_materials.retirement_candidates([obj]);self.assertTrue(candidates['materials']);self.assertTrue(candidates['node_groups'])
        mp=mat.as_pointer();gp=group.as_pointer();mat['future_user_metadata']={'keep':[1,2,3]};group['future_user_metadata']={'keep':False}
        bpy.data.objects.remove(obj,do_unlink=True);bpy.data.meshes.remove(mesh);counts=coast_materials.release_retired(candidates)
        self.assertEqual({'materials':0,'node_groups':0},counts)
        self.assertTrue(any(v.as_pointer()==mp for v in bpy.data.materials));self.assertTrue(any(v.as_pointer()==gp for v in bpy.data.node_groups))
        self.assertEqual({'keep':[1,2,3]},mat['future_user_metadata'].to_dict());self.assertEqual({'keep':False},group['future_user_metadata'].to_dict())

    def test_existing_opaque_node_metadata_blocks_before_disposal(self):
        mat=coast_materials.material('sea_foam','ANIME',reuse=False);mesh=bpy.data.meshes.new('Owned metadata preflight');mesh.materials.append(mat);obj=bpy.data.objects.new('Owned metadata preflight',mesh);bpy.context.scene.collection.objects.link(obj)
        mat.node_tree.nodes[0]['future_user_metadata']={'keep':False};pointer=mat.as_pointer()
        with self.assertRaisesRegex(ValueError,'미지 메타데이터'):coast_materials.retirement_candidates([obj])
        self.assertEqual(mat,obj.data.materials[0]);self.assertTrue(any(v.as_pointer()==pointer for v in bpy.data.materials))
