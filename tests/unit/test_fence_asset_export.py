from copy import deepcopy
import unittest
from test_fences import fixture,create
from test_fence_asset_candidates import fixture as asset_fixture
from building_creator.application.commands.fence_asset_replace import propose
from building_creator.application.commands.fence_asset_export import capture,validate,candidates,select
from building_creator.core.fence_assets import KEY
from building_creator.core.values import digest

class FenceAssetExportTests(unittest.TestCase):
    def test_exact_history_roundtrip_is_observational_and_rejects_tampering(self):
        e,c,p,s=fixture();q=create(e,c,p,s);self.assertFalse(q['blocked']);e=q['environment'];fid=q['report']['fence_id']
        part=next(x for x in q['report']['parts'] if x['role']=='PANEL');value,_=asset_fixture(part['length'])
        q=propose(e,c,fid,part['part_id'],value);e=q['environment'];q=propose(e,c,fid,part['part_id'],None);e=q['environment']
        raw=e.dumps();bundle=capture(e,fid);self.assertEqual(raw,e.dumps());self.assertEqual(bundle,validate(bundle))
        self.assertEqual(e.data['fences'][fid]['extensions'][KEY],bundle['payload']['binding'])
        choice=value['asset']['asset_id']+'@'+value['asset']['version']
        self.assertEqual([value],candidates(e,fid,part['part_id'],bundle))
        self.assertEqual(value,select(e,fid,part['part_id'],bundle,choice))
        target=next(x for x in q['report']['parts'] if x['role']=='PANEL' and x['part_id']!=part['part_id'] and abs(x['length']-part['length'])<1e-6)
        with self.assertRaisesRegex(ValueError,'원본 부품'):candidates(e,fid,target['part_id'],bundle,allow_other=True)
        records=candidates(e,fid,target['part_id'],bundle,allow_other=True,source_part_id=part['part_id'])
        self.assertEqual([value],records)
        reused=propose(e,c,fid,target['part_id'],records[0]);self.assertFalse(reused['blocked'],reused['report']['reasons'])
        self.assertEqual(raw,e.dumps())
        with self.assertRaisesRegex(ValueError,'명시적으로'):select(e,fid,part['part_id'],bundle,'missing@1.0.0')
        with self.assertRaisesRegex(ValueError,'참조'):candidates(e,fid,part['part_id'],{**bundle,'payload':{**bundle['payload'],'owner_id':'wrong'},'sha256':digest({**bundle['payload'],'owner_id':'wrong'})})
        with self.assertRaisesRegex(ValueError,'부품'):candidates(e,fid,'missing',bundle)
        corrupted=deepcopy(bundle);corrupted['payload']['fence_id']='wrong'
        with self.assertRaisesRegex(ValueError,'해시'):validate(corrupted)
        corrupted=deepcopy(bundle);corrupted['payload']['binding']['history'][part['part_id']][0]['realization_sha256']='bad';corrupted['sha256']=digest(corrupted['payload'])
        with self.assertRaisesRegex(ValueError,'해시'):validate(corrupted)
        with self.assertRaises(ValueError):capture(e,'missing')

if __name__=='__main__':unittest.main()
