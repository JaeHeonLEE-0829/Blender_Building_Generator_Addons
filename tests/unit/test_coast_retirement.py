from copy import deepcopy
import unittest
from building_creator.generators.sea import sea
from building_creator.generators.districts import green
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.coast_retirement import KEY,known,snapshot,authorized
from building_creator.core.values import digest
from building_creator.application.commands.village import group_existing,capture,merge,remove
from building_creator.application.commands.environment import validate_change


class CoastRetirementTests(unittest.TestCase):
    def fixture(self):
        c=CityDocument().edited(lambda d:d.update(version='1.2.0'));e,c,v=group_existing(sea(size=64),c,'Coast A',_development_regions=('SEA',));cid=next(iter(e.data['coasts']))
        def metadata(d):
            d['coasts'][cid]['extensions']['future']={'source_id':cid,'values':[False,3.125]}
            d['villages'][v]['extensions']['future_village']={'keep':['name',None]}
        return e.edited(metadata),c,v,cid

    def test_explicit_modes_retain_every_original_record_and_other_village(self):
        e,c,v,cid=self.fixture();raw=e.dumps()
        for remove_terrain in (False,True):
            a,b,removed=remove(e,c,v,remove_terrain=remove_terrain);validate_change(e,a);self.assertFalse(removed);self.assertEqual(c.data['placements'],b.data['placements']);self.assertNotIn(v,a.data['villages']);self.assertTrue(known(a.data['extensions'][KEY]))
            mode='REMOVE_TERRAIN' if remove_terrain else 'RETAIN_SURFACE';record=snapshot(e.data,v,mode);self.assertEqual(record,a.data['extensions'][KEY]['records'][digest(record)]);self.assertTrue(authorized(e.data,a.data,v,mode));self.assertEqual(a.dumps(),EnvironmentDocument.loads(a.dumps()).dumps())
            if not remove_terrain:
                self.assertEqual({**e.data['coasts'][cid],'owner_id':e.building_id},a.data['coasts'][cid]);self.assertEqual(e.data['frames'][record['frame_id']]['origin'],a.data['frames'][record['frame_id']]['origin'])
                self.assertEqual({**record['regions'][e.data['coasts'][cid]['region_id']],'owner_id':e.building_id},a.data['regions'][e.data['coasts'][cid]['region_id']])
            else:self.assertFalse(a.data['coasts']);self.assertFalse(a.data['grounds']);self.assertFalse(a.data['regions'])
        self.assertEqual(raw,e.dumps())
        g,gc,gv=group_existing(green(),CityDocument().edited(lambda d:d.update(version='1.2.0')),'Green',_development_regions=('GREEN',));clean,cc,cv=group_existing(sea(size=64),CityDocument().edited(lambda d:d.update(version='1.2.0')),'Sea',_development_regions=('SEA',));both,city,_,sv=merge(g,gc,capture(clean,cc,cv,{}),[200.25,0,2.25])
        for flag in (False,True):
            out,_,_=remove(both,city,sv,remove_terrain=flag);validate_change(both,out)
            for category in ('grounds','regions','roads','facilities','vegetation'):
                for k,value in g.data[category].items():self.assertEqual(value,out.data[category][k])

    def test_locks_direct_edits_bad_history_and_unproved_removal_are_blocked(self):
        e,c,v,cid=self.fixture();coast=e.data['coasts'][cid];raw=e.dumps()
        for category,key in (('coasts',cid),('grounds',coast['ground_id']),('regions',coast['region_id']),('frames',coast['frame_id'])):
            for flag in ('locked','detached','user_modified'):
                p=e.edited(lambda d:d[category][key].update({flag:True}))
                with self.assertRaises(ValueError):remove(p,c,v,remove_terrain=True)
        future=e.edited(lambda d:d['extensions'].update({KEY:{'version':'99.0.0','records':{},'future':[1,False]}}))
        with self.assertRaisesRegex(ValueError,'기존 해안 보존'):remove(future,c,v,remove_terrain=True)
        a,_,_=remove(e,c,v,remove_terrain=True);broken=a.to_dict();broken['extensions'][KEY]['records'].clear();invalid=EnvironmentDocument(broken)
        with self.assertRaises(ValueError):validate_change(e,invalid)
        retained,_,_=remove(e,c,v,remove_terrain=False);broken=retained.to_dict();broken['coasts'][cid]['level']+=.125
        with self.assertRaises(ValueError):validate_change(e,EnvironmentDocument(broken))
        self.assertEqual(raw,e.dumps())

    def test_distinct_village_generation_settings_are_never_silently_replaced(self):
        e,c,v,cid=self.fixture()
        for key,value in [('expression','REALISTIC'),('seed',43),('resource_version',5)]:
            different=e.edited(lambda d:d['villages'][v].update({key:value}));raw=different.dumps()
            with self.assertRaisesRegex(ValueError,key):remove(different,c,v,remove_terrain=False)
            removed,_,_=remove(different,c,v,remove_terrain=True);validate_change(different,removed);self.assertEqual(raw,different.dumps())
