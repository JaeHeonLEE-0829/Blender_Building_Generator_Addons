"""User panel inspection is observational and checks actual dimensions/ports."""
from copy import deepcopy
import unittest

from test_assets_sdk import asset_document
from building_creator.application.commands.fence_asset_candidates import panel
from building_creator.application.commands.village_assets import record
from building_creator.assets.spatial import template
from building_creator.generators.geometry import box,combine
from building_creator.core.values import digest
from test_material_resources import graph
from building_creator.application.commands.material_resources import record as material_record, ASSET_KEY, CAPABILITY


def fixture(length=2.,role='PANEL'):
    asset=asset_document('custom-boundary-panel');asset['semantic']='BOUNDARY.'+role
    shape=template(asset['asset_id'],asset['semantic'],[length,.16,1.2])
    asset.update(anchors=shape['anchors'],ports=shape['ports'],clearance=shape['clearance'])
    asset['compatibility']['size_range']=shape['size_range']
    mesh=combine([box((length,.16,1.2),(length/2,0,.6),'body')]);mesh['kind']='MESH'
    material=material_record(graph());mesh['material_resources']={'body':material['sha256']}
    asset['extensions'][ASSET_KEY]={material['sha256']:material};asset['compatibility']['required_capabilities']=[CAPABILITY]
    asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['content_hash']=digest(mesh)
    return record(asset,mesh),{'part_id':'example-panel','role':role,'length':length,'height':1.2}


