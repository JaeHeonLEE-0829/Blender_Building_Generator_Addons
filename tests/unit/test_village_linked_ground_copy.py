from copy import deepcopy
import unittest
import test_ground_modes as ground_tests
from building_creator.application.commands.ground import copy_surface,link_village,copy_link_for_village_export,PORTABLE_LINK_SOURCE
from building_creator.application.commands.ground_resources import make,KEY
from building_creator.application.commands.village import merge,capture
from building_creator.core.environment import EnvironmentDocument


class VillageLinkedGroundCopy(unittest.TestCase):
    def test_deformed_snapshot_anchors_exact_surface_and_applies_later_road_delta(self):
        import subprocess,sys
        from pathlib import Path
        from building_creator.generators.environment import hillside,EnvironmentGenerator
        from building_creator.application.commands.village import group_existing
        from building_creator.core.city import CityDocument
        from building_creator.application.commands.ground_resources import ANCHORED_VERSION
        env=hillside(size=32,road=True);env=env.edited(lambda d:(next(iter(d['grounds'].values())).update(slope=[0,0],amplitude=0),next(iter(d['roads'].values())).update(surface_version=3)))
        env,city,vid=group_existing(env,CityDocument(),'A',pivot=[0,0,0]);env,city,target=copy_surface(env,city,ground_tests.grid(0,.4),[])
        env,city=link_village(env,city,vid,target,'explicit');gid=next(k for k,g in env.data['grounds'].items() if g.get('owner_id')==vid)
        from building_creator.core.vegetation import freeze
        row=[-15,15,.41,1,0,0,'plant_anchor']
        env=env.edited(lambda d:d['vegetation'].__setitem__(gid,freeze(d['vegetation'][gid],{'TREE':[row]})))
        mesh=ground_tests.grid(0,.4);copy=copy_link_for_village_export(env,vid,gid,mesh,[],make([],{}))
        self.assertEqual(ANCHORED_VERSION,copy.data['grounds'][gid]['extensions'][KEY]['version'])
        def vertices(doc):return next(x.payload['geometry']['vertices'] for x in EnvironmentGenerator().generate(doc).components if x.geometry_value('ground_id')==gid and x.geometry_value('kind')=='ENV_MESH')
        self.assertEqual(mesh['vertices'],vertices(copy));reloaded=EnvironmentDocument.loads(copy.dumps());self.assertEqual(mesh['vertices'],vertices(reloaded))
        entries=EnvironmentGenerator().generate(copy).components;plants=[v for e in entries if e.component['semantic'].startswith('scatter:'+gid+':') for values in e.geometry_value('groups').values() for v in values]
        self.assertEqual([row],plants)
        from building_creator.application.commands.village import capture,merge
        bundle=capture(copy,city,vid,{})
        imported,town,_,new_vid=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0])
        new_gid=next(k for k,g in imported.data['grounds'].items() if g.get('owner_id')==new_vid)
        imported_plan=EnvironmentGenerator().generate(imported)
        self.assertEqual(mesh['vertices'],next(e.payload['geometry']['vertices'] for e in imported_plan.components if e.geometry_value('ground_id')==new_gid and e.geometry_value('kind')=='ENV_MESH'))
        imported_rows=[v for e in imported_plan.components if e.component['semantic'].startswith('scatter:'+new_gid+':') for values in e.geometry_value('groups').values() for v in values]
        self.assertEqual([row],imported_rows)
        rid=next(k for k,r in copy.data['roads'].items() if r.get('owner_id')==vid)
        changed=copy.edited(lambda d:d['roads'][rid].update(blend=5.0));self.assertNotEqual(vertices(copy),vertices(changed))
        oldzip=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.207.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;d=EnvironmentDocument.loads(sys.stdin.read());assert d.read_only"
        result=subprocess.run([sys.executable,'-c',code,str(oldzip)],input=copy.dumps(),text=True,capture_output=True,encoding='utf8')
        self.assertEqual(0,result.returncode,result.stderr)

    def test_exact_recovery_of_applied_ground_requires_unchanged_target_and_layer(self):
        from building_creator.application.commands.ground import apply_village
        from building_creator.application.commands.village import remove
        from building_creator.application.commands.village_exact_recovery import prepare
        from building_creator.core.values import digest
        f=ground_tests.GroundModesTests();f.setUp();env,city,target=copy_surface(f.env,f.city,ground_tests.grid(100,-2),[])
        env,city,bps,vid=merge(env,city,f.preset,[100,0,0],validate=False)
        env,city=apply_village(env,city,vid,target)
        gid=next(k for k,g in env.data['grounds'].items() if g.get('owner_id')==vid)
        portable=copy_link_for_village_export(env,vid,gid,ground_tests.grid(0),[],make([],{}))
        bundle=capture(portable,city,vid,bps);empty,town,_=remove(env,city,vid,remove_terrain=True)
        before=(empty.dumps(),town.dumps());restored=prepare(empty,town,bundle,restore_link=True)['environment']
        self.assertEqual(before,(empty.dumps(),town.dumps()))
        self.assertEqual(env.data['grounds'][gid],restored.data['grounds'][gid])
        self.assertEqual(env.data['grounds'][target],restored.data['grounds'][target])
        self.assertEqual('APPLY_TERRAIN',restored.data['villages'][vid]['ground_mode'])
        locked=empty.edited(lambda d:d['grounds'][target].update(locked=True))
        with self.assertRaises(ValueError):prepare(locked,town,bundle,restore_link=True)
        altered=deepcopy(bundle);meta=altered['payload']['environment']['grounds'][gid]['extensions'][PORTABLE_LINK_SOURCE]
        meta['application']['blend']+=1;altered['sha256']=digest(altered['payload'])
        with self.assertRaises(ValueError):prepare(empty,town,altered,restore_link=True)

    def test_exact_recovery_can_explicitly_restore_original_link(self):
        from building_creator.application.commands.village import remove
        from building_creator.application.commands.village_exact_recovery import prepare
        f=ground_tests.GroundModesTests();f.setUp();env,city,target=copy_surface(f.env,f.city,ground_tests.grid(100),[])
        env,city,blueprints,vid=merge(env,city,f.preset,[100,0,0],validate=False);env,city=link_village(env,city,vid,target,'explicit')
        gid=next(k for k,g in env.data['grounds'].items() if g.get('owner_id')==vid);original=deepcopy(env.data['grounds'][gid])
        copied=copy_link_for_village_export(env,vid,gid,ground_tests.grid(0),[],make([],{}));bundle=capture(copied,city,vid,blueprints)
        empty,town,_=remove(env,city,vid,remove_terrain=True);before=(empty.dumps(),town.dumps())
        q=prepare(empty,town,bundle,restore_link=True);self.assertEqual(before,(empty.dumps(),town.dumps()));self.assertEqual(original,q['environment'].data['grounds'][gid]);self.assertEqual(target,q['environment'].data['grounds'][gid]['target_ground_id']);self.assertEqual(gid,q['restored_ground_id'])
        missing=empty.edited(lambda d:d['grounds'].pop(target))
        with self.assertRaisesRegex(ValueError,'대상'):prepare(missing,town,bundle,restore_link=True)

    def test_explicit_snapshot_retains_source_and_produces_portable_mesh(self):
        f=ground_tests.GroundModesTests();f.setUp();env,city,target=copy_surface(f.env,f.city,ground_tests.grid(100),[])
        env,city,blueprints,vid=merge(env,city,f.preset,[100,0,0],validate=False)
        env,city=link_village(env,city,vid,target,'explicit');source=next(k for k,g in env.data['grounds'].items() if g.get('owner_id')==vid)
        original=env.dumps();base=deepcopy(env.data['grounds'][source]);mesh=ground_tests.grid(0)
        copy=copy_link_for_village_export(env,vid,source,mesh,[],make([],{}))
        self.assertEqual(original,env.dumps());self.assertEqual('MESH',copy.data['grounds'][source]['kind']);self.assertEqual('SELF',copy.data['villages'][vid]['ground_mode'])
        self.assertEqual(base,copy.data['grounds'][source]['extensions'][PORTABLE_LINK_SOURCE]['alias_before_copy']);self.assertIn(KEY,copy.data['grounds'][source]['extensions'])
        preset=capture(copy,city,vid,blueprints);self.assertEqual('1.5.0',preset['version']);saved=EnvironmentDocument(preset['payload']['environment']);self.assertFalse(saved.read_only)
        from building_creator.core.city import CityDocument
        from building_creator.application.commands.village import remove
        from building_creator.application.commands.village_exact_recovery import prepare
        isolated,town,designs,owner=merge(EnvironmentDocument(),CityDocument(),preset,[0,0,0])
        isolated_bundle=capture(isolated,town,owner,designs);empty,empty_city,_=remove(isolated,town,owner,remove_terrain=True)
        raw=(empty.dumps(),empty_city.dumps());recovered=prepare(empty,empty_city,isolated_bundle)
        self.assertEqual(raw,(empty.dumps(),empty_city.dumps()));self.assertEqual(isolated.data['grounds'],recovered['environment'].data['grounds'])
        bad=deepcopy(isolated_bundle);ground=next(iter(bad['payload']['environment']['grounds'].values()));ground['extensions'].pop(KEY)
        from building_creator.core.values import digest
        bad['sha256']=digest(bad['payload'])
        with self.assertRaisesRegex(ValueError,'자원'):prepare(empty,empty_city,bad)
        with self.assertRaises(ValueError):copy_link_for_village_export(env,vid,'missing',mesh,[],make([],{}))
        locked=env.edited(lambda d:d['grounds'][source].update(locked=True))
        with self.assertRaises(ValueError):copy_link_for_village_export(locked,vid,source,mesh,[],make([],{}))

