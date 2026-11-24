"""Portable saves must never silently drop implicit vegetation prototype edits."""
import unittest
from contextlib import contextmanager
from copy import deepcopy
import bpy
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.application.services.environment import EnvironmentService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.village_runtime import verify_capture,inventory
from building_creator.core.city import CityDocument
from building_creator.core.vegetation_catalog import instance_index
from test_village_vegetation_resources import fixture


class VegetationCaptureNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene=bpy.data.scenes.new('Vegetation portable guard');bpy.context.window.scene=cls.scene;cls.env,cls.city,cls.gid=fixture()
        from building_creator.application.commands.village import group_existing
        cls.env,cls.city,_=group_existing(cls.env,cls.city,'Native resource guard',pivot=[0,0,0])
        for _ in EnvironmentService(EnvironmentAdapter(cls.scene),Diagnostics()).execute_steps(None,cls.env,None):pass
        cls.plan=load_environment_plan(cls.scene)
        cls.scatter=next(o for o in cls.scene.objects if o.get('bc_environment_component') and any(m.type=='NODES' for m in o.modifiers));cls.group=cls.scatter.modifiers[0].node_group;cls.collection=next(n.inputs['Collection'].default_value for n in cls.group.nodes if n.bl_idname=='GeometryNodeCollectionInfo');cls.tree=sorted(cls.collection.objects,key=lambda o:o.name)[instance_index('TREE',6,6)]

    @contextmanager
    def unchanged(self):
        raw=tuple(self.scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'));ids=inventory();yield
        self.assertEqual(raw,tuple(self.scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')));self.assertEqual(ids,inventory())

    def check(self):verify_capture(self.scene,self.env,self.city)

    def test_defaults_and_read_only_check_do_not_publish_any_id(self):
        with self.unchanged():self.check();self.check()

    def test_real_vertex_and_single_float32_transform_step_block_without_restamping(self):
        vertex=self.tree.data.vertices[0];before=vertex.co.copy()
        try:
            vertex.co.x+=.123;self.tree.data.update()
            with self.unchanged(),self.assertRaisesRegex(ValueError,'형상·UV·법선'):self.check()
        finally:vertex.co=before;self.tree.data.update()
        try:
            self.tree.location.x=1e-8
            with self.unchanged(),self.assertRaisesRegex(ValueError,'변환'):self.check()
        finally:self.tree.location.x=0

    def test_shader_change_and_unknown_material_metadata_block(self):
        material=self.tree.material_slots[0].material;before=material.diffuse_color[:]
        try:
            material.diffuse_color[0]+=.01
            with self.unchanged(),self.assertRaisesRegex(ValueError,'재질'):self.check()
        finally:material.diffuse_color=before
        try:
            material['future_metadata']={'keep':[1,3]}
            with self.unchanged(),self.assertRaisesRegex(ValueError,'재질'):self.check()
        finally:del material['future_metadata']

    def test_unknown_object_mesh_metadata_and_modifier_block(self):
        for target in (self.tree,self.tree.data):
            try:
                target['future_metadata']={'keep':[7,9]}
                with self.unchanged(),self.assertRaisesRegex(ValueError,'직접 수정'):self.check()
            finally:del target['future_metadata']
        modifier=self.tree.modifiers.new('User bevel','BEVEL')
        try:
            with self.unchanged(),self.assertRaisesRegex(ValueError,'수정자'):self.check()
        finally:self.tree.modifiers.remove(modifier)

    def test_native_collection_order_change_is_explicitly_blocked(self):
        name=self.tree.name
        try:
            self.tree.name='000 user reorder'
            with self.unchanged(),self.assertRaisesRegex(ValueError,'자산 참조'):self.check()
        finally:self.tree.name=name

    def test_scatter_graph_link_change_is_blocked(self):
        output=next(n for n in self.group.nodes if n.type=='GROUP_OUTPUT');link=output.inputs['Geometry'].links[0];source=link.from_socket;self.group.links.remove(link)
        try:
            with self.unchanged(),self.assertRaisesRegex(ValueError,'노드·연결'):self.check()
        finally:self.group.links.new(source,output.inputs['Geometry'])
