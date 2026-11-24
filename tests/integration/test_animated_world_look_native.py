"""Original keyed user World is never rewritten by lighting preview."""
from test_look_preview_native import LookPreviewNative
from building_creator.blender import look_runtime as look
from building_creator.blender.adapters.scene_look import source_world_facts,load_look,DOCUMENT
from building_creator.blender.village_runtime import inventory


class AnimatedWorldLookNative(LookPreviewNative):
    def keyed_world(self):
        self.world.color=(.1,.2,.3);self.world.keyframe_insert(data_path='color',frame=1)
        self.world.color=(.4,.5,.6);self.world.keyframe_insert(data_path='color',frame=10)
        bg=next(n for n in self.world.node_tree.nodes if n.type=='BACKGROUND')
        bg.inputs['Strength'].default_value=.3;bg.inputs['Strength'].keyframe_insert('default_value',frame=1)
        return self.world.animation_data.action

    def test_keyed_original_world_preview_cancel_confirm_and_restore(self):
        action=self.keyed_world();pointer=action.as_pointer();facts=source_world_facts(self.world,'unowned')
        raw=self.scene.get(DOCUMENT);before=inventory();look.preview(self.scene)
        self.assertNotEqual(self.world,self.scene.world);look.cancel(self.scene)
        self.assertEqual(before,inventory());self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertEqual(self.world,self.scene.world)
        self.assertEqual(pointer,self.world.animation_data.action.as_pointer());self.assertEqual(facts,source_world_facts(self.world,'unowned'))
        look.preview(self.scene);look.confirm(self.scene);self.assertEqual(self.world,self.scene['bc_original_world'])
        self.assertEqual(facts,source_world_facts(self.world,'unowned'));look.load_controls(self.scene);self.scene.bc_environment.look_mode='RESTORE'
        look.preview(self.scene);look.confirm(self.scene)
        self.assertIs(self.world,self.scene.world);self.assertFalse(load_look(self.scene).data['active'])
        self.assertEqual(pointer,self.world.animation_data.action.as_pointer());self.assertEqual(facts,source_world_facts(self.world,'unowned'))

    def test_late_original_keyframe_edit_blocks_confirm_and_is_preserved(self):
        action=self.keyed_world();look.preview(self.scene)
        curve=action.layers[0].strips[0].channelbags[0].fcurves[0]
        curve.keyframe_points[0].co.y+=.125;changed=curve.keyframe_points[0].co.y
        with self.assertRaisesRegex(ValueError,'직접 변경'):look.confirm(self.scene)
        look.cancel(self.scene);self.assertIs(self.world,self.scene.world)
        self.assertEqual(changed,curve.keyframe_points[0].co.y);self.assertEqual(action,self.world.animation_data.action)

    def test_frame_change_during_preview_is_not_a_user_source_edit(self):
        action=self.keyed_world();look.preview(self.scene);self.scene.frame_set(10)
        look.confirm(self.scene)
        self.assertEqual(self.world,self.scene['bc_original_world']);self.assertEqual(action,self.world.animation_data.action)

    def test_nested_group_animation_edit_is_observed(self):
        import bpy
        group=bpy.data.node_groups.new('User keyed World group','ShaderNodeTree')
        group.interface.new_socket(name='Value',in_out='OUTPUT',socket_type='NodeSocketFloat')
        value=group.nodes.new('ShaderNodeValue');value.outputs[0].default_value=.7;value.outputs[0].keyframe_insert('default_value',frame=1)
        out=group.nodes.new('NodeGroupOutput');group.links.new(value.outputs[0],out.inputs['Value'])
        node=self.world.node_tree.nodes.new('ShaderNodeGroup');node.node_tree=group
        look.preview(self.scene)
        curve=group.animation_data.action.layers[0].strips[0].channelbags[0].fcurves[0];curve.keyframe_points[0].co.y+=.2
        with self.assertRaisesRegex(ValueError,'직접 변경'):look.confirm(self.scene)
        look.cancel(self.scene);self.assertIs(self.world,self.scene.world);self.assertEqual(group,node.node_tree)

    def test_unsupported_world_driver_variable_is_blocked_without_mutation(self):
        import bpy
        obj=bpy.data.objects.new('User driver target',None);self.scene.collection.objects.link(obj)
        curve=self.world.driver_add('color',0);variable=curve.driver.variables.new();variable.type='TRANSFORMS';variable.targets[0].id=obj
        before=inventory();raw=self.scene.get(DOCUMENT)
        with self.assertRaisesRegex(ValueError,'드라이버 변수'):look.preview(self.scene)
        self.assertEqual(before,inventory());self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertIs(self.world,self.scene.world)

    def test_simple_property_driver_source_change_blocks_confirmation(self):
        self.scene['user_light_driver']=.4;curve=self.world.driver_add('color',0)
        variable=curve.driver.variables.new();variable.name='illumination';variable.type='SINGLE_PROP'
        variable.targets[0].id_type='SCENE';variable.targets[0].id=self.scene;variable.targets[0].data_path='["user_light_driver"]'
        curve.driver.expression='illumination * 0.5';before=inventory();raw=self.scene.get(DOCUMENT)
        look.preview(self.scene);self.scene['user_light_driver']=.6
        with self.assertRaisesRegex(ValueError,'직접 변경'):look.confirm(self.scene)
        look.cancel(self.scene);self.assertIs(self.world,self.scene.world);self.assertEqual(.6,self.scene['user_light_driver'])
        self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertIn(self.world.animation_data.drivers[0],self.world.animation_data.drivers[:])

    def test_driver_with_unobserved_global_is_explicitly_blocked(self):
        curve=self.world.driver_add('color',0);curve.driver.expression='frame'
        before=inventory();raw=self.scene.get(DOCUMENT)
        with self.assertRaisesRegex(ValueError,'외부 이름'):look.preview(self.scene)
        self.assertEqual(before,inventory());self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertIs(self.world,self.scene.world)

    def test_nla_world_cancel_and_late_strip_edit_preserve_original(self):
        action=self.keyed_world();track=self.world.animation_data.nla_tracks.new();strip=track.strips.new('User lighting animation',1,action)
        self.world.animation_data.action=None;before=inventory();raw=self.scene.get(DOCUMENT)
        look.preview(self.scene);look.cancel(self.scene);self.assertEqual(before,inventory());self.assertEqual(raw,self.scene.get(DOCUMENT));self.assertIs(self.world,self.scene.world)
        look.preview(self.scene);strip.blend_in=1.25;changed=strip.blend_in
        with self.assertRaisesRegex(ValueError,'직접 변경'):look.confirm(self.scene)
        look.cancel(self.scene);self.assertIs(self.world,self.scene.world);self.assertEqual(changed,strip.blend_in)
