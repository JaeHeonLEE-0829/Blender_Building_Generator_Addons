import json,subprocess,sys,unittest
from pathlib import Path
from building_creator.generators.countryside import countryside,farmstead
from building_creator.application.commands.cultivation import set_use,DEFAULTS
from building_creator.core.cultivation import KEY,EDIT_FIELDS,record
from building_creator.core.cultivation_use import KEY as HISTORY,history
from building_creator.core.values import digest


class CultivationUseTests(unittest.TestCase):
    def field(self):
        e=countryside();pid=next(k for k,p in e.data['parcels'].items() if record(p));return e,pid

    def test_exact_settings_archive_and_selected_restore_preserve_all_other_authority(self):
        e,pid=self.field();e=e.edited(lambda d:d['parcels'][pid]['extensions'][KEY]['extensions'].update(future={'seed':18446744073709551615,'typed':[True,2,'keep']}));raw=e.dumps();p=e.data['parcels'][pid];v=record(p);general=set_use(e,pid,'TO_GENERAL')
        self.assertIsNone(record(general.data['parcels'][pid]));self.assertEqual(v,history(general.data['parcels'][pid])['records'][digest(v)])
        restored=set_use(general,pid,'RESTORE',history_id=digest(v));self.assertEqual(v,record(restored.data['parcels'][pid]));self.assertEqual(history(general.data['parcels'][pid]),history(restored.data['parcels'][pid]));self.assertEqual(p['point_ids'],restored.data['parcels'][pid]['point_ids'])
        for k in e.data:
            if k not in ('revision','parcels'):self.assertEqual(e.data[k],restored.data[k],k)
        self.assertEqual(raw,e.dumps())
        code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert not d.read_only and d.dumps()==s'
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.283.zip';r=subprocess.run([sys.executable,'-c',code,str(archive)],input=general.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,r.returncode,r.stderr)

    def test_result_is_an_existing_available_parcel_and_occupied_restore_blocks(self):
        from building_creator.core.parcels import available
        from building_creator.core.city import placement,footprint
        from building_creator.application.commands.environment import connect_placement
        e,city,items=farmstead(countryside());pid=next(k for k,p in e.data['parcels'].items() if record(p));saved=record(e.data['parcels'][pid]);general=set_use(e,pid,'TO_GENERAL');p=available(general.data,pid);bp=items[0]['blueprint'];xy=[sum(q[i] for q in p['polygon'])/len(p['polygon']) for i in (0,1)]
        placed=placement(bp.building_id,(*xy,0.));placed.update(owner_id=p['owner_id'],frame_id=p['frame_id'],environment_id=e.building_id);city=city.edited(lambda d:d['placements'].update({placed['placement_id']:placed}))
        occupied,town=connect_placement(general,city,placed['placement_id'],footprint(bp.to_dict()['parameters']),p['ground_id'],margin=2.,parcel_id=pid)
        ref=town.data['placements'][placed['placement_id']]['site_id'];self.assertEqual(pid,occupied.data['sites'][ref]['parcel_id']);before=occupied.dumps()
        with self.assertRaisesRegex(ValueError,'건물 보호 대지'):set_use(occupied,pid,'RESTORE',history_id=digest(saved))
        self.assertEqual(before,occupied.dumps())

    def test_explicit_new_settings_do_not_replace_or_forget_history(self):
        e,pid=self.field();original=record(e.data['parcels'][pid]);general=set_use(e,pid,'TO_GENERAL');settings={k:DEFAULTS[k] for k in EDIT_FIELDS};settings.update(seed=18446744073709551615,crop_height=.9)
        new=set_use(general,pid,'CREATE',settings=settings);self.assertEqual('1.1.0',record(new.data['parcels'][pid])['version']);self.assertEqual(settings['seed'],record(new.data['parcels'][pid])['seed']);self.assertEqual(original,history(new.data['parcels'][pid])['records'][digest(original)])
        with self.assertRaisesRegex(ValueError,'덮어쓰지'):set_use(new,pid,'CREATE',settings=settings)

    def test_unknown_history_locks_invalid_refs_and_silent_removal_are_preserved(self):
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.application.commands.environment import validate_change
        e,pid=self.field();general=set_use(e,pid,'TO_GENERAL');raw=general.dumps()
        for key in ('locked','detached','user_modified','overrides'):
            locked=e.edited(lambda d:d['parcels'][pid].update({key:True}))
            with self.assertRaisesRegex(ValueError,'잠금'):set_use(locked,pid,'TO_GENERAL')
        with self.assertRaisesRegex(ValueError,'명시적으로 선택'):set_use(general,pid,'RESTORE',history_id='missing')
        dropped=general.edited(lambda d:d['parcels'][pid]['extensions'].pop(HISTORY))
        with self.assertRaisesRegex(ValueError,'보관 설정'):validate_change(general,dropped)
        for mutate in (lambda h:h.update(version='99.0.0'),lambda h:h['records'][next(iter(h['records']))].update(seed=123)):
            data=general.to_dict();mutate(data['parcels'][pid]['extensions'][HISTORY]);future=EnvironmentDocument(data);self.assertTrue(future.read_only);self.assertEqual(data,future.to_dict())
        self.assertEqual(raw,general.dumps())

    def test_restored_plan_reuses_ids_and_exact_original_geometry(self):
        from building_creator.generators.environment import EnvironmentGenerator
        e,pid=self.field();v=record(e.data['parcels'][pid]);g=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',));before=g.generate(e);general=set_use(e,pid,'TO_GENERAL');empty=g.generate(general);restored=set_use(general,pid,'RESTORE',history_id=digest(v));after=g.generate(restored)
        self.assertEqual(set(before.by_id),set(after.by_id));self.assertTrue(all(c.hash==after.by_id[c.component_id].hash for c in before.components));self.assertEqual(1,len(set(before.by_id)-set(empty.by_id)));self.assertEqual(0,g.metrics['terrain_generated']);self.assertEqual(0,g.metrics['shared_buildings_compiled'])


if __name__=='__main__':unittest.main()
