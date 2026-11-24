"""Spatial candidate preparation does not publish or modify an Asset."""
from copy import deepcopy
import sys
import unittest

from test_assets_sdk import asset_document
from building_creator.application.commands.facility_asset_candidates import candidate
from building_creator.application.commands.village_assets import record
from building_creator.assets.spatial import template
from building_creator.core.values import digest,Transform
from building_creator.generators.geometry import box, combine


def fixture():
    asset=asset_document('custom-facility');asset['semantic']='LIVING.VENDING_DRINK'
    shape=template(asset['asset_id'],asset['semantic'],[1,.8,2])
    asset['anchors']=shape['anchors'];asset['ports']=shape['ports'];asset['clearance']=shape['clearance']
    asset['compatibility']['size_range']=shape['size_range']
    mesh=combine([box((1,.8,2),(0,0,1),'body')]);mesh['kind']='MESH'
    asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh)
    asset['extensions']['org.example.opaque']={'preserve':[1,2,3]}
    asset['content_hash']=digest(mesh)
    return record(asset,mesh)


class FacilityAssetCandidateTests(unittest.TestCase):
    def test_retired_facility_corrupt_asset_or_history_is_not_writable(self):
        from building_creator.core.facility_archive import known
        from building_creator.application.commands.facility_asset_candidates import HISTORY_KEY
        from building_creator.core.values import new_id
        fid = new_id('fac')
        value = {'version': '1.0.0', 'facilities': {fid: {
            'facility_id': fid, 'asset_copy': fixture(), 'extensions': {}}}}
        self.assertTrue(known(value))
        damaged = deepcopy(value)
        damaged['facilities'][fid]['asset_copy']['sha256'] = '0' * 64
        self.assertFalse(known(damaged))
        damaged = deepcopy(value)
        damaged['facilities'][fid]['extensions'][HISTORY_KEY] = {'version': '1.0.0', 'records': [fixture(), fixture()]}
        # Repeated identical records do not make an immutable identity conflict.
        self.assertTrue(known(damaged))
        damaged['facilities'][fid]['extensions'][HISTORY_KEY]['records'][0]['sha256'] = '0' * 64
        self.assertFalse(known(damaged))

    def test_retired_copied_facility_is_preserved_in_its_village(self):
        from test_facilities import fixture as environment_fixture, FLAT
        from test_material_resources import graph
        from building_creator.application.commands.facilities import propose
        from building_creator.application.commands.material_resources import record as material_record, ASSET_KEY, CAPABILITY
        from building_creator.application.commands.village import capture, merge, remove
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        from building_creator.core.facility_archive import KEY
        from building_creator.generators.environment import EnvironmentGenerator
        env,city,owner,region=environment_fixture()
        q=propose(env,city,region,'CREATE',kind='VENDING_DRINK',position=[20,30],surface_triangles=FLAT)
        fid=q['report']['facility_id'];env=q['environment'];value=fixture();asset=deepcopy(value['asset']);mesh=deepcopy(value['realization']);mat=material_record(graph())
        mesh['material_resources']={'body':mat['sha256']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={mat['sha256']:mat};asset['compatibility']['required_capabilities']=[CAPABILITY]
        q=propose(env,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=record(asset,mesh))
        self.assertFalse(q['blocked'],q['report']['reasons']);env=q['environment']
        from building_creator.application.commands.facility_asset_candidates import HISTORY_KEY
        from building_creator.core.values import new_id
        second=deepcopy(asset);second['asset_id']=new_id('ast')
        q=propose(env,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=record(second,mesh))
        self.assertFalse(q['blocked'],q['report']['reasons']);env=q['environment']
        from building_creator.application.commands.facility_asset_candidates import history_record
        identity=asset['asset_id']+'@'+asset['version'];before_history=env.dumps()
        prior=history_record(env.data['facilities'][fid],identity)
        restored_asset=propose(env,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=prior)
        self.assertFalse(restored_asset['blocked'],restored_asset['report']['reasons'])
        self.assertEqual(before_history,env.dumps())
        from building_creator.application.commands.facility_asset_export import capture as export_facility, capture_retired, validate as validate_export, candidates as archive_candidates
        bundle=export_facility(env,fid);self.assertEqual(bundle,validate_export(bundle));self.assertEqual(before_history,env.dumps())
        self.assertIn(prior,archive_candidates(env,fid,bundle))
        with self.assertRaises(ValueError):archive_candidates(env,'fac_missing',bundle)
        other=deepcopy(bundle);other['payload']['facility_id']='fac_other';other['sha256']=digest(other['payload'])
        with self.assertRaises(ValueError):archive_candidates(env,fid,other)
        self.assertIn(prior,archive_candidates(env,fid,other,allow_other=True))
        with self.assertRaises(ValueError):archive_candidates(env,fid,other,allow_other='yes')
        damaged=deepcopy(bundle);damaged['payload']['facility_id']='fac_tampered'
        with self.assertRaises(ValueError):validate_export(damaged)
        restored_facility=restored_asset['environment'].data['facilities'][fid]
        self.assertEqual(prior,restored_facility['asset_copy'])
        self.assertIn(record(second,mesh),restored_facility['extensions'][HISTORY_KEY]['records'])
        with self.assertRaises(ValueError):history_record(env.data['facilities'][fid],'missing@1')
        env=env.edited(lambda d:d['facilities'][fid].update(future_payload={'opaque':[1,2,3]}))
        before=env.dumps();facility=deepcopy(env.data['facilities'][fid]);city_raw=city.dumps()
        q=propose(env,city,region,'REMOVE',facility_id=fid)
        self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(before,env.dumps());self.assertEqual(city_raw,city.dumps())
        result=q['environment'];self.assertEqual('1.34.0',result.data['version']);self.assertNotIn(fid,result.data['facilities'])
        self.assertEqual(bundle,capture_retired(result,owner,fid))
        with self.assertRaises(ValueError):capture_retired(result,'wrong_owner',fid)
        self.assertEqual(fid,q['report']['retained_asset_facility_id']);self.assertEqual(facility,result.data['villages'][owner]['extensions'][KEY]['facilities'][fid])
        self.assertEqual(record(asset,mesh),facility['extensions'][HISTORY_KEY]['records'][0])
        self.assertFalse(any(e.component['semantic']=='facility:'+fid for e in EnvironmentGenerator().generate(result).components))
        self.assertEqual(result.dumps(),EnvironmentDocument.loads(result.dumps()).dumps())
        corrupt = result.to_dict()
        corrupt['villages'][owner]['extensions'][KEY]['facilities'][fid]['asset_copy']['sha256'] = '0' * 64
        corrupt_document = EnvironmentDocument(corrupt)
        self.assertTrue(corrupt_document.read_only)
        self.assertEqual(corrupt, corrupt_document.to_dict())
        restored=propose(result,city,region,'RESTORE',facility_id=fid)
        self.assertFalse(restored['blocked'],restored['report']['reasons'])
        self.assertEqual(facility,restored['environment'].data['facilities'][fid])
        self.assertNotIn(KEY,restored['environment'].data['villages'][owner]['extensions'])
        self.assertEqual(facility,result.data['villages'][owner]['extensions'][KEY]['facilities'][fid])
        duplicate=restored['environment'].to_dict();duplicate['villages'][owner]['extensions'][KEY]=deepcopy(result.data['villages'][owner]['extensions'][KEY])
        with self.assertRaisesRegex(ValueError,fid):propose(EnvironmentDocument(duplicate),city,region,'RESTORE',facility_id=fid)
        bundle=capture(result,city,owner,{})
        from building_creator.application.commands.village_retired_history import KEY as VILLAGE_HISTORY
        from building_creator.application.commands.village_exact_recovery import prepare as prepare_recovery
        raw_before=result.dumps()
        with self.assertRaises(ValueError):remove(result,city,owner,True)
        deleted,remaining,_=remove(result,city,owner,True,retain_retired=True)
        self.assertEqual(raw_before,result.dumps());self.assertNotIn(owner,deleted.data['villages'])
        preserved=deleted.data['extensions'][VILLAGE_HISTORY]['villages'][owner]
        self.assertEqual([result.data['villages'][owner]],list(preserved.values()))
        recovered_village=prepare_recovery(deleted,remaining,bundle)
        self.assertEqual(result.data['villages'][owner]['extensions'][KEY],recovered_village['environment'].data['villages'][owner]['extensions'][KEY])
        self.assertEqual(preserved,recovered_village['environment'].data['extensions'][VILLAGE_HISTORY]['villages'][owner])
        tampered=deepcopy(bundle)
        tampered['payload']['environment']['villages'][owner]['extensions'][KEY]['facilities'][fid]['future_payload']['opaque'].append(4)
        tampered['sha256']=digest(tampered['payload'])
        with self.assertRaises(ValueError):prepare_recovery(deleted,remaining,tampered)
        corrupt_history=deleted.to_dict()
        saved_versions=corrupt_history['extensions'][VILLAGE_HISTORY]['villages'][owner]
        next(iter(saved_versions.values()))['future_corruption']=True
        bad=EnvironmentDocument(corrupt_history);bad_before=bad.dumps()
        with self.assertRaises(ValueError):prepare_recovery(bad,remaining,bundle)
        self.assertEqual(bad_before,bad.dumps())
        imported,imported_city,_,imported_id=merge(EnvironmentDocument(),CityDocument(),bundle,[150,0,0])
        self.assertEqual(facility,imported.data['villages'][imported_id]['extensions'][KEY]['facilities'][fid])
        imported_region=next(iter(imported.data['regions']))
        with self.assertRaisesRegex(ValueError,fid):propose(imported,imported_city,imported_region,'RESTORE',facility_id=fid)
        clean=env.edited(lambda d:d['facilities'][fid].pop('future_payload'))
        clean_removed=propose(clean,city,region,'REMOVE',facility_id=fid)['environment']
        clean_bundle=capture(clean_removed,city,owner,{})
        mapped,mapped_city,_,mapped_owner=merge(EnvironmentDocument(),CityDocument(),clean_bundle,[150,0,0])
        mapped_region=next(iter(mapped.data['regions']));saved=mapped.data['villages'][mapped_owner]['extensions'][KEY]['facilities'][fid]
        self.assertEqual(clean.data['facilities'][fid],saved)
        mapped_raw=mapped.dumps();mapped_bundle=capture_retired(mapped,mapped_owner,fid)
        self.assertEqual(mapped_owner,mapped_bundle['payload']['owner_id'])
        self.assertEqual(mapped_region,mapped_bundle['payload']['region_id'])
        self.assertEqual(mapped_raw,mapped.dumps());self.assertEqual(mapped_bundle,validate_export(mapped_bundle))
        recovered=propose(mapped,mapped_city,mapped_region,'RESTORE',facility_id=fid)
        self.assertFalse(recovered['blocked'],recovered['report']['reasons']);new_id=recovered['report']['facility_id']
        self.assertNotEqual(fid,new_id);self.assertEqual(fid,recovered['report']['archived_facility_id'])
        self.assertEqual(mapped_owner,recovered['environment'].data['facilities'][new_id]['owner_id'])
        self.assertEqual(saved['asset_copy'],recovered['environment'].data['facilities'][new_id]['asset_copy'])
        self.assertEqual(saved,mapped.data['villages'][mapped_owner]['extensions'][KEY]['facilities'][fid])
        second_bundle=capture(mapped,mapped_city,mapped_owner,{})
        mapped2,mapped2_city,_,mapped2_owner=merge(EnvironmentDocument(),CityDocument(),second_bundle,[300,0,0])
        again=propose(mapped2,mapped2_city,next(iter(mapped2.data['regions'])),'RESTORE',facility_id=fid)
        self.assertFalse(again['blocked'],again['report']['reasons'])
        self.assertNotIn(again['report']['facility_id'],(fid,new_id))
        self.assertEqual(mapped2_owner,again['report']['after']['owner_id'])
        twice,_,_,second_owner=merge(imported,imported_city,bundle,[300,0,0])
        self.assertNotEqual(imported_id,second_owner)
        self.assertEqual(facility,twice.data['villages'][second_owner]['extensions'][KEY]['facilities'][fid])
        with self.assertRaisesRegex(ValueError,fid):remove(imported,imported_city,imported_id)
        future=result.to_dict();future['villages'][owner]['extensions'][KEY]['version']='9.0.0'
        readonly=EnvironmentDocument(future);self.assertTrue(readonly.read_only);self.assertEqual(future,readonly.to_dict())
        import subprocess
        from pathlib import Path
        old_zip=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.140.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        previous=subprocess.run([sys.executable,'-c',code,str(old_zip)],input=result.dumps(),text=True,encoding='utf8',capture_output=True)
        self.assertEqual(0,previous.returncode,previous.stderr)

    def test_remove_connected_pole_reports_span_and_preserves_documents(self):
        from test_utility_connections import fixture as utility_fixture
        from building_creator.application.commands.facilities import propose
        from building_creator.core.utility_connections import create
        env,city,ids=utility_fixture()
        span=create(env.data,*ids)
        def connect(d):
            d['version']='1.20.0'
            d.setdefault('utility_spans',{}).update({span['span_id']:span})
        env=env.edited(connect)
        raw,city_raw=env.dumps(),city.dumps()
        for fid in ids:
            with self.assertRaisesRegex(ValueError,span['span_id']):
                propose(env,city,env.data['facilities'][fid]['region_id'],'REMOVE',facility_id=fid)
            self.assertEqual(raw,env.dumps())
            self.assertEqual(city_raw,city.dumps())

    def test_sign_art_and_directional_references_remain_exact(self):
        from test_road_signs import fixture as sign_fixture,create as create_sign
        from test_material_resources import graph
        from building_creator.assets.living import resolve
        from building_creator.assets.sign_contract import KEY as SIGN_KEY
        from building_creator.application.commands.material_resources import record as material_record,ASSET_KEY,CAPABILITY
        from building_creator.application.commands.facilities import propose
        from building_creator.generators.living import geometry
        from building_creator.core.frames import point
        from building_creator.core.road_signs import validate
        for kind in ('SIGN_STOP','SIGN_DIRECTION','SIGN_CROSSING','SIGN_SPEED'):
            env,city,region,roads,js,cs=sign_fixture();q=create_sign(env,city,region,roads,js,cs,kind);self.assertFalse(q['blocked'],q['report']['reasons']);env=q['environment'];fid=q['report']['facility_id'];old=env.data['facilities'][fid];frame=env.data['frames'][old['frame_id']]
            asset=asset_document('custom-'+kind);asset['semantic']='LIVING.'+kind;base=resolve(kind);asset['anchors']=deepcopy(base['anchors']);asset['ports']=deepcopy(base['ports']);asset['clearance']=deepcopy(base['clearance']);asset['compatibility']['size_range']={'min':[.001,.001,.001],'max':[20,20,20]};asset['compatibility']['required_capabilities']=[CAPABILITY]
            asset['extensions'][SIGN_KEY]={'version':'1.0.0','rule':'KR','speed':30 if kind=='SIGN_SPEED' else None,'arrow':'STRAIGHT' if kind=='SIGN_DIRECTION' else None}
            mesh=geometry(kind,old['asset_binding'],old['road_sign']);mesh['kind']='MESH';mat=material_record(graph());mesh['material_resources']={role:mat['sha256'] for role in mesh['materials']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={mat['sha256']:mat}
            copied=record(asset,mesh);before=env.dumps();q=propose(env,city,region,'REPLACE',facility_id=fid,position=point(frame,old['position'])[:2],yaw=old['yaw']+frame['yaw'],surface_binding=old['surface_binding'],surface_triangles=old['support'],asset_record=copied)
            self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(before,env.dumps());new=q['environment'];value=new.data['facilities'][fid]
            self.assertEqual(old['road_sign'],value['road_sign']);self.assertEqual(old['surface_binding'],value['surface_binding']);self.assertEqual(fid,validate(new.data,value)['facility_id'])
            if kind=='SIGN_SPEED':
                import subprocess
                from pathlib import Path
                old_zip=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.138.zip'
                script="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
                previous=subprocess.run([sys.executable,'-c',script,str(old_zip)],input=new.dumps(),text=True,encoding='utf8',capture_output=True)
                self.assertEqual(0,previous.returncode,previous.stderr)
            bad=deepcopy(asset);bad['extensions'][SIGN_KEY]['rule']='JP';mismatch=record(bad,mesh)
            blocked=propose(env,city,region,'REPLACE',facility_id=fid,position=point(frame,old['position'])[:2],yaw=old['yaw']+frame['yaw'],surface_binding=old['surface_binding'],surface_triangles=old['support'],asset_record=mismatch)
            self.assertTrue(blocked['blocked']);self.assertIn('표기',str(blocked['report']['reasons']));self.assertEqual(before,blocked['environment'].dumps())

    def test_pole_exact_channel_mapping_and_connected_replacement_block(self):
        from test_utility_connections import fixture as utility_fixture
        from test_material_resources import graph
        from building_creator.application.commands.facilities import propose
        from building_creator.application.commands.material_resources import record as material_record,ASSET_KEY,CAPABILITY
        from building_creator.assets.pole_contract import KEY as POLE_KEY
        from building_creator.assets.utility_poles import CHANNELS
        from building_creator.core.utility_connections import create,layout,endpoint
        from building_creator.core.frames import point
        env,city,ids=utility_fixture();fid=ids[0];existing=env.data['facilities'][fid];region=existing['region_id'];frame=env.data['frames'][existing['frame_id']]
        asset=asset_document('custom-pole');asset['semantic']='LIVING.POLE_KR';shape=template(asset['asset_id'],asset['semantic'],[2.2,.9,10])
        asset['anchors']=shape['anchors'];asset['ports']=shape['ports'];asset['clearance']=shape['clearance'];asset['compatibility']['size_range']=shape['size_range'];asset['compatibility']['required_capabilities']=[CAPABILITY]
        asset['extensions'][POLE_KEY]={'version':'1.0.0','rule':'KR','ports':{k:p['port_id'] for k,p in zip(CHANNELS,asset['ports'])}}
        mesh=combine([box((2.2,.9,10),(0,0,5),'body')]);mesh['kind']='MESH';mat=material_record(graph());mesh['material_resources']={'body':mat['sha256']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={mat['sha256']:mat}
        copied=record(asset,mesh);position=point(frame,existing['position'])[:2];raw=env.dumps()
        q=propose(env,city,region,'REPLACE',facility_id=fid,position=position,yaw=existing['yaw']+frame['yaw'],surface_triangles=existing['support'],asset_record=copied)
        self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(raw,env.dumps());new=q['environment'];ports=endpoint(new.data,fid)['ports']
        self.assertEqual(list(CHANNELS),[p['channel'] for p in ports]);self.assertEqual([asset['extensions'][POLE_KEY]['ports'][c] for c in CHANNELS],[p['port_id'] for p in ports])
        span=create(new.data,*ids);self.assertEqual(4,len(layout(new.data,span)))
        connected=new.edited(lambda d:d.setdefault('utility_spans',{}).update({span['span_id']:span}));before=connected.dumps()
        other=deepcopy(asset);other['version']='1.0.1';other=record(other,mesh)
        with self.assertRaisesRegex(ValueError,span['span_id']):propose(connected,city,region,'REPLACE',facility_id=fid,position=position,yaw=existing['yaw']+frame['yaw'],surface_triangles=existing['support'],asset_record=other)
        self.assertEqual(before,connected.dumps())
        bad=deepcopy(asset);bad['extensions'][POLE_KEY]['ports']['PHASE_A']=bad['extensions'][POLE_KEY]['ports']['TELECOM']
        with self.assertRaisesRegex(ValueError,'포트 ID'):candidate(record(bad,mesh),'POLE_KR')

    def test_explicit_streetlight_emitter_power_and_native_light_plan(self):
        from test_facilities import fixture as environment_fixture,FLAT
        from test_material_resources import graph
        from building_creator.application.commands.facilities import propose
        from building_creator.application.commands.material_resources import record as material_record,ASSET_KEY,CAPABILITY
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.core.values import stable_id
        env,city,owner,region=environment_fixture();q=propose(env,city,region,'CREATE',kind='STREETLIGHT',position=[20,30],surface_triangles=FLAT,lighting={'enabled':True,'energy':231,'color':[.2,.4,.6]})
        self.assertFalse(q['blocked'],q['report']['reasons']);before=q['environment'];fid=q['report']['facility_id'];asset=asset_document('custom-streetlight');asset['semantic']='LIVING.STREETLIGHT'
        shape=template(asset['asset_id'],asset['semantic'],[1.4,1.8,5.2]);asset['anchors']=shape['anchors'];asset['ports']=shape['ports'];asset['clearance']=shape['clearance'];asset['compatibility']['size_range']=shape['size_range']
        next(a for a in asset['anchors'] if a['role']=='LIGHT.EMITTER')['transform']['position']=[0,-.5,4.8]
        mesh=combine([box((1.4,1.8,5.2),(0,0,2.6),'body')]);mesh['kind']='MESH';shader=material_record(graph());mesh['material_resources']={'body':shader['sha256']}
        asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['compatibility']['required_capabilities']=[CAPABILITY]
        copied=record(asset,mesh);raw=before.dumps();q=propose(before,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=copied)
        self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(raw,before.dumps());self.assertEqual(231,q['environment'].data['facilities'][fid]['lighting']['energy'])
        plan=EnvironmentGenerator().generate(q['environment']);light=next(e for e in plan.components if e.component['semantic']=='facility-light:'+fid).payload['geometry']
        self.assertEqual([20,29.5,4.83],light['position']);self.assertEqual(231,light['energy']);self.assertEqual([.2,.4,.6],light['color'])
        missing=deepcopy(asset);missing['anchors']=missing['anchors'][:1]
        with self.assertRaisesRegex(ValueError,'광원 앵커'):candidate(record(missing,mesh),'STREETLIGHT')
        missing=deepcopy(asset);missing['ports']=[p for p in missing['ports'] if p['type']!='UTILITY.POWER']
        with self.assertRaisesRegex(ValueError,'전력 포트'):candidate(record(missing,mesh),'STREETLIGHT')
        tilted=deepcopy(asset);tilted['anchors'][-1]['transform']['rotation_quaternion']=[2**-.5,2**-.5,0,0]
        with self.assertRaisesRegex(ValueError,'기울어진'):candidate(record(tilted,mesh),'STREETLIGHT')
        import subprocess
        from pathlib import Path
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.136.zip'
        script="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        result=subprocess.run([sys.executable,'-c',script,str(old)],input=q['environment'].dumps(),text=True,encoding='utf8',capture_output=True)
        self.assertEqual(0,result.returncode,result.stderr)

    def test_explicit_replacement_proposes_without_mutating_original(self):
        from test_facilities import fixture as environment_fixture,FLAT
        from test_material_resources import graph
        from building_creator.application.commands.facilities import propose
        from building_creator.application.commands.material_resources import record as material_record,ASSET_KEY,CAPABILITY
        from building_creator.generators.environment import EnvironmentGenerator
        env,city,owner,region=environment_fixture();q=propose(env,city,region,'CREATE',kind='VENDING_DRINK',position=[20,30],surface_triangles=FLAT)
        original=q['environment'];fid=q['report']['facility_id'];before=original.dumps();value=fixture();asset=deepcopy(value['asset']);mesh=deepcopy(value['realization']);mat=material_record(graph())
        mesh['material_resources']={'body':mat['sha256']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={mat['sha256']:mat};asset['compatibility']['required_capabilities']=[CAPABILITY]
        copied=record(asset,mesh);q=propose(original,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=copied)
        self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(before,original.dumps());self.assertEqual(city.dumps(),q['city'].dumps())
        self.assertEqual('1.33.0',q['environment'].data['version']);self.assertEqual(copied,q['environment'].data['facilities'][fid]['asset_copy'])
        plan=EnvironmentGenerator().generate(q['environment']);self.assertTrue(any(e.component['semantic']=='facility-support:'+fid for e in plan.components))
        with self.assertRaisesRegex(ValueError,'중복'):propose(q['environment'],city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=copied)
        from building_creator.application.commands.facility_asset_candidates import HISTORY_KEY
        from building_creator.core.values import new_id
        other=deepcopy(asset);other['asset_id']=new_id('ast');other['extensions']['vendor.copy']={'retain':[1,2]};second=record(other,mesh)
        old=q['environment'];old_raw=old.dumps()
        q2=propose(old,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=second)
        self.assertFalse(q2['blocked'],q2['report']['reasons']);self.assertEqual(old_raw,old.dumps());self.assertEqual(copied,q2['environment'].data['facilities'][fid]['extensions'][HISTORY_KEY]['records'][0])
        self.assertEqual(second,q2['environment'].data['facilities'][fid]['asset_copy'])
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        from building_creator.core.environment import EnvironmentDocument
        bundle=capture(q2['environment'],city,owner,{})
        imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[150,0,0]);placed=next(iter(imported.data['facilities'].values()))
        self.assertEqual(second,placed['asset_copy']);self.assertEqual(copied,placed['extensions'][HISTORY_KEY]['records'][0])
        opaque=old.edited(lambda d:d['facilities'][fid]['extensions'].update({HISTORY_KEY:{'version':'9.0.0','records':[],'vendor':'keep'}}));raw=opaque.dumps()
        with self.assertRaisesRegex(ValueError,'이력'):propose(opaque,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=second)
        self.assertEqual(raw,opaque.dumps())
        conflicted=deepcopy(asset);conflicted['extensions']['vendor.conflict']=True;conflicting=record(conflicted,mesh)
        with self.assertRaisesRegex(ValueError,'충돌'):propose(old,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=conflicting)
        locked=original.edited(lambda d:d['facilities'][fid].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):propose(locked,city,region,'REPLACE',facility_id=fid,position=[20,30],surface_triangles=FLAT,asset_record=copied)

    def test_versioned_environment_retains_exact_resource_and_old_reader_is_read_only(self):
        import subprocess
        from pathlib import Path
        from test_facilities import fixture as environment_fixture,FLAT
        from building_creator.application.commands.facilities import propose
        from building_creator.core.facilities import mount
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.generators.environment import EnvironmentGenerator
        environment,city,owner,region=environment_fixture();q=propose(environment,city,region,'CREATE',kind='VENDING_DRINK',position=[20,30],surface_triangles=FLAT)
        original=q['environment'];raw=original.dumps();fid=q['report']['facility_id'];copied=fixture();projection=candidate(copied,'VENDING_DRINK')
        d=original.to_dict();d['version']='1.33.0';item=d['facilities'][fid]
        item['asset_copy']=deepcopy(copied);item['asset_binding']=projection['binding'];mount(item,FLAT)
        new=EnvironmentDocument(d);self.assertFalse(new.read_only);self.assertEqual(raw,original.dumps());self.assertEqual(d,EnvironmentDocument.loads(new.dumps()).to_dict())
        with self.assertRaisesRegex(ValueError,'재질'):EnvironmentGenerator().generate(new)
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.133.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        result=subprocess.run([sys.executable,'-c',code,str(old)],input=new.dumps(),text=True,encoding='utf8',capture_output=True)
        self.assertEqual(0,result.returncode,result.stderr)
        newer=deepcopy(d);newer['facilities'][fid]['asset_copy']['version']='99.0.0';opaque=EnvironmentDocument(newer)
        self.assertTrue(opaque.read_only);self.assertEqual(newer,opaque.to_dict())
        wrong_version=deepcopy(d);wrong_version['version']='1.32.0';opaque=EnvironmentDocument(wrong_version)
        self.assertTrue(opaque.read_only);self.assertEqual(wrong_version,opaque.to_dict())

    def test_asset_body_and_support_have_separate_stable_plan_ids(self):
        from test_facilities import fixture as environment_fixture,FLAT
        from test_material_resources import graph
        from building_creator.application.commands.facilities import propose
        from building_creator.application.commands.material_resources import record as material_record,ASSET_KEY,CAPABILITY
        from building_creator.core.facilities import mount
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.generators.environment import EnvironmentGenerator
        env,city,owner,region=environment_fixture();q=propose(env,city,region,'CREATE',kind='VENDING_DRINK',position=[20,30],surface_triangles=FLAT)
        old=q['environment'];fid=q['report']['facility_id'];value=fixture();asset=deepcopy(value['asset']);mesh=deepcopy(value['realization']);mat=material_record(graph())
        mesh['material_resources']={'body':mat['sha256']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={mat['sha256']:mat};asset['compatibility']['required_capabilities']=[CAPABILITY]
        copied=record(asset,mesh);d=old.to_dict();d['version']='1.33.0';item=d['facilities'][fid];item['asset_copy']=copied;item['asset_binding']=candidate(copied,'VENDING_DRINK')['binding'];mount(item,FLAT)
        changed=EnvironmentDocument(d);raw=changed.dumps();gen=EnvironmentGenerator();plan=gen.generate(changed);again=EnvironmentGenerator().generate(changed)
        body=next(e for e in plan.components if e.component['semantic']=='facility:'+fid)
        support=next(e for e in plan.components if e.component['semantic']=='facility-support:'+fid)
        self.assertNotEqual(body.component_id,support.component_id);self.assertEqual({'body':mat['sha256']},body.geometry_value('material_resources'))
        self.assertEqual({e.component_id:e.hash for e in plan.components},{e.component_id:e.hash for e in again.components})
        self.assertEqual(raw,changed.dumps());self.assertEqual(d['facilities'][fid]['asset_copy'],changed.data['facilities'][fid]['asset_copy'])
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        bundle=capture(changed,city,owner,{})
        imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[150,0,0])
        placed=next(iter(imported.data['facilities'].values()))
        self.assertNotEqual(fid,placed['facility_id']);self.assertEqual(copied,placed['asset_copy']);self.assertEqual(item['asset_binding'],placed['asset_binding'])

    def test_versioned_curved_frontage_retains_existing_identity(self):
        from test_curved_road_frontage import fixture as curved_fixture
        from building_creator.application.commands.road_frontage import propose
        from building_creator.core.environment import EnvironmentDocument
        env,city,region,ground,owner,road=curved_fixture();env,city,report=propose(env,city,region,road,side='RIGHT',offset=8,count=2,width=9,depth=12,setback=2,gap=1)
        self.assertFalse(any(row['reasons'] for row in report),report);d=env.to_dict();d['version']='1.33.0'
        upgraded=EnvironmentDocument(d);self.assertFalse(upgraded.read_only);self.assertEqual(d,EnvironmentDocument.loads(upgraded.dumps()).to_dict())

    def test_projected_body_preserves_face_corner_data_and_negative_scale(self):
        from building_creator.generators.facility_assets import body
        value=fixture();asset=deepcopy(value['asset']);mesh=deepcopy(value['realization'])
        mesh['corner_uvs']=[[[float(i),float(j)] for j in range(len(face))] for i,face in enumerate(mesh['faces'])]
        mesh['uv_maps']={'Authored':deepcopy(mesh['corner_uvs'])};mesh['uv_active']='Authored';mesh['uv_render']='Authored'
        mesh['corner_normals']=[[[0,0,1] for _ in face] for face in mesh['faces']]
        mesh['attributes']=[{'name':'authored','type':'INT','domain':'CORNER','field':'value','values':list(range(sum(map(len,mesh['faces']))))}]
        asset['adapter_transform']['scale']=[-2,1,1];asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['content_hash']=digest(mesh)
        value=record(asset,mesh);before=deepcopy(value);g=body(value,[10,20,3],0)
        self.assertEqual(before,value);self.assertEqual('ENV_MESH',g['kind'])
        self.assertEqual(list(reversed(mesh['faces'][0])),g['faces'][0])
        self.assertEqual(list(reversed(mesh['corner_uvs'][0])),g['corner_uvs'][0])
        self.assertEqual(list(reversed(mesh['uv_maps']['Authored'][0])),g['uv_maps']['Authored'][0])
        self.assertEqual([3,2,1,0],g['attributes'][0]['values'][:4])
        self.assertEqual([0,0,1],g['corner_normals'][0][0])
        self.assertEqual([11,19.6,3],g['vertices'][0]);self.assertEqual(g,body(value,[10,20,3],0))
        changed=deepcopy(value);changed['asset']['semantic']='LIVING.BIN'
        with self.assertRaisesRegex(ValueError,'해시'):body(changed,[0,0,0],0)

    def test_exact_geometry_clearance_and_immutable_record(self):
        value=fixture();before=deepcopy(value);p=candidate(value,'VENDING_DRINK')
        self.assertEqual(before,value);self.assertEqual(before,p['record'])
        self.assertEqual(p,candidate(value,'VENDING_DRINK'))
        self.assertEqual('EXACT',p['binding']['binding_mode'])
        self.assertEqual([1,.8,2],p['dimensions'])
        self.assertEqual(2,len(p['footprints']))
        self.assertEqual(-.4,p['footprints'][0][0][1])
        self.assertLess(p['footprints'][1][0][1],-.4)
        self.assertNotIn('bpy',sys.modules)

    def test_mismatch_missing_required_port_and_tampered_bytes_block(self):
        value=fixture()
        with self.assertRaisesRegex(ValueError,'용도'):candidate(value,'BENCH')
        broken=deepcopy(value['asset']);broken['ports']=[]
        absent=record(broken,value['realization'])
        with self.assertRaisesRegex(ValueError,'spatial_front_access_port_required'):candidate(absent,'VENDING_DRINK')
        changed=deepcopy(value);changed['realization']['vertices'][0][0]+=1
        with self.assertRaisesRegex(ValueError,'해시'):candidate(changed,'VENDING_DRINK')


if __name__=='__main__':unittest.main()
