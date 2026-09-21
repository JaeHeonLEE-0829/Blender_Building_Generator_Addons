import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.profiles.details import add_massing_details


class MassingDetailsTests(unittest.TestCase):
    polygon=[[-5,-4],[5,-4],[5,4],[-5,4]]

    def run_details(self,parameters):
        calls=[]
        def add(slot,typ,semantic,stage,host,**kwargs):
            calls.append({'slot':slot,'type':typ,'semantic':semantic,'stage':stage,'host':host,**kwargs})
            return 'id:'+slot
        result=add_massing_details(parameters,self.polygon,4,3,'foot','mass',add)
        return result,calls

    def test_opt_in_defaults_and_rooftop_stacking(self):
        self.assertEqual(0,self.run_details({})[0]['count'])
        result,calls=self.run_details({'massing.podium':True,'massing.mechanical':True,'massing.penthouse':True})
        self.assertEqual(3,result['count'])
        by_semantic={c['semantic']:c for c in calls}
        self.assertEqual(12,by_semantic['MASSING.MECHANICAL']['pos'][2])
        self.assertEqual(14,by_semantic['MASSING.PENTHOUSE']['pos'][2])
        self.assertEqual('foot',by_semantic['MASSING.PODIUM']['host'])
        self.assertEqual('mass',by_semantic['MASSING.PENTHOUSE']['host'])
        self.assertTrue(all(c['params']['enclosed'] for c in calls))

    def test_wings_have_stable_slots_independent_of_list_order(self):
        east={'id':'east','polygon':[[5,-2],[10,-2],[10,2],[5,2]],'floor_count':2}
        west={'id':'west','polygon':[[-10,-2],[-5,-2],[-5,2],[-10,2]],'enclosed':False}
        parameters={'massing.wings':[east,west],'massing.split_masses':[{'id':'annex',
            'polygon':[[15,-2],[20,-2],[20,2],[15,2]],'floor_count':1}]}
        original=copy.deepcopy(parameters)
        expected=self.run_details(parameters)
        self.assertEqual(original,parameters)
        parameters['massing.wings'].reverse()
        self.assertEqual(expected,self.run_details(parameters))
        self.assertEqual(7,expected[0]['floor_count'])

    def test_invalid_late_configuration_never_partially_adds(self):
        calls=[]
        for parameters in ({'massing.podium':{'typo':1}},
                           {'massing.wings':[{'id':'east'}]},
                           {'massing.mechanical':{'floor_count':0}},
                           {'massing.podium':True,'massing.penthouse':{'floor_height_m':float('inf')}},
                           {'massing.podium':{'polygon':self.polygon,'footprint_scale':1.2}}):
            with self.subTest(parameters=parameters),self.assertRaises(ValueError):
                add_massing_details(parameters,self.polygon,4,3,'foot','mass',lambda *a,**k:calls.append(a))
        self.assertEqual([],calls)

    def test_disabled_and_duplicate_volume_validation(self):
        result,calls=self.run_details({'massing.podium':{'enabled':False}})
        self.assertEqual([],calls)
        self.assertEqual(0,result['count'])
        wing={'id':'same','polygon':self.polygon}
        with self.assertRaises(ValueError):
            self.run_details({'massing.wings':[wing,wing]})


if __name__=='__main__':
    unittest.main()
