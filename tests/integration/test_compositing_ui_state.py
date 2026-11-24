"""Transient UI data must not become a second Scene/undo authority."""
import unittest
import bpy
from building_creator.blender.property_groups.compositing import settings,clear_ui
from building_creator.core.scene_look import SceneLookDocument
from building_creator.blender.adapters.scene_look import DOCUMENT
from test_compositing import ready


class CompositorUiStateNative(unittest.TestCase):
    def test_widget_changes_belong_to_window_manager_and_leave_scene_data_exact(self):
        sc=bpy.data.scenes.new('Transient compositor inputs');sc['future']={'preserve':[1,2]};before={k:str(v) for k,v in sc.items()};ui=settings(sc);self.assertEqual(bpy.context.window_manager,ui.id_data);ui.background.ev=.375;ui.layer='A pending explicit layer';self.assertEqual(ui.as_pointer(),settings(sc).as_pointer());self.assertEqual(before,{k:str(v) for k,v in sc.items()});clear_ui();self.assertEqual(before,{k:str(v) for k,v in sc.items()})

    def test_new_ui_reads_authoritative_values_without_rewriting_legacy_or_opaque_data(self):
        sc=bpy.data.scenes.new('Read compositor inputs');doc=SceneLookDocument().composite(ready(),lighting_active=False);doc=doc.composite({'background':{'color':{'ev':.75}}},lighting_active=False);sc[DOCUMENT]=doc.dumps();sc['bc_compositor']={'legacy_UI_data':'preserved'};raw=sc[DOCUMENT];ui=settings(sc);self.assertEqual(.75,ui.background.ev);ui.background.ev=1.;clear_ui();self.assertEqual(raw,sc[DOCUMENT]);self.assertEqual('preserved',sc['bc_compositor']['legacy_UI_data']);self.assertEqual(.75,settings(sc).background.ev)
