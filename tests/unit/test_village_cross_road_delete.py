import unittest
from copy import deepcopy
from test_intervillage_roads import specimen
from building_creator.application.commands.road_connections import propose,HISTORY
from building_creator.application.commands.village_cross_road import prepare

class VillageCrossRoadPreparation(unittest.TestCase):
    def setUp(self):
        args=specimen();q=propose(*args)
        if q['blocked']:raise AssertionError(q['report'])
        self.env=q['environment'];self.city=args[1];self.cid=q['report']['connection_id'];self.rid=q['report']['road_id']
        self.vid=self.env.data['roads'][args[3]]['owner_id'];self.foreign=self.env.data['roads'][args[5]]['owner_id']

    def test_road_bundle_keeps_original_scene_archive_for_explicit_restoration(self):
        from building_creator.application.commands.village_cross_road_bundle import capture as cross_capture
        from building_creator.application.commands.village import capture,remove,merge
        from building_creator.application.commands.village_exact_recovery import prepare as recover
        from building_creator.application.commands.ground import copy_link_for_village_export
        from building_creator.application.commands.ground_resources import make
        from building_creator.core.vegetation import freeze
        from building_creator.application.commands.village import SOURCE_RECORD
        e=self.env.edited(lambda d:d['villages'][self.vid]['extensions'].update({SOURCE_RECORD:{'environment_extensions':{'old_provider':{'keep':1}}}}))
        gid=next(k for k,g in e.data['grounds'].items() if g.get('owner_id')==self.vid)
        e=e.edited(lambda d:d['vegetation'].__setitem__(gid,freeze(d['vegetation'][gid],{})))
        snapshot=cross_capture(e,self.vid);detached=prepare(e,self.city,self.vid,[self.cid])['environment']
        from building_creator.application.commands.village_cross_road_bundle import validate as validate_bundle
        legacy=deepcopy(snapshot);legacy['version']='1.0.0';legacy.pop('scene_extensions');validate_bundle(legacy,e.building_id,self.vid)
        import json,subprocess,sys
        from pathlib import Path
        oldzip=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.208.zip'
        code="import json,sys;sys.path.insert(0,sys.argv[1]);from building_creator.application.commands.village_cross_road_bundle import validate;v=json.loads(sys.stdin.read());\ntry: validate(v,v['environment_id'],v['owner_id'])\nexcept ValueError: sys.exit(0)\nraise SystemExit(1)"
        check=subprocess.run([sys.executable,'-c',code,str(oldzip)],input=json.dumps(snapshot),capture_output=True,text=True,encoding='utf8');self.assertEqual(0,check.returncode,check.stderr)
        target=e.data['grounds'][gid]['target_ground_id'];mesh=deepcopy(e.data['grounds'][target]['mesh'])
        portable=copy_link_for_village_export(detached,self.vid,gid,mesh,[],make([],{}))
        bundle=capture(portable,self.city,self.vid,{},cross_road_snapshot=snapshot);self.assertEqual('1.8.0',bundle['version'])
        deleted,town,_=remove(e,self.city,self.vid,True,disconnect_cross_roads=True)
        restored=recover(deleted,town,bundle,restore_link=True);self.assertEqual([self.cid],restored['archived_road_ids'])
        self.assertNotIn(self.cid,restored['environment'].data['connections'])
        linked=propose(restored['environment'],town,'','','',restore_id=self.cid)
        self.assertFalse(linked['blocked'],linked['report']);self.assertEqual(e.data['connections'][self.cid],linked['environment'].data['connections'][self.cid]);self.assertEqual(e.data['roads'][self.rid],linked['environment'].data['roads'][self.rid])
        with self.assertRaisesRegex(ValueError,'독립 가져오기'):merge(deleted,town,bundle,[0,0,0])
    def test_explicit_disconnect_reports_evidence_and_retains_other_village(self):
        raw=self.env.dumps();other=deepcopy(self.env.data['villages'][self.foreign]);result=prepare(self.env,self.city,self.vid,[self.cid]);after=result['environment']
        self.assertEqual(raw,self.env.dumps());self.assertEqual(other,after.data['villages'][self.foreign])
        self.assertNotIn(self.cid,after.data['connections']);self.assertNotIn(self.rid,after.data['roads'])
        self.assertIn(self.cid,after.data['extensions'][HISTORY]['retired']);self.assertEqual([self.cid],result['connection_ids'])
        self.assertEqual(self.city.dumps(),result['city'].dumps());self.assertEqual(result['reports'][0]['link_evidence_changes'],result['affected_ground_evidence'])
    def test_missing_duplicate_and_protected_connections_block(self):
        raw=self.env.dumps()
        for ids in ([],[self.cid,self.cid],['rcon_missing']):
            with self.subTest(ids=ids),self.assertRaises(ValueError):prepare(self.env,self.city,self.vid,ids)
        locked=self.env.edited(lambda d:d['connections'][self.cid].update(locked=True));locked_raw=locked.dumps()
        with self.assertRaisesRegex(ValueError,self.cid):prepare(locked,self.city,self.vid,[self.cid])
        self.assertEqual(locked_raw,locked.dumps());self.assertEqual(raw,self.env.dumps())

    def test_village_delete_requires_explicit_road_disconnect(self):
        from building_creator.application.commands.village import remove
        raw=self.env.dumps();other_village=deepcopy(self.env.data['villages'][self.foreign])
        with self.assertRaisesRegex(ValueError,self.cid):remove(self.env,self.city,self.vid,True)
        desired,town,_=remove(self.env,self.city,self.vid,True,disconnect_cross_roads=True)
        self.assertEqual(raw,self.env.dumps());self.assertNotIn(self.vid,desired.data['villages'])
        self.assertEqual(other_village,desired.data['villages'][self.foreign])
        self.assertNotIn(self.cid,desired.data['connections']);self.assertIn(self.cid,desired.data['extensions'][HISTORY]['retired'])
        for rid,road in self.env.data['roads'].items():
            if road['owner_id']==self.foreign:self.assertEqual(road,desired.data['roads'][rid])
        self.assertEqual(self.city.data['placements'],town.data['placements'])

    def test_newer_opaque_connection_is_read_only_and_not_deleted(self):
        from building_creator.application.commands.village import remove
        from building_creator.core.environment import EnvironmentDocument
        data=self.env.to_dict();data['connections'][self.cid]['road_connection_version']='99.0.0'
        future=EnvironmentDocument(data);raw=future.dumps();self.assertTrue(future.read_only)
        with self.assertRaisesRegex(ValueError,'읽기 전용'):remove(future,self.city,self.vid,True,disconnect_cross_roads=True)
        self.assertEqual(raw,future.dumps())

