import unittest,math
from building_creator.assets.utility_poles import PROFILES,terminals,CHANNELS
from building_creator.assets.living import resolve
from building_creator.generators.living import geometry
from building_creator.core.values import digest

class UtilityPoleTests(unittest.TestCase):
    def test_exposed_terminal_revision_legacy_exact_geometry_and_explicit_upgrade(self):
        from pathlib import Path
        import zipfile
        from building_creator.core.values import stable_id
        from building_creator.core.utility_connections import endpoint
        archive=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/utility-poles-f0-before-wire-core/building_creator-0.8.35.zip'
        with zipfile.ZipFile(archive) as z:source=z.read('building_creator/generators/utility_poles.py').decode('utf8')
        scope={'__name__':'legacy_pole_mesh'};exec(compile(source,str(archive),'exec'),scope)
        for kind,p in PROFILES.items():
            binding=resolve(kind,{'asset_id':stable_id('ast','living-prop-v1',kind),'asset_version':'1.0.0','binding_mode':'EXACT'})['binding'];old=geometry(kind,binding);expected=scope['geometry'](kind);self.assertEqual({k:v for k,v in expected.items() if k!='kind'},{k:old[k] for k in expected if k!='kind'});new=geometry(kind);self.assertEqual('1.0.2',new['living_asset']['binding']['asset_version'])
            # Concrete shaft is the first capped24-sided part. Its top meets
            # the crossarm bottom and sits below the middle terminal.
            shaft_top=max(v[2] for v in new['vertices'][:48]);self.assertAlmostEqual(p['power_z']-.53,shaft_top);self.assertLess(shaft_top,p['power_z']-.4)
        from test_utility_connections import fixture
        e,c,ids=fixture();d=e.to_dict();kind=d['facilities'][ids[0]]['asset_kind'];d['facilities'][ids[0]]['asset_binding']=resolve(kind,{'asset_id':stable_id('ast','living-prop-v1',kind),'asset_version':'1.0.0','binding_mode':'EXACT'})['binding']
        with self.assertRaisesRegex(ValueError,'명시적'):endpoint(d,ids[0])
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.application.commands.facilities import propose
        old_doc=EnvironmentDocument(d);v=old_doc.data['facilities'][ids[0]];q=propose(old_doc,c,v['region_id'],'MOVE',facility_id=ids[0],surface_binding=v['surface_binding'],surface_triangles=v['support'],upgrade_asset=True);self.assertFalse(q['blocked'],q['report']);self.assertEqual(ids[0],q['report']['after']['facility_id']);endpoint(q['environment'].data,ids[0])
    def test_exact_country_assets_four_distinct_channel_ports_and_fixed_envelope(self):
        ids=[]
        for kind,p in PROFILES.items():
            a=resolve(kind);ids.append(a['binding']['asset_id']);self.assertEqual('EXACT',a['binding']['binding_mode']);self.assertEqual(p['dimensions'],a['size_range']['min']);self.assertEqual(p['dimensions'],a['size_range']['max']);self.assertEqual(4,len(a['ports']));self.assertEqual(4,len({x['port_id'] for x in a['ports']}));self.assertEqual(list(CHANNELS),[x['channel'] for x in a['utility_pole']['terminals']]);self.assertEqual([x['port_id'] for x in a['ports']],[x['port_id'] for x in a['utility_pole']['terminals']]);self.assertEqual(['UTILITY.POWER']*3+['UTILITY.TELECOM'],[x['type'] for x in a['ports']]);self.assertEqual([x['position'] for x in terminals(kind,clear_axis=True)],[x['transform']['position'] for x in a['ports']]);self.assertTrue(a['anchors']);self.assertTrue(a['clearance'])
        self.assertEqual(2,len(set(ids)))

    def test_actual_geometry_bounded_deterministic_and_terminal_caps_present(self):
        shapes=[]
        for kind,p in PROFILES.items():
            g=geometry(kind);shapes.append(digest(g));self.assertEqual(digest(g),digest(geometry(kind)));self.assertGreater(len(g['faces']),500);self.assertEqual(len(g['faces']),len(g['face_materials']));w,d,h=p['dimensions']
            for x,y,z in g['vertices']:self.assertTrue(all(math.isfinite(v) for v in (x,y,z)));self.assertTrue(-w/2-1e-9<=x<=w/2+1e-9 and -d/2-1e-9<=y<=d/2+1e-9 and -1e-9<=z<=h+1e-9)
            for terminal in terminals(kind,clear_axis=True):
                point=terminal['position'];self.assertTrue(any(all(abs(sum(g['vertices'][i][k] for i in face)/len(face)-point[k])<1e-8 for k in range(3)) for face in g['faces']),'No actual modeled terminal cap at '+str(point))
        self.assertNotEqual(*shapes)

    def test_101_exact_geometry_binding_unchanged_after_explicit_axis_revision(self):
        from pathlib import Path
        import subprocess,sys,json,tempfile,zipfile
        archive=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/utility-b51-before-clear-axis/building_creator-0.8.35.zip'
        script="import sys,json;sys.path.insert(0,sys.argv[1]);from building_creator.assets.living import resolve;from building_creator.generators.living import geometry;from building_creator.core.values import digest;print(json.dumps({k:{'binding':resolve(k)['binding'],'geometry':digest(geometry(k))} for k in ('POLE_KR','POLE_JP')}))"
        with tempfile.TemporaryDirectory(prefix='bc-pole-legacy-reader-') as directory:
            with zipfile.ZipFile(archive) as z:z.extractall(directory)
            old=subprocess.run([sys.executable,'-c',script,directory],capture_output=True,text=True)
        self.assertEqual(0,old.returncode,old.stderr)
        for kind,record in json.loads(old.stdout).items():
            self.assertEqual(record['binding'],resolve(kind,record['binding'])['binding']);self.assertEqual(record['geometry'],digest(geometry(kind,record['binding'])));self.assertNotEqual(record['binding'],resolve(kind)['binding']);self.assertNotEqual(record['geometry'],digest(geometry(kind)))

    def test_poles_use_existing_environment_facility_authority(self):
        from test_road_signs import fixture
        from building_creator.application.commands.facilities import propose
        from building_creator.core.facility_surface import bind
        from building_creator.generators.environment import road_mesh,EnvironmentGenerator
        e,c,r,roads,_,_=fixture();road=e.data['roads'][roads[0]];b=bind(e.data,e.data['regions'][r],roads[0],road['segment_ids'][0],side='RIGHT',station=35,inset=2,facing='OPPOSITE');g=road_mesh(road);triangles=[[g['vertices'][i] for i in f] for f,mi in zip(g['faces'],g['face_materials']) if g['materials'][mi]=='sidewalk'];old=EnvironmentGenerator().generate(e)
        for kind in PROFILES:
            q=propose(e,c,r,'CREATE',kind=kind,surface_binding=b,surface_triangles=triangles);self.assertFalse(q['blocked'],q['report']['reasons']);v=q['report']['after'];self.assertEqual(kind,q['environment'].data['facilities'][v['facility_id']]['asset_kind']);new=EnvironmentGenerator().generate(q['environment']);self.assertEqual(len(old.components)+1,len(new.components))
            for cid,entry in old.by_id.items():self.assertEqual(entry.payload['geometry'],new.by_id[cid].payload['geometry'])
            self.assertEqual(c.dumps(),q['city'].dumps())
