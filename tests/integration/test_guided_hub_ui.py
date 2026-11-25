"""Headless Blender 5.2 end-to-end verification for the Guided Coarse-to-Fine Hub UI."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment, load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.blender.property_groups.settings import PARAMETERS
from building_creator.blender.selection_intent import (
    SelectionSyncRuntime,
    active_draft_status,
    classify_selection,
)
from building_creator.ui.hub.panel import BC_PT_hub
from building_creator.ui.hub.look_cards import BC_PT_hub_expert


class _MockOpProps:
    def __init__(self, op_idname: str, rna_props):
        object.__setattr__(self, '_op_idname', op_idname)
        object.__setattr__(self, '_rna_props', rna_props)

    def __setattr__(self, key, value):
        rna_props = object.__getattribute__(self, '_rna_props')
        op_idname = object.__getattribute__(self, '_op_idname')
        assert key in rna_props, f'Operator {op_idname!r} has no RNA property {key!r}'
        object.__setattr__(self, key, value)


class _RecordingLayout:
    """Mock UILayout verifying that panel draw() calls valid RNA props and operators."""
    def __init__(self, logs=None):
        self.logs = logs if logs is not None else []
        self.enabled = True
        self.active = True
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.ui_units_x = 0.0
        self.use_property_split = False
        self.use_property_decorate = True
        self.operator_context = 'INVOKE_DEFAULT'

    def _child(self):
        return _RecordingLayout(self.logs)

    def row(self, align=False, heading=''):
        return self._child()

    def column(self, align=False, heading=''):
        return self._child()

    def box(self):
        return self._child()

    def split(self, factor=0.0, align=False):
        return self._child()

    def grid_flow(self, row_major=False, columns=0, even_columns=False, even_rows=False, align=False):
        return self._child()

    def separator(self, factor=1.0):
        pass

    def label(self, text='', icon='NONE', icon_value=0):
        self.logs.append(('label', text, icon))

    def prop(self, data, property, text=None, icon='NONE', expand=False, slider=False, toggle=-1, index=-1, emboss=True, **kwargs):
        assert data is not None, f'prop called with None data for {property}'
        assert hasattr(data, property), f'{type(data).__name__} has no RNA property {property!r}'
        self.logs.append(('prop', type(data).__name__, property))

    def prop_enum(self, data, property, value, text='', icon='NONE', **kwargs):
        assert hasattr(data, property), f'{type(data).__name__} has no enum property {property!r}'
        self.logs.append(('prop_enum', property, value))

    def prop_search(self, data, property, search_data, search_property, text='', icon='NONE', **kwargs):
        assert hasattr(data, property), f'{type(data).__name__} has no property {property!r}'
        self.logs.append(('prop_search', property))

    def template_icon(self, icon_value, scale=1.0):
        self.logs.append(('template_icon', icon_value))

    def template_icon_view(self, data, property, show_labels=False, scale=6.0, scale_popup=5.0):
        assert hasattr(data, property), f'{type(data).__name__} has no icon_view property {property!r}'
        self.logs.append(('template_icon_view', property))

    def template_curve_mapping(self, data, property, **kwargs):
        self.logs.append(('template_curve_mapping', property))

    def progress(self, factor=0.0, type='BAR', text=''):
        self.logs.append(('progress', factor, text))

    def popover(self, panel, text='', icon='NONE'):
        assert hasattr(bpy.types, panel), f'Popover panel {panel!r} is not registered'
        self.logs.append(('popover', panel))

    def operator(self, operator, text='', icon='NONE', emboss=True, depress=False, icon_value=0):
        mod_name, op_name = operator.split('.', 1)
        container = getattr(bpy.ops, mod_name, None)
        assert container is not None and hasattr(container, op_name), f'Unregistered operator {operator!r}'
        op_fn = getattr(container, op_name)
        rna_props = op_fn.get_rna_type().properties
        self.logs.append(('operator', operator, text))
        return _MockOpProps(operator, rna_props)


def _ui_context(scene):
    vl = scene.view_layers[0]
    return SimpleNamespace(
        scene=scene,
        view_layer=vl,
        active_object=vl.objects.active,
        selected_objects=[o for o in scene.objects if o.select_get(view_layer=vl)],
        region=SimpleNamespace(type='UI', width=320, height=800, x=0, y=0),
        area=SimpleNamespace(type='VIEW_3D', spaces=SimpleNamespace(active=None), regions=[]),
        space_data=None,
        window=bpy.context.window,
        window_manager=bpy.context.window_manager,
    )


def _draw_panel(panel_cls, ctx):
    dummy = SimpleNamespace(layout=_RecordingLayout())
    panel_cls.draw(dummy, ctx)
    return dummy.layout.logs


def _pump_display_reads(scene):
    from building_creator.blender import display_environment as disp_env
    import time
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        st = disp_env.state(scene)
        if st.status != 'PENDING':
            return st
        disp_env._tick()
        time.sleep(0.01)
    return disp_env.state(scene)


class GuidedHubIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def setUp(self):
        self.original_scene = bpy.context.window.scene
        self.scene = bpy.data.scenes.new('GuidedHubTest')
        bpy.context.window.scene = self.scene

    def tearDown(self):
        from building_creator.operators import (
            environment as env_op,
            roads as road_op,
            parcels as parcel_op,
            fences as fence_op,
        )
        env_op.cancel_all()
        road_op.cancel_all()
        parcel_op.cancel_all()
        fence_op.cancel_all()
        bpy.context.window.scene = self.original_scene
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.scenes.remove(self.scene)

    def test_ui_proxy_fields_excluded_from_blueprint_parameters(self):
        for ui_only in ('ui_mode', 'hub_stage', 'selection_zoom', 'show_detail_props', 'live_update', 'last_theme_key'):
            self.assertNotIn(ui_only, PARAMETERS)

    def test_legacy_panels_gated_in_guided_mode_and_restored_in_classic_or_test_mode(self):
        ctx = _ui_context(self.scene)
        self.assertEqual('GUIDED', self.scene.bc_settings.ui_mode)
        self.assertTrue(BC_PT_hub.poll(ctx))
        for legacy_name in ('BC_PT_building', 'BC_PT_city', 'BC_PT_environment', 'BC_PT_asset_inspection'):
            panel_cls = getattr(bpy.types, legacy_name)
            self.assertFalse(panel_cls.poll(ctx), f'{legacy_name} should hide in GUIDED mode')

        self.scene.bc_settings.ui_mode = 'CLASSIC'
        self.assertTrue(bpy.types.BC_PT_building.poll(ctx))
        self.assertTrue(bpy.types.BC_PT_environment.poll(ctx))

        self.scene.bc_settings.ui_mode = 'GUIDED'
        bpy.utils.unregister_class(BC_PT_hub)
        try:
            self.assertTrue(bpy.types.BC_PT_building.poll(ctx))
        finally:
            bpy.utils.register_class(BC_PT_hub)

    def test_empty_scene_quick_start_and_coarse_to_fine_world_selection(self):
        ctx = _ui_context(self.scene)
        sel = classify_selection(ctx)
        self.assertEqual('EMPTY_SCENE', sel.kind)
        logs = _draw_panel(BC_PT_hub, ctx)
        self.assertTrue(any(item[0] == 'operator' and item[1] == 'building_creator.quick_start' for item in logs))

        res = bpy.ops.building_creator.quick_start(preset_key='COMMERCIAL_STREET')
        self.assertEqual({'FINISHED'}, res)
        _pump_display_reads(self.scene)
        env = load_environment(self.scene)
        city = load_city(self.scene)
        self.assertIsNotNone(env)
        self.assertGreater(len(env.data['roads']), 0)
        self.assertGreater(len(env.data['parcels']), 0)
        self.assertIsNotNone(city)
        self.assertGreater(len(city.data['placements']), 0)

        plan = load_environment_plan(self.scene)
        vl = self.scene.view_layers[0]

        def select_only(target):
            for o in self.scene.objects:
                o.select_set(False, view_layer=vl)
            target.select_set(True, view_layer=vl)
            vl.objects.active = target
            SelectionSyncRuntime._last_key = None
            SelectionSyncRuntime._run_timer()

        road_obj = next(
            o for o in self.scene.objects
            if o.get('bc_environment_component')
            and plan.by_id[o['bc_environment_component']].component['semantic'].startswith('road:')
        )
        select_only(road_obj)
        ctx = _ui_context(self.scene)
        road_sel = classify_selection(ctx)
        self.assertEqual('ROAD', road_sel.kind)
        self.assertTrue(bool(self.scene.bc_environment.road_selection_id))
        _draw_panel(BC_PT_hub, ctx)

        parcel_obj = next(o for o in self.scene.objects if o.get('bc_parcel_boundary'))
        select_only(parcel_obj)
        ctx = _ui_context(self.scene)
        parcel_sel = classify_selection(ctx)
        self.assertEqual('PARCEL', parcel_sel.kind)
        self.assertEqual(parcel_sel.ids['parcel_id'], self.scene.bc_environment.parcel_selection_id)
        _draw_panel(BC_PT_hub, ctx)

        city_obj = next(
            o for o in self.scene.objects
            if o.get('bc_city_placement_id') and not o.get('bc_city_preview')
        )
        select_only(city_obj)
        ctx = _ui_context(self.scene)
        bldg_sel = classify_selection(ctx)
        self.assertEqual('CITY_BUILDING', bldg_sel.kind)
        _draw_panel(BC_PT_hub, ctx)
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.smart_fix(fix_id='AUTO_SCOPE_ONE'))
        _pump_display_reads(self.scene)
        ctx = _ui_context(self.scene)
        bldg_sel_after = classify_selection(ctx)
        self.assertTrue(bldg_sel_after.scope_ready)
        _draw_panel(BC_PT_hub, ctx)

    def test_standalone_building_part_zoom_smart_fix_and_look_stage(self):
        from building_creator.profiles.authoring import create_blueprint
        from building_creator.blender.property_groups.settings import synchronize

        bp = create_blueprint('HOUSE', seed=7)
        with runtime.MutationGuard():
            bp, _, _ = runtime.service(self.scene).generate(bp)
        synchronize(self.scene.bc_settings, bp)
        self.scene.bc_settings.hub_stage = 'REFINE'

        vl = self.scene.view_layers[0]
        comp_obj = next(
            o for o in self.scene.objects
            if o.get('bc_building_id') == bp.building_id and o.get('bc_component_id')
        )
        for o in self.scene.objects:
            o.select_set(False, view_layer=vl)
        comp_obj.select_set(True, view_layer=vl)
        vl.objects.active = comp_obj

        ctx = _ui_context(self.scene)
        whole_sel = classify_selection(ctx)
        self.assertEqual('STANDALONE_BUILDING', whole_sel.kind)
        _draw_panel(BC_PT_hub, ctx)

        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.hub_navigate(action='ZOOM_PART'))
        ctx = _ui_context(self.scene)
        part_sel = classify_selection(ctx)
        self.assertEqual('BUILDING_PART', part_sel.kind)
        _draw_panel(BC_PT_hub, ctx)

        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.hub_navigate(action='ZOOM_BUILDING', target_id=bp.building_id))
        self.assertEqual('BUILDING', self.scene.bc_settings.selection_zoom)

        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.hub_navigate(action='STAGE', stage='LOOK_EXPORT'))
        ctx = _ui_context(self.scene)
        _draw_panel(BC_PT_hub, ctx)
        _draw_panel(BC_PT_hub_expert, ctx)

        for lang in ('KO', 'EN'):
            self.scene.bc_settings.language = lang
            _draw_panel(BC_PT_hub, ctx)

    def test_mountain_cached_selection_tree_smart_fix_and_bridge_workflow(self):
        import time
        from building_creator.application.commands.environment import height_strokes
        from building_creator.blender.bridge_runtime import contacts as bridge_contacts
        from building_creator.blender.village_runtime import commit_steps
        from building_creator.core.frames import point
        from building_creator.core.vegetation import rows as veg_rows
        from building_creator.operators.viewport_pick import solve_pedestrian_bridge
        from building_creator.ui.hub import world_cards

        res = bpy.ops.building_creator.quick_start(preset_key='MOUNTAIN_PASS')
        self.assertEqual({'FINISHED'}, res)
        _pump_display_reads(self.scene)
        env = load_environment(self.scene)
        self.assertIsNotNone(env)
        self.assertEqual(1, len(env.data['roads']))

        # 1. Verify unscoped classify_selection memoization runs under 1.0 ms on 118KB Mountain doc
        ctx = _ui_context(self.scene)
        classify_selection(ctx)  # warm up cache
        t0 = time.perf_counter()
        for _ in range(25):
            classify_selection(ctx)
        avg_ms = (time.perf_counter() - t0) / 25.0 * 1000.0
        self.assertLess(avg_ms, 1.0, f'Expected cached classify_selection < 1.0ms, got {avg_ms:.3f}ms')

        # 2. Verify every world card renders cleanly with strict operator property validation
        self.scene.bc_settings.show_detail_props = True
        for card_kind in (
            'WORLD_OVERVIEW', 'TERRAIN', 'VEGETATION', 'ROAD', 'JUNCTION', 'CROSSING',
            'BRIDGE', 'PARCEL', 'YARD', 'CULTIVATION', 'FENCE', 'POLE', 'FACILITY',
            'WIRE', 'WATER', 'COAST', 'REGION',
        ):
            mock_layout = _RecordingLayout()
            fake_sel = classify_selection(ctx)
            from dataclasses import replace
            world_cards.draw_world_card(mock_layout, ctx, replace(fake_sel, kind=card_kind), active_draft_status(ctx))

        # 3. Propose a road directly through an existing tree along a <=9.5% contour so it blocks on vegetation,
        #    then verify Smart Fix CLEAR_OBSTRUCTING_TREES clears the blocking plants & realizes the road!
        gid = next(iter(env.data['grounds']))
        rid = next(iter(env.data['regions']))
        ground = env.data['grounds'][gid]
        strokes = env.data['strokes']
        frame = env.data['frames'][ground['frame_id']]
        from building_creator.generators.environment import raw_height

        chosen_pair = None
        for kind, r in veg_rows(env.data['vegetation'][gid]):
            if kind not in ('TREE', 'SHRUB'):
                continue
            tp = point(frame, r[:3])
            if tp[1] < 38.0 or tp[1] > 54.0 or abs(tp[0]) > 44.0:
                continue
            import math
            for deg in (0, 15, 165, 30, 150):
                ang = math.radians(deg)
                dx, dy = math.cos(ang) * 5.0, math.sin(ang) * 5.0
                ax, ay = tp[0] - dx, tp[1] - dy
                bx, by = tp[0] + dx, tp[1] + dy
                za = raw_height(ground, ax, ay, strokes) + 0.06
                zb = raw_height(ground, bx, by, strokes) + 0.06
                if abs(zb - za) / 10.0 <= 0.06:
                    chosen_pair = ((ax, ay, za), (bx, by, zb))
                    break
            if chosen_pair is not None:
                break
        self.assertIsNotNone(chosen_pair, 'Expected a gentle foothill segment passing through a tree/shrub')

        s = self.scene.bc_environment
        s.road_action = 'CREATE'
        s.road_region_id = rid
        s.road_connection = 'NONE'
        s.road_edit_width = 3.0
        s.road_edit_sidewalk = 0.0
        s.road_position = chosen_pair[0]
        s.road_end_position = chosen_pair[1]

        # 3. Verify explicit PREVIEW still exposes CLEAR_OBSTRUCTING_TREES Smart Fix,
        #    AND verify terrain brushing + 1-step Guided live_commit auto-clears unlocked plants
        #    without ever failing on '저장된 식생의 접지 높이가 다릅니다'!
        bpy.ops.building_creator.road_edit(action='PREVIEW')
        draft = active_draft_status(ctx)
        self.assertTrue(draft.active and draft.blocked, 'Road preview through tree should surface Smart Fix')
        fix_ids = [f.fix_id for f in draft.smart_fixes]
        self.assertIn('CLEAR_OBSTRUCTING_TREES', fix_ids, draft.raw_reasons)
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.smart_fix(fix_id='CLEAR_OBSTRUCTING_TREES'))

        after_draft = active_draft_status(ctx)
        self.assertFalse(after_draft.blocked, f'Road still blocked after CLEAR_OBSTRUCTING_TREES: {after_draft.raw_reasons}')
        env_after_road = load_environment(self.scene)
        self.assertEqual(2, len(env_after_road.data['roads']))

        # 4. Carve an 11m-deep canyon on terrain with frozen_points, then place BOTH:
        #    (a) a second road in 1 seamless live_commit(domain='ROAD') call, AND
        #    (b) a pedestrian bridge starting right ON the mountain road across the asymmetric canyon!
        from building_creator.blender import bridge_editor
        from building_creator.operators import environment as env_op
        env_cur = load_environment(self.scene)
        canyon_stamps = [
            ((-11.5, -26.0, 8.0), 8.5, -9.5),
            ((-11.5, -30.0, 7.5), 8.5, -9.0),
        ]
        sculpted_doc = height_strokes(env_cur, gid, canyon_stamps)
        env_op._edits[self.scene.as_pointer()] = (env_cur.hash, sculpted_doc)
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.environment(action='BRUSH'))

        env_sculpted = load_environment(self.scene)
        cur_strokes = [st for st in env_sculpted.data['strokes'] if st['ground_id'] == gid]
        r2_a = (18.0, -21.94, raw_height(ground, 18.0, -21.94, cur_strokes) + 0.06)
        r2_b = (20.5, -51.65, raw_height(ground, 20.5, -51.65, cur_strokes) + 0.06)
        from building_creator.operators.viewport_pick import solve_freehand_road_endpoints
        r2_a, r2_b = solve_freehand_road_endpoints(env_sculpted, rid, r2_a, r2_b, 3.0, 0.0)
        s.road_action = 'CREATE'
        s.road_region_id = rid
        s.road_connection = 'NONE'
        s.road_edit_width = 3.0
        s.road_edit_sidewalk = 0.0
        s.road_position = r2_a
        s.road_end_position = r2_b
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.live_commit(domain='ROAD'))
        post_r2_draft = active_draft_status(ctx)
        self.assertFalse(post_r2_draft.blocked, f'Sculpted-terrain road failed: {post_r2_draft.raw_reasons}')
        env_after_r2 = load_environment(self.scene)
        self.assertEqual(3, len(env_after_r2.data['roads']))

        # Click starting right ON the existing mountain contour road across the sculpted canyon
        solved_bridge = solve_pedestrian_bridge(
            env_after_r2,
            rid,
            (-10.81, -16.14, 9.60),
            (-12.16, -39.05, 6.88),
            preferred_width=2.4,
        )
        s.region_selection_id = rid
        s.bridge_action = 'CREATE'
        s.bridge_kind = 'PEDESTRIAN'
        s.bridge_width = solved_bridge['width']
        s.bridge_sidewalk = 0.0
        s.bridge_start = solved_bridge['world_start']
        s.bridge_end = solved_bridge['world_end']
        s.bridge_deck_height = solved_bridge['deck_height']
        s.bridge_approach_length = solved_bridge['approach_length']
        s.bridge_pier_spacing = solved_bridge['pier_spacing']
        s.bridge_channel_clearance = solved_bridge['channel_clearance']
        bridge_editor.choices(self.scene, preserve=False)
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.live_commit(domain='BRIDGE'))
        b_draft = active_draft_status(ctx)
        self.assertFalse(b_draft.blocked, f'Canyon bridge remained blocked: {b_draft.raw_reasons}')

        env_final = load_environment(self.scene)
        self.assertEqual(1, len(env_final.data.get('bridges', {})))
        bridge_contacts(self.scene, env_final, load_environment_plan(self.scene))

        # 5. Connect a new road flush to the South landing of that canyon bridge at an angle
        #    AND auto-merge a 3-way T-junction onto the main mountain contour road!
        import json as _json
        from building_creator.operators.viewport_pick import solve_road_plan

        bridge_rec = next(iter(env_final.data['bridges'].values()))
        br_end_w = point(frame, bridge_rec['points'][-1])
        link_plan = solve_road_plan(
            env_final,
            rid,
            (br_end_w[0] - 0.05, br_end_w[1] + 0.15, br_end_w[2]),
            (br_end_w[0] + 6.5, br_end_w[1] - 11.5, br_end_w[2] - 0.4),
            2.2,
            0.0,
            city=load_city(self.scene),
        )
        self.assertEqual('BRIDGE_LINK', link_plan['mode'])
        s.road_region_id = rid
        s.road_action = link_plan['action']
        s.road_connection = link_plan['road_connection']
        s.road_edit_width = 2.2
        s.road_edit_sidewalk = 0.0
        s.road_position = link_plan['road_position']
        s.road_end_position = link_plan['road_end_position']
        s.road_via_points = _json.dumps([list(p) for p in link_plan['road_via_points']]) if link_plan['road_via_points'] else ''
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.live_commit(domain='ROAD'))
        d_link = active_draft_status(ctx)
        self.assertFalse(d_link.blocked, f'Bridge-linked road failed: {d_link.raw_reasons}')
        env_linked = load_environment(self.scene)
        self.assertEqual(4, len(env_linked.data['roads']))
        bridge_contacts(self.scene, env_linked, load_environment_plan(self.scene))

        main_road = next(r for r in env_linked.data['roads'].values() if len(r['points']) >= 8)
        m_p1, m_p2 = point(frame, main_road['points'][1]), point(frame, main_road['points'][2])
        mx, my, mz = (m_p1[0] + m_p2[0]) * 0.5, (m_p1[1] + m_p2[1]) * 0.5, m_p1[2]
        t_plan = solve_road_plan(
            env_linked,
            rid,
            (mx, my + 0.2, mz),
            (mx + 3.0, my - 11.0, mz - 0.3),
            2.2,
            0.0,
            city=load_city(self.scene),
        )
        self.assertEqual('T_START', t_plan['mode'])
        s.road_region_id = rid
        s.road_action = t_plan['action']
        s.road_connection = t_plan['road_connection']
        s.road_connect_target_id = t_plan['road_connect_target_id']
        s.road_connect_segment_id = t_plan['road_connect_segment_id']
        s.road_connect_height = t_plan['road_connect_height']
        s.road_connect_segment_b_index = int(t_plan.get('segment_b_index', 0))
        s.road_position = t_plan['road_position']
        s.road_end_position = t_plan['road_end_position']
        s.road_via_points = _json.dumps([list(p) for p in t_plan['road_via_points']]) if t_plan['road_via_points'] else ''
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.live_commit(domain='ROAD'))
        d_t = active_draft_status(ctx)
        self.assertFalse(d_t.blocked, f'Auto T-junction road failed: {d_t.raw_reasons}')
        env_merged = load_environment(self.scene)
        self.assertEqual(1, len(env_merged.data.get('road_junctions', {})))

        # Auto-build 3D Connection Hub modules at bridge-road seams and verify Guided Hub card + selection!
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.connection_hub_edit(action='AUTO_SEAMS'))
        _pump_display_reads(self.scene)
        env_hubs = load_environment(self.scene)
        hubs_map = env_hubs.data.get('connection_hubs', {})
        self.assertGreaterEqual(len(hubs_map), 1)
        plan_hubs = load_environment_plan(self.scene)
        hub_obj = next(
            o for o in self.scene.objects
            if o.get('bc_environment_component')
            and plan_hubs.by_id[o['bc_environment_component']].component['semantic'].startswith('hub:')
        )
        vl = self.scene.view_layers[0]
        for o in self.scene.objects:
            o.select_set(False, view_layer=vl)
        hub_obj.select_set(True, view_layer=vl)
        vl.objects.active = hub_obj
        SelectionSyncRuntime._last_key = None
        SelectionSyncRuntime._run_timer()
        ctx_hub = _ui_context(self.scene)
        hub_sel = classify_selection(ctx_hub)
        self.assertEqual('CONNECTION_HUB', hub_sel.kind)
        _draw_panel(BC_PT_hub, ctx_hub)

        # Switch hub style to PLAZA and apply cleanly; verify bridge contacts & reconciliation still pass
        s.hub_style = 'PLAZA'
        s.hub_radius = 2.8
        self.assertEqual({'FINISHED'}, bpy.ops.building_creator.connection_hub_edit(action='APPLY'))
        env_hubs2 = load_environment(self.scene)
        self.assertEqual('PLAZA', env_hubs2.data['connection_hubs'][s.hub_selection_id]['style'])
        bridge_contacts(self.scene, env_hubs2, load_environment_plan(self.scene))

        # Verify duplicate-connection REPLACE dialog replaces the existing bridge-linked road cleanly
        from building_creator.core.connection_hubs import detect_occupied_connections
        occ = detect_occupied_connections(env_hubs2.data, rid, br_end_w, mode='ROAD_DRAW')
        self.assertTrue(occ)
        old_rep_id = occ[0]['replace_id']
        self.assertEqual(
            {'FINISHED'},
            bpy.ops.building_creator.confirm_connection_action(
                choice='REPLACE',
                draw_mode='ROAD_DRAW',
                region_id=rid,
                pt_a=(br_end_w[0] - 0.05, br_end_w[1] + 0.15, br_end_w[2]),
                pt_b=(br_end_w[0] - 5.5, br_end_w[1] - 11.0, br_end_w[2] - 0.3),
                occupied_label=occ[0]['label_ko'],
                replace_kind=occ[0]['replace_kind'],
                replace_id=old_rep_id,
                hub_id=occ[0].get('hub_id', ''),
                hub_center=tuple(occ[0]['center_world']),
            ),
        )
        env_rep = load_environment(self.scene)
        self.assertNotIn(old_rep_id, env_rep.data['roads'])
        bridge_contacts(self.scene, env_rep, load_environment_plan(self.scene))

        # Verify 1-click delete_infra_entity cleanly removes the bridge & auto-prunes orphaned hubs
        br_to_del = next(iter(env_rep.data['bridges']))
        self.assertEqual(
            {'FINISHED'},
            bpy.ops.building_creator.delete_infra_entity(target_kind='BRIDGE', target_id=br_to_del),
        )
        env_deleted = load_environment(self.scene)
        self.assertNotIn(br_to_del, env_deleted.data.get('bridges', {}))


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(GuidedHubIntegrationTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
