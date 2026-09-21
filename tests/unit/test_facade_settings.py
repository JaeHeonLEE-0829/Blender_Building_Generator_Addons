"""Facade inheritance, bounded inputs and exclusion-first cell semantics."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.facade import CELL_CLASSES,facade_settings,resolve_cell,cell_allows_windows


class FacadeSettingsTests(unittest.TestCase):
    def test_linked_controls_ignore_local_override_without_mutating_it(self):
        parameters={'facade.bays':4,'window.width':1.4,'facade.regions':{'front':{'bays':2,'window_width':.8}}}
        before=copy.deepcopy(parameters)
        front=facade_settings(parameters,'front',6)
        right=facade_settings(parameters,'right',6)
        self.assertEqual(front,right)
        self.assertEqual(4,front['bays']); self.assertEqual(1.4,front['window_width'])
        self.assertEqual(before,parameters)

    def test_unlinked_facade_merges_only_its_own_values(self):
        parameters={'facade.linked':False,'window.height':2,'facade.regions':{
            'front':{'bays':2,'window_width':.8,'mullions':0},'back':{'bays':5}}}
        front=facade_settings(parameters,'front',3)
        back=facade_settings(parameters,'back',3)
        self.assertEqual((2,.8,2,0),(front['bays'],front['window_width'],front['window_height'],front['mullions']))
        self.assertEqual(5,back['bays']); self.assertEqual(1.8,back['window_width'])
        self.assertEqual(3,facade_settings(parameters,'edge_4',3)['bays'])

    def test_all_cell_classes_supported_with_one_based_exact_slot_keys(self):
        for classification in CELL_CLASSES:
            with self.subTest(classification=classification):
                parameters={'facade.bays':4,'facade.cells':{'front.2.3':classification}}
                self.assertEqual(classification,resolve_cell(parameters,'front',2,3))
                self.assertEqual('WINDOW',resolve_cell(parameters,'front',2,2))
                self.assertEqual(classification=='WINDOW',cell_allows_windows(classification))

    def test_region_default_and_profile_entrance_are_overridable_by_explicit_cells(self):
        parameters={'facade.linked':False,'facade.regions':{'front':{'default_cell':'BLIND'}}}
        settings=facade_settings(parameters,'front',3)
        self.assertEqual('BLIND',resolve_cell(parameters,'front',1,2,settings=settings))
        self.assertEqual('DOOR_MAIN',resolve_cell(parameters,'front',1,2,'DOOR_MAIN',settings=settings))
        parameters['facade.cells']={'front.1.2':'DOOR_SERVICE'}
        self.assertEqual('DOOR_SERVICE',resolve_cell(parameters,'front',1,2,'DOOR_MAIN',settings=settings))

    def test_reservations_override_windows_and_masks_are_order_independent(self):
        masks=[{'facade':'front','floor_start':2,'floor_end':3,'bay_start':2,'bay_end':4},
               {'facade':'*','floor_start':3,'floor_end':3,'class':'EXCLUSION'}]
        parameters={'facade.bays':4,'facade.cells':{'front.2.3':'WINDOW','front.3.3':'WINDOW'},'facade.reserved_regions':masks}
        self.assertEqual('RESERVED',resolve_cell(parameters,'front',2,3))
        self.assertEqual('EXCLUSION',resolve_cell(parameters,'front',3,3))
        self.assertEqual('WINDOW',resolve_cell(parameters,'right',2,3))
        parameters['facade.reserved_regions']=list(reversed(masks))
        self.assertEqual('EXCLUSION',resolve_cell(parameters,'front',3,3))
        self.assertFalse(cell_allows_windows(resolve_cell(parameters,'front',2,3)))

    def test_invalid_dimensions_bays_and_masks_fail_explicitly(self):
        for parameters in ({'facade.bays':0},{'facade.bays':101},{'facade.bays':True},{'window.width':float('nan')},
                           {'window.height':-.1},{'window.frame':1},{'window.mullions':33},{'facade.linked':'false'},
                           {'facade.linked':False,'facade.regions':{'front':{'unknown':1}}}):
            with self.subTest(parameters=parameters),self.assertRaises(ValueError):
                facade_settings(parameters,'front',4)
        for mask in ({'facade':'front','floor_start':4,'floor_end':2},{'facade':'front','class':'WINDOW'},
                     {'facade':'front','bay_start':0},{'facade':'front','bay_end':101}):
            with self.subTest(mask=mask),self.assertRaises(ValueError):
                resolve_cell({'facade.reserved_regions':[mask]},'front',1,1)
        with self.assertRaises(ValueError):
            resolve_cell({'facade.bays':2},'front',1,3)
        with self.assertRaises(ValueError):
            resolve_cell({},'front',0,1)


if __name__=='__main__':
    unittest.main()
