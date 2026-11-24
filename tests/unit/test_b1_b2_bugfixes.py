"""Focused regression tests for B1/B2 compositing, lighting, scope, and environment fixes."""
from copy import deepcopy
import struct
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from building_creator.core.compositing import EXPOSURE_VERSION, uses_exposure_response
from building_creator.core.lighting_presets import LightingPreset
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.values import new_id


def _f32(value):
    return struct.unpack('f', struct.pack('f', value))[0]


def _fake_blender_modules():
    bpy = types.ModuleType('bpy')
    bpy.__path__ = []
    bpy.types = types.SimpleNamespace(
        Operator=type('Operator', (), {'report': lambda self, *a, **k: None}),
        Panel=type('Panel', (), {}),
        PropertyGroup=type('PropertyGroup', (), {}),
        ID=type('ID', (), {}),
        NodeTree=type('NodeTree', (), {}),
        Scene=type('Scene', (), {}),
        World=type('World', (), {}),
        Object=type('Object', (), {}),
        Material=type('Material', (), {}),
        Image=type('Image', (), {}),
        Collection=type('Collection', (), {}),
    )
    bpy_props = types.ModuleType('bpy.props')
    for prop_name in (
        'EnumProperty',
        'StringProperty',
        'FloatProperty',
        'FloatVectorProperty',
        'IntProperty',
        'BoolProperty',
        'PointerProperty',
        'CollectionProperty',
    ):
        setattr(bpy_props, prop_name, lambda *a, **k: types.SimpleNamespace(keywords=dict(k)))
    bpy.props = bpy_props
    bpy_app = types.ModuleType('bpy.app')
    bpy_app.__path__ = []
    bpy_app.background = True
    bpy_app.binary_path = 'blender'
    bpy_app_handlers = types.ModuleType('bpy.app.handlers')
    bpy_app_handlers.persistent = lambda f: f
    for hook in ('load_post', 'save_pre', 'save_post', 'depsgraph_update_post', 'undo_post', 'redo_post'):
        setattr(bpy_app_handlers, hook, [])
    bpy_app.handlers = bpy_app_handlers
    bpy.app = bpy_app
    bpy.data = types.SimpleNamespace(scenes=[], node_groups=MagicMock(), images=MagicMock())
    bpy.ops = types.SimpleNamespace(building_creator=types.SimpleNamespace())
    bpy.path = types.SimpleNamespace(abspath=lambda p, **k: p)
    mathutils = types.ModuleType('mathutils')
    mathutils.Matrix = MagicMock
    mathutils.Vector = MagicMock
    mathutils.Quaternion = MagicMock
    return bpy, {
        'bpy': bpy,
        'bpy.props': bpy_props,
        'bpy.app': bpy_app,
        'bpy.app.handlers': bpy_app_handlers,
        'mathutils': mathutils,
    }


class _FakeSocket:
    def __init__(self, linked=False):
        self.is_linked = linked


class _FakeNode(dict):
    def __init__(self, name, bl_idname, node_type='NODE', *, outputs=(), node_tree=None, props=None):
        super().__init__(props or {})
        self.name = name
        self.bl_idname = bl_idname
        self.type = node_type
        self.outputs = list(outputs)
        self._node_tree = node_tree

    @property
    def node_tree(self):
        return self._node_tree

    @node_tree.setter
    def node_tree(self, value):
        if self._node_tree is not None:
            self._node_tree.users -= 1
        self._node_tree = value
        if value is not None:
            value.users += 1

    def __eq__(self, other):
        return self is other

    def __hash__(self):
        return id(self)

    def clone(self):
        return _FakeNode(
            self.name,
            self.bl_idname,
            self.type,
            outputs=[_FakeSocket(s.is_linked) for s in self.outputs],
            node_tree=self._node_tree,
            props=dict(self),
        )


class _FakeNodeList(list):
    def remove(self, item):
        super().remove(item)
        if getattr(item, 'node_tree', None) is not None:
            item.node_tree = None


class _FakeTree(dict):
    bl_idname = 'CompositorNodeTree'

    def __init__(self, name, nodes=(), props=None, registry=None):
        super().__init__(props or {})
        self.name = name
        self.use_fake_user = False
        self.users = 0
        self.nodes = _FakeNodeList(nodes)
        self._registry = registry if registry is not None else []
        self._registry.append(self)
        for n in self.nodes:
            if n._node_tree is not None:
                n._node_tree.users += 1

    def __eq__(self, other):
        return self is other

    def __hash__(self):
        return id(self)

    def as_pointer(self):
        return id(self)

    def copy(self):
        cloned = _FakeTree(
            self.name + '.001',
            nodes=[n.clone() for n in self.nodes],
            props=dict(self),
            registry=self._registry,
        )
        return cloned


class _FakeNodeGroups:
    def __init__(self, registry):
        self.registry = registry
        self.removed = []

    def remove(self, tree):
        if tree.users:
            raise RuntimeError('still referenced')
        for n in tree.nodes:
            if n.node_tree is not None:
                n.node_tree = None
        self.registry.remove(tree)
        self.removed.append(tree)


