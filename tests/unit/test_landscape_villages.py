import unittest
from copy import deepcopy
from building_creator.application.commands.village import group_existing,capture,merge,transform,CATEGORIES
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.vegetation import KEY,rows
from building_creator.generators.districts import green,commercial,industrial,industrial_buildings
from building_creator.generators.countryside import countryside
from building_creator.generators.environment import EnvironmentGenerator


class LandscapeVillagesTests(unittest.TestCase):
    def city(self):return CityDocument().edited(lambda d:d.update(version='1.2.0'))

    def test_explicit_adoption_keeps_fractional_frame_local_geometry_IDs_and_opaque_data(self):
        for factory,kind in ((green,'GREEN'),(countryside,'COUNTRYSIDE'),(commercial,'COMMERCIAL')):
            e=factory();c=self.city();fid=next(iter(e.data['frames']));e=e.edited(lambda d:d['frames'][fid].update(origin=[17.25,-21.5,3.75],yaw=.27));raw=e.dumps()
            with self.assertRaisesRegex(ValueError,'게이트'):group_existing(e,c,'blocked')
            a,b,vid=group_existing(e,c,'landscape',_development_regions=(kind,));self.assertEqual([fid],list(a.data['frames']));self.assertEqual({**e.data['frames'][fid],'owner_id':vid},a.data['frames'][fid]);self.assertEqual(raw,e.dumps())
            for category in CATEGORIES:
                self.assertEqual({key:{**value,'owner_id':vid} for key,value in e.data[category].items()},a.data[category])
            self.assertEqual(e.data['sites'],a.data['sites']);self.assertEqual(c.data['placements'],b.data['placements'])
            with self.assertRaisesRegex(ValueError,'피벗'):group_existing(e,c,'blocked',[0,0,0],_development_regions=(kind,))
            gid=next(iter(e.data['grounds']));locked=e.edited(lambda d:d['grounds'][gid].update(locked=True))
            with self.assertRaises(ValueError):group_existing(locked,c,'blocked',_development_regions=(kind,))
        from building_creator.generators.sea import sea
        ocean=sea();grouped,_,vid=group_existing(ocean,self.city(),'sea',_development_regions=('SEA',))
        for cid,v in ocean.data['coasts'].items():self.assertEqual({**v,'owner_id':vid},grouped.data['coasts'][cid])

    def test_current_crop_and_grove_capture_independent_import_and_frame_move_keep_local_variation(self):
        for factory,kind in ((green,'GREEN'),(countryside,'COUNTRYSIDE')):
            e,c,vid=group_existing(factory(),self.city(),'source',_development_regions=(kind,));source=e.dumps();preset=capture(e,c,vid,{})
            a,b,_,va=merge(EnvironmentDocument(),CityDocument(),preset,[200.25,0,2.]);both,town,_,vb=merge(a,b,preset,[400.5,0,4.],yaw=.23)
            self.assertNotEqual(va,vb);self.assertEqual(2,len(both.data['villages']));gid=next(iter(e.data['vegetation']));expected=e.data['vegetation'][gid]['frozen_points']
            for settings in both.data['vegetation'].values():self.assertEqual(expected,settings['frozen_points']);self.assertEqual(e.data['vegetation'][gid]['extensions'],settings['extensions'])
            planner=EnvironmentGenerator(_development_regions=(kind,));old=planner.generate(both);moved=transform(both,va,[210.75,5.5,3.25],.17);plan=planner.generate(moved);self.assertEqual(0,planner.metrics['terrain_generated']);self.assertEqual(0,planner.metrics['scatter_generated']);self.assertEqual(0,planner.metrics['shared_buildings_compiled']);self.assertEqual(set(old.by_id),set(plan.by_id));self.assertEqual(source,e.dumps())

    def test_industrial_frame_adoption_and_bundle_keep_fence_yard_power_and_design_authority(self):
        e,c,items=industrial_buildings(industrial(origin=(17.25,-21.5,2.25)));raw=e.dumps();a,b,vid=group_existing(e,c,'industrial',_development_regions=('INDUSTRIAL',));self.assertEqual(raw,e.dumps());self.assertEqual(set(e.data['fences']),set(a.data['fences']));self.assertEqual(e.data['utility_spans'].keys(),a.data['utility_spans'].keys())
        for sid,span in a.data['utility_spans'].items():
            old=deepcopy(e.data['utility_spans'][sid])
            for endpoint in old['endpoint_binding']:endpoint['owner_id']=vid
            self.assertEqual(old,span)
        preset=capture(a,b,vid,{x['blueprint'].building_id:x['blueprint'] for x in items},include_connections=True);d,t,designs,new=merge(EnvironmentDocument(),CityDocument(),preset,[300.25,20.5,2.25]);self.assertEqual(2,len(designs));self.assertEqual(2,len(t.data['placements']));self.assertTrue(all(p['site_id'] in d.data['sites'] and p['owner_id']==new for p in t.data['placements'].values()));self.assertEqual(2,len(d.data['fences']));self.assertEqual(3,len(d.data['utility_spans']))
