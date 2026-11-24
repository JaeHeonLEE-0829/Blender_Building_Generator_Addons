from copy import deepcopy
import unittest,math,runpy
from pathlib import Path
from building_creator.assets.road_signs import defaults,PROFILES
from building_creator.assets.living import resolve as asset
from building_creator.core.facility_surface import bind
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.road_signs import validate
from building_creator.core.values import digest
from building_creator.application.commands.facilities import propose
from building_creator.generators.living import geometry
from building_creator.generators.environment import road_mesh,EnvironmentGenerator

def fixture():
    make=runpy.run_path(str(Path(__file__).with_name('test_crossing_coedit.py')))['connected_crossings']
    e,c,roads,js,cs=make();return e,c,next(iter(e.data['regions'])),roads,js,cs

def create(e,c,region,roads,js,cs,kind='SIGN_STOP',station=None,**changes):
    sign={**defaults(),'junction_id':js[0],'crossing_id':cs[0],'exit_road_id':roads[0],**changes};side='RIGHT' if sign['rule']=='KR' else 'LEFT';facing='OPPOSITE'
    if sign['travel']=='REVERSE':side='LEFT' if side=='RIGHT' else 'RIGHT';facing='ALONG'
    road=e.data['roads'][roads[0]];b=bind(e.data,e.data['regions'][region],roads[0],road['segment_ids'][0],side=side,station=(35 if sign['travel']=='FORWARD' else 69) if station is None else station,inset=2,facing=facing);g=road_mesh(road);triangles=[[g['vertices'][i] for i in f] for f,idx in zip(g['faces'],g['face_materials']) if g['materials'][idx]=='sidewalk']
    return propose(e,c,region,'CREATE',kind=kind,surface_binding=b,surface_triangles=triangles,road_sign=sign)

