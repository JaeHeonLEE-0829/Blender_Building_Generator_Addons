import unittest
from building_creator.generators.countryside import countryside,farmstead
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.cultivation import KEY,record


class CountrysideDevelopmentTests(unittest.TestCase):
    def test_real_fields_dikes_rows_drainage_farm_and_existing_site_authority(self):
        env,city,items=farmstead(countryside());raw=env.dumps();d=env.data
        self.assertEqual(4,sum(record(p) is not None for p in d['parcels'].values()))
        self.assertEqual(2,len(d['water_edges']));self.assertEqual(18,len(next(iter(d['vegetation'].values()))['frozen_points']['TREE']))
        self.assertEqual(1,len(items));placement=next(iter(city.data['placements'].values()));site=d['sites'][placement['site_id']]
        self.assertIn(site['parcel_id'],d['parcels']);self.assertIsNone(record(d['parcels'][site['parcel_id']]))
        with self.assertRaisesRegex(ValueError,'최종 게이트'):EnvironmentGenerator().generate(env)
        plan=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',)).generate(env)
        fields=[e for e in plan.components if e.geometry_value('cultivation')]
        self.assertEqual(4,len(fields));self.assertTrue(all(e.geometry_value('crop_count')>200 and e.geometry_value('rows')>10 for e in fields))
        self.assertEqual(raw,env.dumps());self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        from pathlib import Path
        import subprocess,sys
        code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s'
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.266.zip'
        result=subprocess.run([sys.executable,'-c',code,str(old)],input=raw,text=True,encoding='utf8',capture_output=True);self.assertEqual(0,result.returncode,result.stderr)

    def test_same_input_ignores_new_ids_and_expression_changes_uncomposited_geometry(self):
        from building_creator.generators.cultivation import geometry
        a,b=countryside(seed=9),countryside(seed=9)
        fa=sorted((p for p in a.data['parcels'].values() if record(p)),key=lambda p:p['name']);fb=sorted((p for p in b.data['parcels'].values() if record(p)),key=lambda p:p['name'])
        self.assertNotEqual(a.building_id,b.building_id)
        self.assertEqual([geometry(p,'ANIME') for p in fa],[geometry(p,'ANIME') for p in fb])
        self.assertNotEqual(geometry(fa[0],'ANIME')['faces'],geometry(fa[0],'REALISTIC')['faces'])

    def test_support_occupancy_unknown_version_and_locked_data_are_protected(self):
        from building_creator.core.parcels import available
        from building_creator.application.commands.environment import validate_change
        env=countryside();pid=next(k for k,p in env.data['parcels'].items() if record(p));gid=next(iter(env.data['grounds']))
        with self.assertRaisesRegex(ValueError,'경작 중'):available(env.data,pid)
        from building_creator.core.vegetation import PlacementProtection
        parcel=env.data['parcels'][pid];xy=[sum(p[k] for p in parcel['polygon'])/4 for k in (0,1)]
        self.assertIn('경작 필지',PlacementProtection(env.data,gid).reason(*xy,.5))
        with self.assertRaisesRegex(ValueError,'평면 지지'):env.edited(lambda d:d['grounds'][gid]['origin'].__setitem__(2,.1))
        with self.assertRaisesRegex(ValueError,'사각형'):env.edited(lambda d:d['parcels'][pid]['polygon'][0].__setitem__(0,d['parcels'][pid]['polygon'][0][0]+.3))
        future=env.to_dict();future['parcels'][pid]['extensions'][KEY]['version']='99.0.0';future=EnvironmentDocument(future);self.assertTrue(future.read_only)
        locked=env.edited(lambda d:d['parcels'][pid]['extensions'][KEY].update(locked=True))
        desired=locked.edited(lambda d:d['parcels'][pid].update(name='different'))
        with self.assertRaisesRegex(ValueError,'잠금'):validate_change(locked,desired)


if __name__=='__main__':unittest.main()