class FenceCandidateTests(unittest.TestCase):
    def test_corner_asset_must_match_both_real_orthogonal_neighbors(self):
        from test_fences import fixture as scene_fixture,create
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.core.fence_assets import KEY,corner_context
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        import subprocess,sys
        from pathlib import Path
        env,city,pid,sid=scene_fixture();q=create(env,city,pid,sid);self.assertFalse(q['blocked']);env=q['environment'];fid=q['report']['fence_id'];parts=q['report']['parts'];part=next(x for x in parts if x['role']=='CORNER');context=corner_context(part,parts)
        value,_=fixture(part['length'],'CORNER');asset=deepcopy(value['asset']);asset['ports'][0]['transform']['position']=context['incoming_position'];asset['ports'][0]['direction']=context['incoming_direction']
        copied=record(asset,value['realization']);q=propose(env,city,fid,part['part_id'],copied);self.assertFalse(q['blocked'],q['report']['reasons']);changed=q['environment'];self.assertEqual('1.6.0',changed.data['fences'][fid]['extensions'][KEY]['version'])
        entry=next(x for x in EnvironmentGenerator().generate(changed).components if x.geometry_value('fence_part')==part['part_id']);self.assertEqual('CORNER',entry.geometry_value('boundary_role'))
        bad=deepcopy(asset);bad['ports'][0]['direction']=[-1,0,0]
        with self.assertRaisesRegex(ValueError,'포트'):propose(env,city,fid,part['part_id'],record(bad,value['realization']))
        bundle=capture(changed,city,changed.data['fences'][fid]['owner_id'],{});imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0]);self.assertEqual(1,sum(x.geometry_value('boundary_role')=='CORNER' and bool(x.geometry_value('boundary_asset_binding')) for x in EnvironmentGenerator().generate(imported).components))
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.150.zip';r=subprocess.run([sys.executable,'-c',code,str(old)],input=changed.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,r.returncode,r.stderr)

    def test_oblique_corner_matches_both_neighbors_and_preserves_legacy(self):
        from test_parcels import fixture as scene_fixture,create
        from building_creator.application.commands.fences import propose as create_fence
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.core.fence_assets import KEY,corner_context
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        import subprocess,sys
        from pathlib import Path
        e,c,r,g,v=scene_fixture();e,c,p=create(e,c,r,[[-16,-12],[4,-12],[8,12],[-16,12]],'POLYGON')
        q=create_fence(e,c,p,'CREATE',gate_kind='NONE',sample=lambda _:0);self.assertFalse(q['blocked'],q['report']['reasons'])
        e=q['environment'];fid=q['report']['fence_id'];parts=q['report']['parts']
        part=next(p for p in parts if p['role']=='CORNER' and abs(corner_context(p,parts)['incoming_direction'][0])>.01)
        ctx=corner_context(part,parts);value,_=fixture(part['length'],'CORNER');asset=deepcopy(value['asset'])
        asset['ports'][0]['transform']['position']=ctx['incoming_position'];asset['ports'][0]['direction']=ctx['incoming_direction']
        raw=e.dumps();bad=deepcopy(asset);bad['ports'][0]['direction']=[-1,0,0]
        with self.assertRaisesRegex(ValueError,'포트'):propose(e,c,fid,part['part_id'],record(bad,value['realization']))
        self.assertEqual(raw,e.dumps())
        q=propose(e,c,fid,part['part_id'],record(asset,value['realization']));self.assertFalse(q['blocked'],q['report']['reasons'])
        changed=q['environment'];self.assertEqual('1.6.0',changed.data['fences'][fid]['extensions'][KEY]['version'])
        self.assertEqual(1,sum(x.geometry_value('fence_part')==part['part_id'] for x in EnvironmentGenerator().generate(changed).components))
        self.assertEqual(changed.dumps(),EnvironmentDocument.loads(changed.dumps()).dumps())
        bundle=capture(changed,c,v,{});imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0])
        self.assertEqual(1,sum(x.geometry_value('boundary_role')=='CORNER' and bool(x.geometry_value('boundary_asset_binding')) for x in EnvironmentGenerator().generate(imported).components))
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.154.zip'
        run=subprocess.run([sys.executable,'-c',code,str(old)],input=changed.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr)
        with self.assertRaisesRegex(ValueError,'직교'):corner_context(part,parts,orthogonal_only=True)

    def test_sloped_panel_follow_and_step_preserve_source_and_legacy_geometry(self):
        from building_creator.generators.fence_assets import panel as realize
        from building_creator.core.fence_assets import assign,checked,KEY
        value,part=fixture();part.update(a=[3,4],b=[5,4],mode='FOLLOW')
        samples=[0,.1,.2,0,0,0,0];fence={'fence_id':'example','samples':{part['part_id']:samples},'extensions':{}}
        before=deepcopy(value);result=realize(value,part,samples,'example','FOLLOW')
        self.assertEqual(before,value)
        self.assertTrue(all(abs(v[2]-((p[2]+.1*p[0])))<1e-7 for v,p in zip(result['vertices'],value['realization']['vertices'])))
        mesh=deepcopy(value['realization']);mesh['corner_normals']=[[[0,0,1] for _ in face] for face in mesh['faces']]
        asset=deepcopy(value['asset']);asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh)
        with_normals=realize(record(asset,mesh),part,samples,'example','FOLLOW')
        import math
        normal=with_normals['corner_normals'][0][0];self.assertAlmostEqual(-.1/math.sqrt(1.01),normal[0]);self.assertAlmostEqual(1/math.sqrt(1.01),normal[2])
        stepped=realize(value,{**part,'mode':'STEP'},samples,'example','STEP')
        self.assertTrue(all(abs(v[2]-(p[2]+.2))<1e-7 for v,p in zip(stepped['vertices'],value['realization']['vertices'])))
        bound=assign(fence,part['part_id'],value,slope_mode='FOLLOW');checked(bound,[part]);self.assertEqual('1.3.0',bound['extensions'][KEY]['version'])
        legacy=assign(fence,part['part_id'],value)
        with self.assertRaisesRegex(ValueError,'평평한'):checked(legacy,[part])
        with self.assertRaisesRegex(ValueError,'모드'):checked(bound,[{**part,'mode':'STEP'}])

    def test_slope_binding_survives_import_and_old_reader_is_read_only(self):
        from test_fences import fixture as scene_fixture
        from building_creator.application.commands.fences import propose as create
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        from building_creator.core.fence_assets import KEY
        import subprocess,sys
        from pathlib import Path
        env,city,pid,sid=scene_fixture();q=create(env,city,pid,'CREATE',gate_kind='SWING',site_id=sid,sample=lambda q:q[0]*.05);self.assertFalse(q['blocked'],q['report']['reasons'])
        env=q['environment'];fid=q['report']['fence_id'];part=next(p for p in q['report']['parts'] if p['role']=='PANEL' and max(env.data['fences'][fid]['samples'][p['part_id']])-min(env.data['fences'][fid]['samples'][p['part_id']])>1e-4)
        asset,_=fixture(part['length']);q=propose(env,city,fid,part['part_id'],asset);self.assertFalse(q['blocked'],q['report']['reasons']);env=q['environment']
        owner=env.data['fences'][fid]['owner_id'];bundle=capture(env,city,owner,{})
        imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0]);f=next(iter(imported.data['fences'].values()));self.assertEqual(['FOLLOW'],list(f['extensions'][KEY]['modes'].values()))
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.148.zip'
        r=subprocess.run([sys.executable,'-c',code,str(old)],input=env.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,r.returncode,r.stderr)

    def test_post_and_end_bindings_are_versioned_and_keep_exact_identity(self):
        from test_fences import fixture as scene_fixture,create
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.core.fence_assets import KEY
        from building_creator.generators.environment import EnvironmentGenerator
        import subprocess,sys
        from pathlib import Path
        e,c,p,s=scene_fixture();created=create(e,c,p,s);old=created['environment'];fid=created['report']['fence_id'];prior=old.dumps()
        for role in ('POST','END'):
            part=next(x for x in created['report']['parts'] if x['role']==role);value,_=fixture(part['length'],role)
            q=propose(old,c,fid,part['part_id'],value);self.assertFalse(q['blocked'],q['report']['reasons']);old=q['environment']
            entry=next(x for x in EnvironmentGenerator().generate(old).components if x.geometry_value('fence_part')==part['part_id'])
            self.assertEqual(role,entry.geometry_value('boundary_role'));self.assertEqual('1.2.0',old.data['fences'][fid]['extensions'][KEY]['version'])
        self.assertNotEqual(prior,old.dumps())
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        old_zip=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.147.zip'
        result=subprocess.run([sys.executable,'-c',code,str(old_zip)],input=old.dumps(),text=True,encoding='utf8',capture_output=True)
        self.assertEqual(0,result.returncode,result.stderr)
    def test_shared_panel_requires_all_owners_and_stays_one_component(self):
        from test_shared_fences import fixture as shared_fixture,create
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.generators.environment import EnvironmentGenerator
        env,city,ids=shared_fixture();created=create(env,city,ids);self.assertFalse(created['blocked'],created['report'])
        env=created['environment'];fid=created['report']['fence_id'];part=next(p for p in created['report']['parts'] if p['role']=='PANEL');value,_=fixture(part['length'])
        with self.assertRaisesRegex(ValueError,ids[1]):propose(env,city,fid,part['part_id'],value,confirmed_parcels=ids[:1])
        q=propose(env,city,fid,part['part_id'],value,confirmed_parcels=ids[:2]);self.assertFalse(q['blocked'],q['report']['reasons'])
        plan=EnvironmentGenerator().generate(q['environment']);self.assertEqual(1,sum(e.geometry_value('fence_part')==part['part_id'] for e in plan.components))
        self.assertEqual(env.data['parcels'],q['environment'].data['parcels'])

    def test_assignment_is_authoritative_and_changes_only_selected_plan_component(self):
        from test_fences import fixture as scene_fixture,create
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.core.fence_assets import KEY
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.generators.environment import EnvironmentGenerator
        e,c,p,s=scene_fixture();initial=create(e,c,p,s);self.assertFalse(initial['blocked'])
        old=initial['environment'];part=next(v for v in initial['report']['parts'] if v['role']=='PANEL' and abs(v['length']-2)<1e-4)
        record_value,_=fixture();old_plan=EnvironmentGenerator().generate(old);raw=old.dumps()
        q=propose(old,c,initial['report']['fence_id'],part['part_id'],record_value)
        self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(raw,old.dumps());result=q['environment']
        self.assertEqual('1.35.0',result.data['version']);self.assertEqual(record_value,result.data['fences'][initial['report']['fence_id']]['extensions'][KEY]['panels'][part['part_id']])
        new_plan=EnvironmentGenerator().generate(result);changed=[x for x in new_plan.components if x.component_id not in old_plan.by_id or x.hash!=old_plan.by_id[x.component_id].hash]
        self.assertEqual(1,len(changed));self.assertEqual(part['part_id'],changed[0].geometry_value('fence_part'));self.assertTrue(changed[0].geometry_value('boundary_asset_binding'))
        self.assertEqual(result.dumps(),EnvironmentDocument.loads(result.dumps()).dumps())
        with self.assertRaisesRegex(ValueError,'중복'):propose(result,c,initial['report']['fence_id'],part['part_id'],record_value)
        from building_creator.core.values import new_id
        replacement=deepcopy(record_value['asset']);replacement['asset_id']=new_id('ast')
        second=record(replacement,record_value['realization']);q2=propose(result,c,initial['report']['fence_id'],part['part_id'],second)
        self.assertFalse(q2['blocked'],q2['report']['reasons']);binding=q2['environment'].data['fences'][initial['report']['fence_id']]['extensions'][KEY]
        self.assertEqual([record_value],binding['history'][part['part_id']]);self.assertEqual(second,binding['panels'][part['part_id']])
        reset=propose(q2['environment'],c,initial['report']['fence_id'],part['part_id'],None)
        self.assertFalse(reset['blocked'],reset['report']['reasons']);binding=reset['environment'].data['fences'][initial['report']['fence_id']]['extensions'][KEY]
        self.assertNotIn(part['part_id'],binding['panels']);self.assertEqual([record_value,second],binding['history'][part['part_id']])
        self.assertFalse(next(x for x in EnvironmentGenerator().generate(reset['environment']).components if x.geometry_value('fence_part')==part['part_id']).geometry_value('boundary_asset_binding'))
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        owner=reset['environment'].data['fences'][initial['report']['fence_id']]['owner_id'];bundle=capture(reset['environment'],c,owner,{})
        imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0]);history=next(iter(imported.data['fences'].values()))['extensions'][KEY]['history']
        self.assertEqual([record_value,second],next(iter(history.values())))
        locked=old.edited(lambda d:d['fences'][initial['report']['fence_id']]['edges'][part['edge_id']].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):propose(locked,c,initial['report']['fence_id'],part['part_id'],record_value)
        import subprocess,sys
        from pathlib import Path
        old_zip=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.144.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        run=subprocess.run([sys.executable,'-c',code,str(old_zip)],input=result.dumps(),text=True,encoding='utf8',capture_output=True)
        self.assertEqual(0,run.returncode,run.stderr)
        old_history=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.146.zip'
        run=subprocess.run([sys.executable,'-c',code,str(old_history)],input=q2['environment'].dumps(),text=True,encoding='utf8',capture_output=True)
        self.assertEqual(0,run.returncode,run.stderr)

    def test_exact_panel_and_read_only_inputs(self):
        value,part=fixture();before=deepcopy((value,part));result=panel(value,part)
        self.assertEqual(before,(value,part));self.assertEqual('example-panel',result['part_id'])
        self.assertEqual(2,len(result['port_ids']))

    def test_no_implicit_resize_or_width_overflow(self):
        value,part=fixture()
        with self.assertRaisesRegex(ValueError,'길이'):panel(value,{**part,'length':1.9})
        with self.assertRaisesRegex(ValueError,'높이'):panel(value,{**part,'height':1.0})

    def test_connector_must_match_actual_ends(self):
        value,part=fixture();asset=deepcopy(value['asset']);asset['ports'][1]['transform']['position'][0]=1.9
        with self.assertRaisesRegex(ValueError,'포트'):panel(record(asset,value['realization']),part)
