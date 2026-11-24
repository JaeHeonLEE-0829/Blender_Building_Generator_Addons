"""Exact native weak-library receipts, not global ID-difference ownership."""
from pathlib import Path
import os,unittest
import bpy
from test_asset_sources import _ids
from building_creator.blender import compositor_prepared as native
from building_creator.core.values import new_id


class AppendLibraryNative(unittest.TestCase):
    def setUp(self):self.before=_ids()
    def tearDown(self):
        added=[value for key,value in _ids().items() if key not in self.before]
        if added:bpy.data.batch_remove(added)
    def transport(self):
        tree=bpy.data.node_groups.new('Exact native test input','CompositorNodeTree');tree.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor');tree.nodes.new('NodeGroupOutput')
        ref={'tree_id':new_id('ctail')};tree['explicit_test_tag']=ref['tree_id'];tree['opaque_user_data']={'keep':[1,2,3]}
        path=Path(os.environ['BC_COMPOSITOR_EVIDENCE'])/(ref['tree_id']+'.blend')
        transport=native.export(tree,ref,path,_verify=lambda *args:None);bpy.data.node_groups.remove(tree);return path,transport
    def load(self,path,transport,verify=lambda *args:None):return native.load(path,transport,_tag='explicit_test_tag',_verify=verify)

    def test_empty_derived_library_removed_while_local_input_stays_valid(self):
        path,transport=self.transport();before=set(_ids());root,trees,images=self.load(path,transport)
        self.assertIsNone(root.library);self.assertEqual([1,2,3],list(root['opaque_user_data']['keep']))
        self.assertEqual({root.as_pointer()},set(_ids())-before);native.release(trees);self.assertEqual(before,set(_ids()));self.assertTrue(path.is_file())

    def test_preexisting_same_file_library_and_its_user_data_are_preserved(self):
        path,transport=self.transport()
        with bpy.data.libraries.load(str(path),link=False) as (source,target):target.node_groups=[transport['group']]
        old=target.node_groups[0];old['explicit_test_tag']=new_id('ctail');old['original_user_override']='retain'
        libraries={(lib.as_pointer(),lib.session_uid):lib.filepath for lib in bpy.data.libraries};self.assertTrue(libraries)
        root,trees,images=self.load(path,transport);self.assertIsNot(root,old)
        self.assertEqual('retain',old['original_user_override']);self.assertEqual(libraries,{(lib.as_pointer(),lib.session_uid):lib.filepath for lib in bpy.data.libraries})
        native.release(trees);self.assertEqual('retain',old['original_user_override']);self.assertTrue(path.is_file())

    def test_validation_failure_cleans_exact_append_and_preserves_file(self):
        path,transport=self.transport();before=set(_ids())
        def fail(*args):raise RuntimeError('Injected prepared validation failure')
        with self.assertRaisesRegex(RuntimeError,'Injected'):self.load(path,transport,fail)
        self.assertEqual(before,set(_ids()));self.assertTrue(path.is_file())
