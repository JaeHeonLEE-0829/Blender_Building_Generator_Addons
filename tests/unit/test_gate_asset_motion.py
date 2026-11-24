from copy import deepcopy
import math
import unittest

from test_assets_sdk import asset_document
from test_material_resources import graph
from building_creator.assets.spatial import template
from building_creator.application.commands.material_resources import record as material_record,ASSET_KEY,CAPABILITY
from building_creator.application.commands.village_assets import record
from building_creator.core.gate_asset_motion import KEY,sweep
from building_creator.generators.geometry import box,combine


def fixture(kind,length=3.):
    asset=asset_document('user-gate');asset['semantic']='BOUNDARY.'+kind;shape=template(asset['asset_id'],asset['semantic'],[length,.12,1.2])
    asset.update(anchors=shape['anchors'],ports=shape['ports'],clearance=shape['clearance']);asset['compatibility']['size_range']=shape['size_range'];asset['compatibility']['required_capabilities']=[CAPABILITY]
    pieces=[box((length/2,.12,1.2),(length/4,0,.6),'body'),box((length/2,.12,1.2),(3*length/4,0,.6),'body')] if kind=='SWING' else [box((length,.12,1.2),(length/2,0,.6),'body')]
    mesh=combine(pieces);mesh['kind']='MESH';mat=material_record(graph());mesh['material_resources']={'body':mat['sha256']};asset['extensions'][ASSET_KEY]={mat['sha256']:mat}
    asset['extensions'][KEY]={'version':'1.0.0','groups':(['LEFT']*len(pieces[0]['vertices'])+['RIGHT']*len(pieces[1]['vertices']) if kind=='SWING' else ['SLIDE']*len(mesh['vertices']))}
    asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh)
    return record(asset,mesh)


class GateMotionTests(unittest.TestCase):
    def test_open_gate_rejects_obstructed_access_without_changing_document(self):
        from test_fences import fixture as scene_fixture
        from building_creator.application.commands.fences import propose as fence
        from building_creator.application.commands.fence_asset_replace import propose
        env,city,pid,sid=scene_fixture();q=fence(env,city,pid,'CREATE',gate_kind='SWING',gate_width=2.1,site_id=sid,sample=lambda q:0);self.assertFalse(q['blocked'],q['report']['reasons'])
        env=q['environment'];fid=q['report']['fence_id'];gate=next(p for p in q['report']['parts'] if p['role']=='SWING');before=env.dumps()
        with self.assertRaisesRegex(ValueError,'통과 공간'):propose(env,city,fid,gate['part_id'],fixture('SWING',2.1))
        self.assertEqual(before,env.dumps())
    def test_gate_asset_uses_actual_protected_entry_and_import_mapping(self):
        from test_fences import fixture as scene_fixture
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        from building_creator.core.fence_assets import KEY as FENCE_KEY
        from building_creator.generators.environment import EnvironmentGenerator
        import subprocess,sys
        from pathlib import Path
        for kind in ('SWING','SLIDE'):
            env,city,pid,sid=scene_fixture()
            from building_creator.application.commands.fences import propose as fence
            q=fence(env,city,pid,'CREATE',gate_kind=kind,site_id=sid,sample=lambda q:0);self.assertFalse(q['blocked'],q['report']['reasons']);env=q['environment'];fid=q['report']['fence_id'];gate=next(p for p in q['report']['parts'] if p['role']==kind)
            value=fixture(kind);before=env.dumps();q=propose(env,city,fid,gate['part_id'],value);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(before,env.dumps());env=q['environment']
            self.assertEqual('1.5.0',env.data['fences'][fid]['extensions'][FENCE_KEY]['version'])
            result=next(x for x in EnvironmentGenerator().generate(env).components if x.geometry_value('fence_part')==gate['part_id']);self.assertEqual(kind,result.geometry_value('boundary_role'))
            bundle=capture(env,city,env.data['fences'][fid]['owner_id'],{});imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0]);f=next(iter(imported.data['fences'].values()));self.assertEqual(value,next(iter(f['extensions'][FENCE_KEY]['panels'].values())))
            code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
            old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.152.zip';r=subprocess.run([sys.executable,'-c',code,str(old)],input=env.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,r.returncode,r.stderr)
    def test_swept_bounds_enclose_all_sampled_swing_positions(self):
        value=fixture('SWING');before=deepcopy(value)
        for sign in (-1,1):
            bounds=sweep(value,3,'SWING',sign)['bounds']
            for (x,y,z),group in zip(value['realization']['vertices'],value['asset']['extensions'][KEY]['groups']):
                pivot=0 if group=='LEFT' else 3;direction=sign if group=='LEFT' else -sign
                for index in range(101):
                    t=direction*math.pi*.5*index/100;c,s=math.cos(t),math.sin(t);point=[pivot+c*(x-pivot)-s*y,s*(x-pivot)+c*y,z]
                    self.assertTrue(all(bounds[0][i]-1e-9<=point[i]<=bounds[1][i]+1e-9 for i in range(3)))
        self.assertEqual(before,value)

    def test_slide_endpoints_and_cross_group_faces_rejected(self):
        value=fixture('SLIDE');bounds=sweep(value,3,'SLIDE',1)['bounds'];self.assertAlmostEqual(6.15,bounds[1][0])
        value=fixture('SWING');asset=deepcopy(value['asset']);asset['extensions'][KEY]['groups'][0]='RIGHT'
        with self.assertRaisesRegex(ValueError,'면'):sweep(record(asset,value['realization']),3,'SWING',1)
