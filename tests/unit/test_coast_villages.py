from copy import deepcopy
from pathlib import Path
import importlib.util
import unittest
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.generators.sea import sea
from building_creator.generators.districts import green
from building_creator.generators.countryside import countryside
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.application.commands.village import group_existing,capture,merge,transform,remove
from building_creator.application.commands.environment import validate_change
from building_creator.application.commands.coasts import edit


class CoastVillageTests(unittest.TestCase):
    def test_sea_merge_preserves_newer_fence_schema(self):
        from building_creator.application.commands.village_coasts import mixed_version
        for current, expected in [('1.39.0', '1.41.0'), ('1.49.0', '1.49.0')]:
            data = {'version': current, 'coasts': {'coast': {}}, 'regions': {'residential': {'kind': 'RESIDENTIAL'}}}
            mixed_version(data)
            self.assertEqual(expected, data['version'])

    def grouped(self,doc,kind):
        city=CityDocument().edited(lambda d:d.update(version='1.2.0'))
        return group_existing(doc,city,kind)

    def test_legacy_sea_explicit_frame_adoption_keeps_geometry_points_and_unknown_data(self):
        e=sea();fid=next(iter(e.data['frames']));cid=next(iter(e.data['coasts']))
        def setup(d):
            d['frames'][fid].update(origin=[17.25,-21.5,3.75],yaw=.27)
            d['coasts'][cid]['extensions']={'user':{'values':[1,False,'keep']}}
        e=e.edited(setup);raw=e.dumps();self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps());self.assertEqual('1.39.0',e.data['version'])
        a,b,v=self.grouped(e,'SEA');validate_change(e,a);self.assertEqual(raw,e.dumps());self.assertEqual('1.39.0',a.data['version'])
        self.assertEqual({**e.data['coasts'][cid],'owner_id':v},a.data['coasts'][cid]);self.assertEqual({**e.data['frames'][fid],'owner_id':v},a.data['frames'][fid])
        with self.assertRaisesRegex(ValueError,'게이트'):group_existing(e,b,'blocked',_development_regions=frozenset())
        with self.assertRaisesRegex(ValueError,'피벗'):group_existing(e,b,'blocked',[0,0,0])

    def test_two_independent_coasts_mixed_crop_groves_and_frame_reuse(self):
        sea_env,sea_city,sv=self.grouped(sea(),'SEA');source=sea_env.dumps();preset=capture(sea_env,sea_city,sv,{})
        green_env,green_city,gv=self.grouped(green(),'GREEN');original=deepcopy(green_env.data)
        a,c,_,va=merge(green_env,green_city,preset,[200.25,0,2.25]);both,c,_,vb=merge(a,c,preset,[400.5,0,4.5],yaw=.17)
        country,cc,cv=self.grouped(countryside(),'COUNTRYSIDE');both,c,_,_=merge(both,c,capture(country,cc,cv,{}),[600.75,0,3.25])
        self.assertEqual('1.41.0',both.data['version']);self.assertFalse(both.read_only);self.assertEqual(source,sea_env.dumps())
        for category in ('grounds','regions','roads','facilities','vegetation'):
            for key,value in original[category].items():self.assertEqual(value,both.data[category][key])
        coasts=list(both.data['coasts'].items());self.assertEqual(2,len(coasts));self.assertNotEqual(coasts[0][0],coasts[1][0]);self.assertTrue(set(coasts[0][1]['point_ids']).isdisjoint(coasts[1][1]['point_ids']))
        source_coast=next(iter(sea_env.data['coasts'].values()))
        for _,value in coasts:
            self.assertEqual({k:v for k,v in source_coast.items() if k not in ('owner_id','frame_id','ground_id','region_id','point_ids')},{k:v for k,v in value.items() if k not in ('owner_id','frame_id','ground_id','region_id','point_ids')})
        planner=EnvironmentGenerator(_development_regions=('SEA','GREEN','COUNTRYSIDE'));old=planner.generate(both)
        moved=transform(both,va,[210.75,5.5,3.25],.27);validate_change(both,moved);new=planner.generate(moved)
        for k in ('terrain_generated','scatter_generated','shared_buildings_compiled'):self.assertEqual(0,planner.metrics[k],k)
        self.assertEqual(set(old.by_id),set(new.by_id));self.assertEqual(both.data['coasts'],moved.data['coasts'])
        first=next(cid for cid,v in both.data['coasts'].items() if v['owner_id']==va);second=next(cid for cid,v in both.data['coasts'].items() if v['owner_id']==vb)
        changed=edit(both,first,wave_speed=1.7);self.assertEqual(both.data['coasts'][second],changed.data['coasts'][second]);self.assertEqual(both.data['vegetation'],changed.data['vegetation'])
        portable=capture(both,c,va,{});self.assertEqual(1,len(portable['payload']['environment']['coasts']));self.assertNotIn('coasts',portable['payload']['environment']['villages'][va].get('extensions',{}).get('org.buildingcreator.village.source_documents',{}).get('environment_extras',{}))
        retired,_,_=remove(both,c,va,remove_terrain=False);validate_change(both,retired)
        self.assertEqual(both.data['coasts'][second],retired.data['coasts'][second])

    def test_opaque_reference_protection_and_collision_never_mutate_source(self):
        e,c,v=self.grouped(sea(),'SEA');cid=next(iter(e.data['coasts']));raw=e.dumps()
        for field in ('locked','detached','user_modified'):
            protected=e.edited(lambda d:d['coasts'][cid].update({field:True}))
            with self.assertRaises(ValueError):transform(protected,v,[1.25,0,0],0)
        opaque=e.edited(lambda d:d['coasts'][cid]['extensions'].update({'future_reference':cid}));preset=capture(opaque,c,v,{})
        with self.assertRaisesRegex(ValueError,'미지 데이터'):merge(EnvironmentDocument(),CityDocument(),preset,[200,0,0])
        clean=capture(e,c,v,{});first,city,_,_=merge(EnvironmentDocument(),CityDocument(),clean,[0,0,0])
        with self.assertRaisesRegex(ValueError,'겹칩니다'):merge(first,city,clean,[.125,0,0])
        self.assertEqual(raw,e.dumps())

    def test_mixed_schema_is_explicit_and_legacy_reader_retains_unknown_version(self):
        e,c,v=self.grouped(sea(),'SEA');g,gc,gv=self.grouped(green(),'GREEN');mixed,_,_,_=merge(g,gc,capture(e,c,v,{}),[200,0,0]);raw=mixed.dumps()
        module_path=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle\installed-before-0273/core/environment.py')
        spec=importlib.util.spec_from_file_location('legacy_environment_before_mixed',module_path);legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
        old=legacy.EnvironmentDocument(mixed.to_dict());self.assertTrue(old.read_only);self.assertEqual(raw,old.dumps());self.assertFalse(EnvironmentDocument.loads(raw).read_only)
        with self.assertRaisesRegex(ValueError,'최종 게이트'):EnvironmentGenerator(_development_regions=frozenset()).generate(mixed)
        self.assertTrue(EnvironmentGenerator().generate(mixed).components)