class _RecordingLayout:
    def __init__(self):
        self.labels = []
        self.operators = []
        self.props = []
        self.enabled = True

    def column(self, **kwargs):
        return self

    def row(self, **kwargs):
        return self

    def box(self, **kwargs):
        return self

    def label(self, **kwargs):
        self.labels.append(kwargs.get('text', ''))

    def prop(self, obj, field, **kwargs):
        self.props.append((field, kwargs))

    def prop_search(self, *args, **kwargs):
        pass

    def template_curve_mapping(self, *args, **kwargs):
        pass

    def operator(self, name, **kwargs):
        button = types.SimpleNamespace(name=name, text=kwargs.get('text', ''), kwargs=kwargs)
        self.operators.append(button)
        return button


class B1B2BugfixTests(unittest.TestCase):
    def test_1_scaled_preview_clones_strips_bookkeeping_and_cleans_up_without_mutating_live_tree(self):
        fake_bpy, mods = _fake_blender_modules()
        registry = []
        fake_bpy.data.node_groups = _FakeNodeGroups(registry)
        with patch.dict(sys.modules, mods):
            sys.modules.pop('building_creator.blender.compositor_scaled_preview', None)
            sys.modules.pop('building_creator.blender.compositor_export', None)
            from building_creator.blender import compositor_scaled_preview as sp

            asset_tree = _FakeTree('Asset tail', props={'bc_compositor_native_refs_v1': {'a': object()}}, registry=registry)
            nested_tree = _FakeTree(
                'Frame child',
                nodes=[
                    _FakeNode('kuw', 'CompositorNodeKuwahara', props={'bc_compositor_node_role': 'background/kuwahara'}),
                    _FakeNode('viewer', 'CompositorNodeViewer'),
                    _FakeNode('unlinked_rl', 'CompositorNodeRLayers', 'R_LAYERS', outputs=[_FakeSocket(False)]),
                ],
                props={
                    'bc_compositor_native_refs_v1': {'x': object()},
                    'bc_compositor_prepared_source': asset_tree,
                    'bc_prepared_output_defaults': {'tree': asset_tree},
                },
                registry=registry,
            )
            root_props = {key: object() for key in sp._BOOKKEEPING_ID_KEYS}
            root_props['user_custom'] = {'keep': 42}
            root_tree = _FakeTree(
                'Root composed',
                nodes=[
                    _FakeNode('child', 'CompositorNodeGroup', 'GROUP', outputs=[_FakeSocket(True)], node_tree=nested_tree),
                    _FakeNode('asset', 'CompositorNodeGroup', 'GROUP', outputs=[_FakeSocket(False)], node_tree=asset_tree, props={'bc_compositor_series_asset_frame': 1}),
                    _FakeNode('guide', 'CompositorNodeImage', 'IMAGE', outputs=[_FakeSocket(False)], props={'bc_compositor_series_guide_image': 'cimg_1'}),
                    _FakeNode('out_file', 'CompositorNodeOutputFile'),
                    _FakeNode('split', 'CompositorNodeSplitViewer'),
                    _FakeNode('rl_unused', 'CompositorNodeRLayers', 'R_LAYERS', outputs=[_FakeSocket(False)]),
                ],
                props=root_props,
                registry=registry,
            )
            before_root_nodes = [n.name for n in root_tree.nodes]
            before_nested_nodes = [n.name for n in nested_tree.nodes]
            before_users = (root_tree.users, nested_tree.users, asset_tree.users)

            preview_root, copies = sp._clone_preview_tree(root_tree)
            self.assertIsNot(preview_root, root_tree)
            self.assertEqual(2, len(copies))
            for key in sp._BOOKKEEPING_ID_KEYS:
                self.assertNotIn(key, preview_root)
            self.assertEqual({'keep': 42}, preview_root['user_custom'])
            self.assertEqual(['child'], [n.name for n in preview_root.nodes])
            copied_nested = preview_root.nodes[0].node_tree
            self.assertIsNot(copied_nested, nested_tree)
            for key in sp._BOOKKEEPING_ID_KEYS:
                self.assertNotIn(key, copied_nested)
            self.assertEqual(['kuw'], [n.name for n in copied_nested.nodes])
            self.assertEqual('background/kuwahara', copied_nested.nodes[0]['bc_compositor_node_role'])

            # Live trees untouched
            self.assertEqual(before_root_nodes, [n.name for n in root_tree.nodes])
            self.assertEqual(before_nested_nodes, [n.name for n in nested_tree.nodes])
            for key in sp._BOOKKEEPING_ID_KEYS:
                self.assertIn(key, root_tree)

            # Cleanup removes all copies cleanly and restores exact user counts
            sp._remove_preview_copies(copies)
            self.assertEqual(2, len(fake_bpy.data.node_groups.removed))
            self.assertEqual(before_users, (root_tree.users, nested_tree.users, asset_tree.users))
            self.assertEqual([asset_tree, nested_tree, root_tree], registry)

    def test_1b_isolated_root_only_creates_image_sockets_for_active_effect_inputs(self):
        fake_bpy, mods = _fake_blender_modules()
        with patch.dict(sys.modules, mods):
            for mod in list(sys.modules):
                if mod.startswith('building_creator.blender.compositor_'):
                    sys.modules.pop(mod, None)
            from building_creator.blender import compositor_resource as cr

            created_sockets = []
            links = []

            class _Node(dict):
                def __init__(self, bl_idname):
                    super().__init__()
                    self.bl_idname = bl_idname
                    self.node_tree = None
                    self.is_active_output = True
                    self.inputs = {}
                    self.outputs = {}

            class _Nodes(list):
                def new(self, bl_idname):
                    node = _Node(bl_idname)
                    if bl_idname == 'CompositorNodeGroup':
                        node.inputs = {}
                        node.outputs = {'Image': ('out', node)}
                    self.append(node)
                    return node

            class _Links:
                def new(self, a, b):
                    links.append((a, b))

            class _Root(dict):
                def __init__(self):
                    super().__init__({cr.REFERENCES: {}, cr.REFERENCE_PATHS: '{}'})
                    self.nodes = _Nodes()
                    self.links = _Links()

            root = _Root()
            port_node = _Node('CompositorNodeImage')
            port_node['bc_prepared_main_image'] = True
            target_socket = object()
            port_out = types.SimpleNamespace(links=[types.SimpleNamespace(to_socket=target_socket)])
            port_node.outputs = types.SimpleNamespace(values=lambda: [port_out])
            # _isolated_root iterates `for socket in node.outputs`
            port_node.outputs = [port_out]
            root.nodes.append(port_node)
            out_node = _Node('NodeGroupOutput')
            prev_socket = object()
            out_node.inputs = {'Image': types.SimpleNamespace(links=[types.SimpleNamespace(from_socket=prev_socket)])}
            root.nodes.append(out_node)

            def fake_build(stage_graph):
                return types.SimpleNamespace(stage=stage_graph['stage'])

            def fake_socket(tree, ref):
                created_sockets.append(ref['role'])
                return ('sock', ref['role'])

            orig_new = root.nodes.new

            def patched_new(bl_idname):
                node = orig_new(bl_idname)
                if bl_idname == 'CompositorNodeGroup':
                    # Populate inputs dynamically when node_tree is set
                    class _Effect(_Node):
                        @property
                        def node_tree(self):
                            return self._nt

                        @node_tree.setter
                        def node_tree(self, value):
                            self._nt = value
                            if value is None:
                                return
                            if value.stage == 'PRE':
                                self.inputs = {'FULL': 'pre_full'}
                            else:
                                self.inputs = {'FULL': 'post_full', 'EMISSION': 'post_em'}

                    effect = _Effect(bl_idname)
                    effect.outputs = {'Image': ('out', effect)}
                    root.nodes[-1] = effect
                    return effect
                return node

            root.nodes.new = patched_new
            res = cr.CompositorResource(types.SimpleNamespace())
            res._copy = lambda src: root
            settings = {
                'inputs': {
                    'FULL': {'role': 'FULL'},
                    'BACKGROUND': {'role': 'BACKGROUND'},
                    'TRANSMITTANCE': {'role': 'TRANSMITTANCE'},
                    'EMISSION': {'role': 'EMISSION'},
                }
            }
            graph = {'stages': {'PRE': {'stage': 'PRE'}, 'POST': {'stage': 'POST'}}}
            with patch.object(cr.compositor_graph, 'build', side_effect=fake_build), \
                    patch.object(cr.compositor_inputs, 'socket', side_effect=fake_socket):
                res._isolated_root(settings, graph, object())
            self.assertEqual(['FULL', 'EMISSION'], created_sockets)

    def test_1c_compositor_commit_restoring_user_tree_without_bc_inputs_does_not_crash(self):
        fake_bpy, mods = _fake_blender_modules()
        with patch.dict(sys.modules, mods):
            for mod in list(sys.modules):
                if mod.startswith('building_creator.blender.compositor_'):
                    sys.modules.pop(mod, None)
            from building_creator.blender import compositor_resource as cr

            user_tree = _FakeTree('User original')
            bc_tree = _FakeTree('BC composed', props={'bc_scene_look_id': 'look_1', 'bc_compositor_inner_graph': '{}'})
            res = cr.CompositorResource(types.SimpleNamespace())
            res.owner = 'look_1'
            res.saved = {'tree': bc_tree, 'target': None}
            res.tree = lambda: user_tree
            res._remove = lambda groups: []
            res.commit()

    def test_2_lighting_preset_capture_allows_1_6_0_exposed_full_and_rejects_unknown_roles(self):
        from test_exposure_response import settings as exposed_settings

        config = exposed_settings(ev=-0.3)
        doc = SceneLookDocument().composite(config, lighting_active=True)
        self.assertEqual(EXPOSURE_VERSION, doc.data['compositing']['composition_version'])
        preset = LightingPreset.capture(doc, 'Measured exposure preset')
        self.assertEqual('1.1.0', preset.data['look']['version'])
        self.assertEqual({'enabled': False, 'scope': 'BACKGROUND'}, preset.data['look']['compositing'])
        applied = LightingPreset.loads(preset.dumps()).apply(SceneLookDocument())
        self.assertEqual(doc.data['lighting'], applied.data['lighting'])

        # Unknown role on 1.6.0 still rejected
        bad_role = deepcopy(doc.data)
        bad_role['compositing']['inputs']['FUTURE_ROLE'] = dict(bad_role['compositing']['inputs']['FULL'])
        with self.assertRaisesRegex(ValueError, '미지 합성 입력 역할'):
            from building_creator.core.lighting_presets import compositing_opaque
            compositing_opaque(bad_role['compositing'])

        # EXPOSED_FULL on 1.5.0 still rejected
        old_ver = deepcopy(doc.data)
        old_ver['compositing']['composition_version'] = '1.5.0'
        with self.assertRaisesRegex(ValueError, 'EXPOSED_FULL'):
            from building_creator.core.lighting_presets import compositing_opaque
            compositing_opaque(old_ver['compositing'])

        # Unknown field inside EXPOSED_FULL on 1.6.0 still rejected
        bad_field = deepcopy(doc.data)
        bad_field['compositing']['inputs']['EXPOSED_FULL']['vendor'] = {'keep': 1}
        with self.assertRaisesRegex(ValueError, '미지 데이터'):
            LightingPreset.capture(SceneLookDocument(bad_field), 'Bad field')

    def test_3_scene_look_guards_all_composited_versions_including_1_7_0(self):
        from test_compositing import ready

        doc = SceneLookDocument().composite(ready(), lighting_active=True)
        self.assertEqual('1.7.0', doc.data['version'])
        fake_bpy, mods = _fake_blender_modules()
        with patch.dict(sys.modules, mods):
            for mod in ('building_creator.blender.adapters.scene_look', 'building_creator.operators.scene_look',
                        'building_creator.operators.jobs'):
                sys.modules.pop(mod, None)
            from building_creator.blender.adapters import scene_look as adapter_mod
            from building_creator.operators import scene_look as op_mod

            for version in ('1.2.0', '1.3.0', '1.4.0', '1.5.0', '1.6.0', '1.7.0'):
                data = deepcopy(doc.data)
                data['version'] = version
                if version != '1.7.0':
                    data['compositing']['composition_version'] = '1.0.0'
                scene = {'bc_scene_look_document': SceneLookDocument(data).dumps()}
                adapter = adapter_mod.SceneLookAdapter(scene)
                adapter.desired_document = SceneLookDocument(data)
                change = types.SimpleNamespace(
                    kind='UPDATE',
                    after=types.SimpleNamespace(payload={'geometry': {'kind': 'LOOK_WORLD'}}),
                    before=None,
                )
                with patch.object(adapter_mod, 'main_thread'):
                    with self.assertRaisesRegex(ValueError, '고정 프레임 합성'):
                        adapter.apply(change, None)

                for preset_kind in ('DAY', 'NIGHT', 'HDRI', 'RESTORE'):
                    op = op_mod.BC_OT_scene_look()
                    op.preset = preset_kind
                    op.filepath = 'dummy.exr'
                    op.strength = 0.5
                    op.rotation = 0.0
                    reports = []
                    op.report = lambda level, msg: reports.append((level, msg))
                    with patch('building_creator.operators.jobs.generation_running', return_value=False):
                        res = op.execute(types.SimpleNamespace(scene=scene))
                    self.assertEqual({'CANCELLED'}, res)
                    self.assertTrue(any('합성을 먼저 복원' in msg for _, msg in reports), (version, preset_kind, reports))

    def test_4_float32_rna_ev_tolerance_in_core_and_runtime(self):
        from test_exposure_response import settings as exposed_settings

        for ev in (0.2, -0.3, 1.7, -15.9):
            cfg = exposed_settings(ev=ev)
            cfg['background']['color']['ev'] = _f32(ev)
            self.assertNotEqual(cfg['background']['color']['ev'], ev)
            self.assertTrue(uses_exposure_response(cfg))

            cfg_rev = exposed_settings(ev=_f32(ev))
            cfg_rev['background']['color']['ev'] = ev
            self.assertTrue(uses_exposure_response(cfg_rev))

            cfg_far = exposed_settings(ev=ev)
            cfg_far['background']['color']['ev'] = ev + 1e-3
            self.assertFalse(uses_exposure_response(cfg_far))

        # Verify compositor_runtime.controls_preview accepts float32 EV matching float64 measured EV
        fake_bpy, mods = _fake_blender_modules()
        with patch.dict(sys.modules, mods):
            for mod in list(sys.modules):
                if mod.startswith('building_creator.blender.'):
                    sys.modules.pop(mod, None)
            from building_creator.blender import compositor_runtime as rt

            cfg = exposed_settings(ev=-0.3)
            doc = SceneLookDocument().composite(cfg, lighting_active=False)
            vfx = object()
            scene_dict = {'bc_compositor_vfx_collection': vfx}
            scene = types.SimpleNamespace(
                as_pointer=lambda: 1,
                get=lambda k, d=None: scene_dict.get(k, d),
            )
            ui = types.SimpleNamespace(
                vfx_collection=vfx,
                layer='ViewLayer',
                capture_mode='FRAME',
                isolated_output=False,
                background_response=True,
                background_response_ev=_f32(-0.3),
                message='',
            )
            saved = []
            with patch.object(rt, '_not_exporting'), \
                    patch.object(rt, '_restore_preview', return_value=False), \
                    patch.object(rt, 'load_look', return_value=doc), \
                    patch.object(rt, 'reconcile', return_value=[]), \
                    patch.object(rt, 'PreviewAdapter', return_value=types.SimpleNamespace(bindings=lambda *a: [])), \
                    patch.object(rt, 'ui_settings', return_value=ui), \
                    patch.object(rt, '_controls', return_value={'background': cfg['background'], 'global': cfg['global'], 'vfx_glow': cfg['vfx_glow'], 'preset': 'NEUTRAL', 'preview_scale': 0.5}), \
                    patch.object(rt, 'external_glow', return_value=False), \
                    patch.object(rt, '_saved_preview', side_effect=lambda *a: saved.append(a) or {'ok': True}):
                rt.controls_preview(scene)
                self.assertEqual(1, len(saved))

                ui.background_response_ev = _f32(-0.31)
                with self.assertRaisesRegex(ValueError, '새 캡처'):
                    rt.controls_preview(scene)

    def test_5_empty_mesh_none_material_slot_is_safely_skipped(self):
        from building_creator.blender import compositor_background_response as response

        class _Mat:
            def as_pointer(self):
                return id(self)

        class _Obj:
            def __init__(self, material_slots):
                self.material_slots = material_slots

        mat = _Mat()
        replacement = _Mat()
        empty_slot = types.SimpleNamespace(link='DATA', material=None)
        valid_slot = types.SimpleNamespace(link='DATA', material=mat)
        empty_obj = _Obj([empty_slot])
        normal_obj = _Obj([valid_slot])
        scene = types.SimpleNamespace(world=object())
        rendered = []

        def fake_render(role):
            rendered.append(role)
            self.assertIsNone(empty_slot.material)
            self.assertEqual('DATA', empty_slot.link)
            self.assertIs(replacement, valid_slot.material)

        sources = types.SimpleNamespace(probe_geometry_nodes=lambda g, fn, cache: g)
        with patch.dict(sys.modules, {'building_creator.blender.compositor_sources': sources}), \
                patch.object(response, 'material_copy', return_value=replacement), \
                patch.object(response, 'world_copy', return_value=object()):
            result = response.capture(scene, {empty_obj: [None], normal_obj: [mat]}, {}, fake_render, 0.5)
        self.assertEqual(['EXPOSED_FULL'], rendered)
        self.assertEqual(0.5, result['exposure_ev'])
        self.assertIsNone(empty_slot.material)
        self.assertIs(mat, valid_slot.material)
        self.assertEqual('DATA', valid_slot.link)

    def test_6_viewport_shading_indicator_view_toggle_and_compositing_inline_notes(self):
        fake_bpy, mods = _fake_blender_modules()
        with patch.dict(sys.modules, mods):
            for mod in ('building_creator.ui.panels.scene_look', 'building_creator.ui.panels.compositing',
                        'building_creator.operators.scene_look', 'building_creator.blender.look_runtime',
                        'building_creator.blender.compositor_runtime', 'building_creator.operators.jobs'):
                sys.modules.pop(mod, None)
            from building_creator.ui.panels import scene_look as look_panel
            from building_creator.ui.panels import compositing as comp_panel
            from building_creator.operators import scene_look as look_op

            scene = types.SimpleNamespace(
                as_pointer=lambda: 99,
                keys=lambda: (),
                bc_environment=types.SimpleNamespace(
                    look_mode='DAY',
                    look_sun_enabled=True,
                    look_preset_path='',
                    message='',
                ),
                render=types.SimpleNamespace(engine='CYCLES'),
                view_settings=types.SimpleNamespace(use_curve_mapping=False),
                get=lambda k, d=None: d,
            )

            # Studio shading with NO draft -> shows Studio indicator AND '뷰포트에 실제 조명 표시' button
            shading = types.SimpleNamespace(type='MATERIAL', use_scene_world=False, use_scene_lights=False)
            space = types.SimpleNamespace(shading=shading)
            area = types.SimpleNamespace(type='VIEW_3D', spaces=types.SimpleNamespace(active=space))
            ctx = types.SimpleNamespace(scene=scene, space_data=space, area=area)
            layout = _RecordingLayout()
            with patch('building_creator.operators.jobs.generation_running', return_value=False), \
                    patch.object(look_panel, 'load_look', return_value=None):
                look_panel.BC_PT_scene_look.draw(types.SimpleNamespace(layout=layout), ctx)
            self.assertTrue(any('Studio' in label for label in layout.labels), layout.labels)
            self.assertTrue(any(b.text == '뷰포트에 실제 조명 표시' and getattr(b, 'action', None) == 'VIEW' for b in layout.operators))

            # Executing VIEW without an active draft switches viewport to MATERIAL + scene world/lights
            op = look_op.BC_OT_scene_look_controls()
            op.action = 'VIEW'
            with patch('building_creator.operators.jobs.generation_running', return_value=False):
                self.assertEqual({'FINISHED'}, op.execute(ctx))
            self.assertEqual('MATERIAL', shading.type)
            self.assertTrue(shading.use_scene_world)
            self.assertTrue(shading.use_scene_lights)

            # Re-drawing now shows Scene World / Lights indicator
            layout2 = _RecordingLayout()
            with patch('building_creator.operators.jobs.generation_running', return_value=False), \
                    patch.object(look_panel, 'load_look', return_value=None):
                look_panel.BC_PT_scene_look.draw(types.SimpleNamespace(layout=layout2), ctx)
            self.assertTrue(any('Scene World' in label for label in layout2.labels), layout2.labels)

            # Compositing panel inline notes for Cycles & ev == 0
            eff = types.SimpleNamespace(glow_enabled=False, paint_enabled=False)
            ui = types.SimpleNamespace(
                background_response=True,
                background_response_ev=0.0,
                capture_mode='FRAME',
                scope='BACKGROUND',
                effect='color',
                vfx=eff,
                background=eff,
                whole=eff,
                scaled_preview_png='',
                message='',
                recovery_path='',
            )
            comp_layout = _RecordingLayout()
            with patch.object(comp_panel, 'ui_settings', return_value=ui), \
                    patch('building_creator.blender.compositor_runtime.external_glow', return_value=False), \
                    patch('building_creator.blender.adapters.scene_look.load_look', return_value=None):
                comp_panel.BC_PT_compositing.draw(types.SimpleNamespace(layout=comp_layout), ctx)
            self.assertTrue(any('EEVEE' in label and '지원' in label for label in comp_layout.labels), comp_layout.labels)
            self.assertTrue(any('0 이외' in label for label in comp_layout.labels), comp_layout.labels)

    def test_7_design_load_reloads_without_fork_and_city_edit_one_edits_single_ref_in_place(self):
        fake_bpy, mods = _fake_blender_modules()
        with patch.dict(sys.modules, mods):
            for mod in ('building_creator.operators.design', 'building_creator.operators.city',
                        'building_creator.blender.design_edit_scope', 'building_creator.operators.jobs',
                        'building_creator.operators.building'):
                sys.modules.pop(mod, None)
            from building_creator.operators import design as design_op
            from building_creator.operators import city as city_op
            from building_creator.core.city import CityDocument, placement

            # 1) design_load directly synchronizes without invoking city_edit
            synced = []
            bp = object()
            settings_obj = object()
            ctx = types.SimpleNamespace(scene=types.SimpleNamespace(bc_settings=settings_obj))
            fake_bpy.ops.building_creator.city_edit = MagicMock(side_effect=AssertionError('must not invoke city_edit'))
            with patch('building_creator.operators.jobs.generation_running', return_value=False), \
                    patch('building_creator.operators.building.selected_id', return_value='bldg_1'), \
                    patch('building_creator.operators.building.authoring_scene', return_value=ctx.scene), \
                    patch('building_creator.blender.adapters.execution.load_blueprint', return_value=bp), \
                    patch('building_creator.blender.property_groups.settings.synchronize', side_effect=lambda s, b: synced.append((s, b))):
                res = design_op.BC_OT_design_load().execute(ctx)
            self.assertEqual({'FINISHED'}, res)
            self.assertEqual([(settings_obj, bp)], synced)

            # 2) city_edit(scope='ONE') edits single-ref owned design in place, forks shared/cross-scene/mismatched
            did = new_id('bldg')
            p1 = placement(did)
            pid1 = p1['placement_id']
            single_city = CityDocument().edited(lambda d: (
                d['designs'].__setitem__(did, {'design_id': did, 'name': 'Solo'}),
                d['placements'].__setitem__(pid1, p1),
            ))
            scene = types.SimpleNamespace(
                name='Main',
                session_uid=10,
                bc_settings=types.SimpleNamespace(building_id=''),
                bc_city=types.SimpleNamespace(editing_placement='', edit_scope='ALL'),
                objects=[],
                get=lambda k, d=None: single_city.dumps() if k == 'bc_city_document' else d,
            )
            fake_bpy.data.scenes = [scene]
            obj = {'bc_city_placement_id': pid1, 'bc_city_design_id': did}
            edit_ctx = types.SimpleNamespace(scene=scene, active_object=obj)
            fork_calls = []
            fake_bpy.ops.building_creator.city_prepare = MagicMock(side_effect=lambda **kw: (fork_calls.append(kw), {'RUNNING_MODAL'})[1])

            synced.clear()
            op = city_op.BC_OT_city_edit()
            op.scope = 'ONE'
            with patch('building_creator.operators.jobs.generation_running', return_value=False), \
                    patch.object(city_op, 'selected', return_value=obj), \
                    patch.object(city_op, 'load_city', return_value=single_city), \
                    patch.object(city_op, 'source_scene', return_value=object()), \
                    patch('building_creator.blender.adapters.execution.load_blueprint', return_value=bp), \
                    patch('building_creator.blender.property_groups.settings.synchronize', side_effect=lambda s, b: synced.append((s, b))):
                res = op.execute(edit_ctx)
            self.assertEqual({'FINISHED'}, res)
            self.assertEqual([], fork_calls)
            self.assertEqual(pid1, scene.bc_city.editing_placement)
            self.assertEqual('ONE', scene.bc_city.edit_scope)
            self.assertEqual(1, len(synced))

            # Shared design (2 placements) MUST fork
            p2 = placement(did, position=(20, 0, 0))
            shared_city = single_city.edited(lambda d: d['placements'].__setitem__(p2['placement_id'], p2))
            scene_shared = types.SimpleNamespace(
                name='Main',
                session_uid=10,
                bc_settings=scene.bc_settings,
                bc_city=scene.bc_city,
                objects=[],
                get=lambda k, d=None: shared_city.dumps() if k == 'bc_city_document' else d,
            )
            fake_bpy.data.scenes = [scene_shared]
            op2 = city_op.BC_OT_city_edit()
            op2.scope = 'ONE'
            with patch('building_creator.operators.jobs.generation_running', return_value=False), \
                    patch.object(city_op, 'selected', return_value=obj), \
                    patch.object(city_op, 'load_city', return_value=shared_city), \
                    patch.object(city_op, 'source_scene', return_value=object()), \
                    patch('building_creator.blender.adapters.execution.load_blueprint', return_value=bp), \
                    patch('building_creator.blender.property_groups.settings.synchronize'):
                res2 = op2.execute(types.SimpleNamespace(scene=scene_shared, active_object=obj))
            self.assertEqual({'RUNNING_MODAL'}, res2)
            self.assertEqual([{'mode': 'FORK', 'design_id': did, 'placement_id': pid1}], fork_calls)

            # Design also present in another scene's designs MUST fork
            fork_calls.clear()
            other_city = CityDocument().edited(lambda d: d['designs'].__setitem__(did, {'design_id': did, 'name': 'Other'}))
            other_scene = types.SimpleNamespace(
                name='Other',
                session_uid=20,
                objects=[],
                get=lambda k, d=None: other_city.dumps() if k == 'bc_city_document' else d,
            )
            fake_bpy.data.scenes = [scene, other_scene]
            op3 = city_op.BC_OT_city_edit()
            op3.scope = 'ONE'
            with patch('building_creator.operators.jobs.generation_running', return_value=False), \
                    patch.object(city_op, 'selected', return_value=obj), \
                    patch.object(city_op, 'load_city', side_effect=lambda s: single_city if s is scene else other_city), \
                    patch.object(city_op, 'source_scene', return_value=object()), \
                    patch('building_creator.blender.adapters.execution.load_blueprint', return_value=bp), \
                    patch('building_creator.blender.property_groups.settings.synchronize'):
                res3 = op3.execute(types.SimpleNamespace(scene=scene, active_object=obj))
            self.assertEqual({'RUNNING_MODAL'}, res3)
            self.assertEqual(1, len(fork_calls))

    def test_8_design_transition_checks_scope_before_saving_and_readonly_city_checked_first(self):
        fake_bpy, mods = _fake_blender_modules()
        with patch.dict(sys.modules, mods):
            for mod in ('building_creator.operators.presets', 'building_creator.blender.design_edit_scope',
                        'building_creator.operators.jobs'):
                sys.modules.pop(mod, None)
            from building_creator.operators import presets as presets_op, jobs as jobs_op
            from building_creator.blender import design_edit_scope as scope_mod
            from building_creator.core.city import CityDocument

            # 1) _references checks doc.read_only BEFORE checking bid in designs
            future_doc = CityDocument({'format': 'org.buildingcreator.city', 'version': '9.0.0', 'city_id': 'city_future'})
            self.assertTrue(future_doc.read_only)
            future_scene = types.SimpleNamespace(
                name='FutureScene',
                session_uid=55,
                get=lambda k, d=None: future_doc.dumps() if k == 'bc_city_document' else d,
            )
            fake_bpy.data.scenes = [future_scene]
            with patch.object(scope_mod, 'load_city', return_value=future_doc):
                with self.assertRaisesRegex(ValueError, '읽기 전용'):
                    scope_mod._references(future_scene, None, 'bldg_any')

            # 2) BC_OT_design_transition checks require() BEFORE save_design()
            source_bp = types.SimpleNamespace(
                building_id='bldg_shared',
                hash='h1',
                read_only=False,
                to_dict=lambda: {'parameters': {'authoring.mode': 'AUTO'}},
            )
            op = presets_op.BC_OT_design_transition()
            op.target_profile = 'HOUSE'
            op.preset_path = ''
            op.building_id = 'bldg_shared'
            op.expected_hash = 'h1'
            op.save_before = 'SAVE'
            op.preset_name = 'Should not be saved'
            reports = []
            op.report = lambda lvl, msg: reports.append((lvl, msg))
            save_mock = MagicMock(side_effect=AssertionError('save_design must not run when scope fails'))
            with patch.object(jobs_op, 'generation_running', return_value=False), \
                    patch.object(presets_op, 'current', return_value=(types.SimpleNamespace(), source_bp, source_bp)), \
                    patch.object(presets_op, 'selected_id', return_value='bldg_shared'), \
                    patch.object(presets_op, 'save_design', save_mock):
                res = op.execute(types.SimpleNamespace(scene=future_scene, active_object=None))
            self.assertEqual({'CANCELLED'}, res)
            save_mock.assert_not_called()
            self.assertTrue(any('읽기 전용' in msg for _, msg in reports), reports)

    def test_9_road_connections_preserves_newer_environment_version(self):
        from test_intervillage_roads import specimen
        from building_creator.application.commands.road_connections import propose

        env, city, *ends = specimen()
        newer = env.edited(lambda d: d.update(version='1.49.0'))
        q = propose(newer, city, *ends)
        self.assertFalse(q['blocked'], q['report'])
        self.assertEqual('1.49.0', q['environment'].data['version'])

    def test_10_ground_normal_version_check_and_water_editor_missing_water_edges(self):
        fake_bpy, mods = _fake_blender_modules()
        ground_sources = types.ModuleType('building_creator.blender.ground_sources')
        ground_sources.mesh_snapshot = MagicMock(return_value=({'vertices': [], 'attributes': []}, []))
        ground_sources.material_evidence = MagicMock()
        ground_sources.validate_links = MagicMock()
        mods['building_creator.blender.ground_sources'] = ground_sources
        with patch.dict(sys.modules, mods):
            for mod in ('building_creator.blender.ground_runtime', 'building_creator.blender.water_editor'):
                sys.modules.pop(mod, None)
            from building_creator.blender import ground_runtime, water_editor
            from building_creator.core.environment import EnvironmentDocument

            # 1) water_editor.prepare on document without 'water_edges' key handles blocked NODE without KeyError
            env_without_edges = EnvironmentDocument()
            env_without_edges.data.pop('water_edges', None)
            env_without_edges.data['water_nodes'] = {}
            req = {
                'water_mode': 'NODE',
                'water_node_action': 'EDIT',
                'region': 'reg_missing',
                'water_node_id': 'wnod_missing',
                'water_edge_id': '',
                'local_position': [0.0, 0.0, 0.0],
                'water_role': 'SOURCE',
                'water_index': 1,
            }
            with patch('building_creator.application.commands.water_network.node', side_effect=ValueError('blocked')), \
                    patch('building_creator.core.water_network.report', return_value={}), \
                    patch('building_creator.application.commands.water_network.level_impact', return_value=None):
                q = water_editor.prepare(env_without_edges, None, None, req)
            self.assertTrue(q['blocked'])
            self.assertEqual([], q['report']['affected_edge_ids'])
            self.assertIn('blocked', q['report']['reasons'])

            # 2) ground_runtime.accept_proposal allows >= 1.31.0 (e.g. 1.49.0) and rejects < 1.31.0 (e.g. 1.30.0)
            for version, should_reject in (('1.30.0', True), ('1.39.0', False), ('1.49.0', False)):
                env = types.SimpleNamespace(
                    building_id='env_1',
                    data={
                        'version': version,
                        'frames': {'frame_1': {'origin': [0, 0, 0], 'yaw': 0}},
                        'grounds': {
                            'grd_1': {
                                'frame_id': 'frame_1',
                                'mesh': {'org.buildingcreator.ground.normal_encoding': {'v': 1}},
                                'extensions': {},
                            }
                        },
                    },
                )
                class _Obj(dict):
                    modifiers = []
                o = _Obj(bc_ground_copy=True, bc_environment_id='env_1', bc_environment_component='cmp_1')
                entry = types.SimpleNamespace(geometry_value=lambda k: 'grd_1')
                plan = types.SimpleNamespace(by_id={'cmp_1': entry})
                with patch.object(ground_runtime, 'load_environment', return_value=env), \
                        patch.object(ground_runtime, 'load_city', return_value=None), \
                        patch.object(ground_runtime, 'load_environment_plan', return_value=plan):
                    if should_reject:
                        with self.assertRaisesRegex(ValueError, '알 수 없는 법선 데이터'):
                            ground_runtime.accept_proposal(types.SimpleNamespace(), o)
                    else:
                        # Passes the normal_key version check and hits the rigid-frame check afterwards
                        with self.assertRaisesRegex(AttributeError, 'parent'):
                            ground_runtime.accept_proposal(types.SimpleNamespace(), o)


if __name__ == '__main__':
    unittest.main()