class RoadSignTests(unittest.TestCase):
    def test_four_actual_asset_families_fixed_bounded_and_country_shapes(self):
        for kind in PROFILES:
            contract=asset(kind);self.assertTrue(contract['anchors']);self.assertEqual('ROAD.SIGN_VIEW',contract['ports'][0]['type']);self.assertEqual(contract['size_range']['min'],contract['size_range']['max'])
            for rule in ('KR','JP'):
                sign={**defaults(),'rule':rule};g=geometry(kind,road_sign=sign);self.assertEqual(digest(g),digest(geometry(kind,road_sign=sign)));self.assertGreater(len(g['faces']),70);self.assertEqual(len(g['faces']),len(g['face_materials']));w,d,h=PROFILES[kind]['dimensions']
                for x,y,z in g['vertices']:self.assertTrue(all(math.isfinite(v) for v in (x,y,z)));self.assertLessEqual(abs(x),w/2+1e-8);self.assertLessEqual(abs(y),d/2+1e-8);self.assertTrue(0<=z<=h+1e-8)
        self.assertNotEqual(digest(geometry('SIGN_STOP',road_sign=defaults())),digest(geometry('SIGN_STOP',road_sign={**defaults(),'rule':'JP'})))
        self.assertNotEqual(digest(geometry('SIGN_SPEED',road_sign=defaults())),digest(geometry('SIGN_SPEED',road_sign={**defaults(),'speed':50})))

    def test_facility_authority_explicit_direction_country_and_unchanged_existing_plans(self):
        e,c,r,roads,js,cs=fixture();before=e.dumps();old=EnvironmentGenerator().generate(e)
        for kind in PROFILES:
            for rule in ('KR','JP'):
                q=create(e,c,r,roads,js,cs,kind,rule=rule);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual('1.19.0',q['environment'].data['version']);fid=q['report']['facility_id'];value=q['report']['after'];self.assertEqual(fid,validate(q['environment'].data,value)['facility_id']);new=EnvironmentGenerator().generate(q['environment'])
                for cid,entry in old.by_id.items():self.assertEqual(entry.payload['geometry'],new.by_id[cid].payload['geometry'])
                self.assertEqual(c.dumps(),q['city'].dumps());self.assertEqual(q['environment'].dumps(),EnvironmentDocument.loads(q['environment'].dumps()).dumps())
        self.assertEqual(before,e.dumps())

    def test_mismatched_country_direction_target_and_missing_T_exit_block(self):
        e,c,r,roads,js,cs=fixture();q=create(e,c,r,roads,js,cs);self.assertFalse(q['blocked'],q['report']);value=q['report']['after'];d=q['environment'].data
        for changes in ({'rule':'JP'},{'travel':'REVERSE'},{'junction_id':'rjct_missing'}):
            f=deepcopy(value);f['road_sign'].update(changes)
            with self.assertRaises(ValueError):validate(d,f)
        q=create(e,c,r,roads,js,cs,'SIGN_DIRECTION',station=10,junction_id=js[1],exit_road_id=roads[2],arrow='LEFT');self.assertFalse(q['blocked'],q['report']['reasons'])
        q=create(e,c,r,roads,js,cs,'SIGN_DIRECTION',station=10,junction_id=js[1],exit_road_id=roads[2],arrow='RIGHT');self.assertTrue(q['blocked']);self.assertIn('실제 연결 방향',str(q['report']['reasons']))
        for rule in ('KR','JP'):
            q=create(e,c,r,roads,js,cs,'SIGN_SPEED',rule=rule,travel='REVERSE');self.assertFalse(q['blocked'],q['report']['reasons'])
        q=create(e,c,r,roads,js,cs,'SIGN_CROSSING',crossing_id='xwalk_missing');self.assertTrue(q['blocked']);self.assertIn('xwalk_missing',str(q['report']['reasons']))
        for changes in ({'speed':35},{'speed':30.0},{'rule':'UNKNOWN'}):
            q=create(e,c,r,roads,js,cs,'SIGN_SPEED',**changes);self.assertTrue(q['blocked'])

    def test_typed_unknowns_locks_duplicate_and_older_document_behavior(self):
        e,c,r,roads,js,cs=fixture();q=create(e,c,r,roads,js,cs,'SIGN_SPEED');self.assertFalse(q['blocked'],q['report']['reasons']);e=q['environment'];fid=q['report']['facility_id'];d=e.to_dict();d['facilities'][fid]['road_sign'].update(future={'keep':[3]},extensions={'artist':4});e=EnvironmentDocument(d);f=e.data['facilities'][fid]
        with self.assertRaisesRegex(ValueError,'미지'):propose(e,c,r,'REMOVE',facility_id=fid)
        q=create(e,c,r,roads,js,cs,'SIGN_SPEED');self.assertTrue(q['blocked']);self.assertIn(fid,str(q['report']['reasons']))
        d=e.to_dict();d['facilities'][fid]['road_sign']['version']='99.0.0';future=EnvironmentDocument(d);self.assertTrue(future.read_only);self.assertEqual(d,future.to_dict())
        self.assertEqual('1.18.0',fixture()[0].data['version'])

    def test_village_import_rebases_only_known_sign_targets_and_older_reader_readonly(self):
        from building_creator.application.commands.village import capture,merge
        e,c,r,roads,js,cs=fixture();q=create(e,c,r,roads,js,cs,'SIGN_CROSSING');self.assertFalse(q['blocked'],q['report']);e=q['environment'];fid=q['report']['facility_id'];e=e.edited(lambda d:d['facilities'][fid]['road_sign'].update(provider_opaque={'keep_id':cs[0]}));bundle=capture(e,c,next(iter(e.data['villages'])),{});new,_,_,owner=merge(e,c,bundle,[160,0,0]);f=next(v for v in new.data['facilities'].values() if v['owner_id']==owner);self.assertNotEqual(fid,f['facility_id']);self.assertNotEqual(cs[0],f['road_sign']['crossing_id']);self.assertEqual(cs[0],f['road_sign']['provider_opaque']['keep_id']);validate(new.data,f)
        import zipfile
        root=Path(__file__).resolve().parents[2]
        with zipfile.ZipFile(root/'dist/building_creator-0.8.33.zip') as z:code=z.read('building_creator/core/environment.py').decode('utf8')
        scope={'__name__':'previous_reader'};exec(compile(code,'0.8.33-reader','exec'),scope);old=scope['EnvironmentDocument'].loads(e.dumps());self.assertTrue(old.read_only);self.assertEqual(e.dumps(),old.dumps())

    def test_asset_binding_unknown_provider_fields_survive_explicit_edit(self):
        e,c,r,roads,js,cs=fixture();q=create(e,c,r,roads,js,cs,'SIGN_SPEED');self.assertFalse(q['blocked'],q['report']);fid=q['report']['facility_id'];d=q['environment'].to_dict();d['facilities'][fid]['asset_binding']['provider']={'keep':['opaque',7]};e=EnvironmentDocument(d);f=e.data['facilities'][fid]
        q=propose(e,c,r,'MOVE',facility_id=fid,surface_binding=f['surface_binding'],surface_triangles=f['support'],road_sign={**f['road_sign'],'speed':40});self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual({'keep':['opaque',7]},q['report']['after']['asset_binding']['provider']);self.assertEqual(40,q['report']['after']['road_sign']['speed'])
        with self.assertRaisesRegex(ValueError,'미지'):propose(q['environment'],c,r,'REMOVE',facility_id=fid)

    def test_speed_can_explicitly_unset_junction_for_road_only_placement(self):
        e,c,r,roads,js,cs=fixture();q=create(e,c,r,roads,js,cs,'SIGN_SPEED',station=90,junction_id='',crossing_id='',exit_road_id='');self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual('',q['report']['after']['road_sign']['junction_id'])

    def test_mount_revision_preserves_legacy_geometry_and_explicit_upgrade_identity(self):
        import zipfile,subprocess,sys,json
        from building_creator.core.values import stable_id
        old_zip=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/road-signs-4a-before-asset-mounts/building_creator-0.8.34.zip'
        with zipfile.ZipFile(old_zip) as z:code=z.read('building_creator/generators/road_signs.py').decode('utf8')
        scope={'__name__':'immutable_legacy_sign_geometry'};exec(compile(code,str(old_zip),'exec'),scope)
        for kind in PROFILES:
            binding=asset(kind,{'asset_id':stable_id('ast','living-prop-v1',kind),'asset_version':'1.0.0','binding_mode':'EXACT'})['binding']
            for rule in ('KR','JP'):
                sign={**defaults(),'rule':rule};old=scope['geometry'](kind,sign);actual=geometry(kind,binding,sign);self.assertEqual({k:v for k,v in old.items() if k!='kind'},{k:actual[k] for k in old if k!='kind'});self.assertEqual('ENV_MESH',actual['kind']);new=geometry(kind,road_sign=sign);self.assertGreater(len(new['faces']),len(old['faces']))
                # Both actual strap boxes bridge the measured plate/pole gap;
                # their dimensions remain inside the fixed original envelope.
                for height in (2.74,3.2):
                    for y in (-.04,.08):self.assertTrue(any(abs(v[1]-y)<1e-9 and abs(v[2]-(height-.0275))<1e-9 for v in new['vertices']))
        e,c,r,roads,js,cs=fixture();q=create(e,c,r,roads,js,cs,'SIGN_STOP');fid=q['report']['facility_id'];d=q['environment'].to_dict();d['facilities'][fid]['asset_binding']=asset('SIGN_STOP',{'asset_id':stable_id('ast','living-prop-v1','SIGN_STOP'),'asset_version':'1.0.0','binding_mode':'EXACT'})['binding'];d['facilities'][fid]['asset_binding']['provider']={'keep':[3]};e=EnvironmentDocument(d);f=e.data['facilities'][fid]
        same=propose(e,c,r,'MOVE',facility_id=fid,surface_binding=f['surface_binding'],surface_triangles=f['support'],road_sign={**f['road_sign'],'speed':40});self.assertFalse(same['blocked'],same['report']);self.assertEqual('1.0.0',same['report']['after']['asset_binding']['asset_version'])
        upgraded=propose(e,c,r,'MOVE',facility_id=fid,surface_binding=f['surface_binding'],surface_triangles=f['support'],upgrade_asset=True);self.assertFalse(upgraded['blocked'],upgraded['report']);v=upgraded['report']['after'];self.assertEqual(fid,v['facility_id']);self.assertEqual('1.0.1',v['asset_binding']['asset_version']);self.assertEqual({'keep':[3]},v['asset_binding']['provider'])
        reader="import sys,json;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();e=EnvironmentDocument.loads(s);assert e.read_only and e.dumps()==s;print('old_reader_exact_readonly')"
        result=subprocess.run([sys.executable,'-c',reader,str(old_zip)],input=upgraded['environment'].dumps(),capture_output=True,text=True,encoding='utf8');self.assertEqual(0,result.returncode,result.stderr);self.assertIn('old_reader_exact_readonly',result.stdout)

if __name__=='__main__':unittest.main()
