import unittest
from copy import deepcopy
from test_fences import fixture,create
from test_fence_asset_candidates import fixture as asset_fixture
from building_creator.application.commands.fence_asset_replace import propose
from building_creator.core.fence_archive import KEY,known,retain

class FenceArchiveTests(unittest.TestCase):
    def test_snapshot_is_exact_independent_and_rejects_collisions(self):
        e,c,p,s=fixture();q=create(e,c,p,s);self.assertFalse(q['blocked']);e=q['environment'];fid=q['report']['fence_id']
        part=next(x for x in q['report']['parts'] if x['role']=='PANEL');asset,_=asset_fixture(part['length']);q=propose(e,c,fid,part['part_id'],asset);e=q['environment']
        fence=deepcopy(e.data['fences'][fid]);fence['future']={'opaque':[1,{'value':'preserve'}]};v=deepcopy(e.data['villages'][fence['owner_id']]);prior=deepcopy(fence)
        self.assertEqual(fid,retain(v,fence['owner_id'],fence));self.assertTrue(known(v['extensions'][KEY]));self.assertEqual(prior,v['extensions'][KEY]['fences'][fid])
        fence['future']['opaque'].append(2);self.assertEqual(prior,v['extensions'][KEY]['fences'][fid])
        with self.assertRaisesRegex(ValueError,'이미'):retain(v,prior['owner_id'],prior)
        original=deepcopy(v);v['extensions'][KEY]['unknown']=1
        with self.assertRaisesRegex(ValueError,'지원하지'):retain(v,prior['owner_id'],prior)
        self.assertNotEqual(original,v)
        other=deepcopy(e.data['villages'][prior['owner_id']]);owner='vlg_other'
        with self.assertRaisesRegex(ValueError,'소유자'):retain(other,owner,prior)

    def test_remove_preserves_exact_snapshot_and_prior_reader_is_read_only(self):
        from building_creator.application.commands.fences import propose as edit
        from building_creator.application.commands.village import capture,remove
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.generators.environment import EnvironmentGenerator
        import subprocess,sys
        from pathlib import Path
        e,c,p,s=fixture();q=create(e,c,p,s);e=q['environment'];fid=q['report']['fence_id'];part=next(x for x in q['report']['parts'] if x['role']=='PANEL');asset,_=asset_fixture(part['length'])
        e=propose(e,c,fid,part['part_id'],asset)['environment'];raw=e.dumps();old=deepcopy(e.data['fences'][fid]);q=edit(e,c,p,'REMOVE');self.assertFalse(q['blocked'],q['report']['reasons'])
        after=q['environment'];self.assertEqual(raw,e.dumps());self.assertEqual('1.36.0',after.data['version']);self.assertNotIn(fid,after.data['fences'])
        from building_creator.application.commands.fence_asset_export import capture as capture_assets,capture_retired,validate
        bundle=capture_retired(after,old['owner_id'],fid);self.assertEqual(capture_assets(e,fid),bundle);self.assertEqual(bundle,validate(bundle))
        with self.assertRaises(ValueError):capture_retired(after,'wrong-owner',fid)
        self.assertEqual(old,after.data['villages'][old['owner_id']]['extensions'][KEY]['fences'][fid]);self.assertEqual(after.dumps(),EnvironmentDocument.loads(after.dumps()).dumps())
        from building_creator.core.values import canonical_json
        corrupted=after.to_dict();binding=corrupted['villages'][old['owner_id']]['extensions'][KEY]['fences'][fid]['extensions']['org.buildingcreator.fence_panel_assets'];next(iter(binding['panels'].values()))['realization_sha256']='bad'
        corrupt_raw=canonical_json(corrupted);untrusted=EnvironmentDocument.loads(corrupt_raw);self.assertTrue(untrusted.read_only);self.assertEqual(corrupt_raw,untrusted.dumps())
        self.assertFalse(any(x.geometry_value('fence_id')==fid for x in EnvironmentGenerator().generate(after).components))
        from building_creator.application.commands.fences import restore
        restored=restore(after,c,p,fid);self.assertFalse(restored['blocked'],restored['report']['reasons'])
        self.assertEqual(old,restored['environment'].data['fences'][fid]);self.assertNotIn(KEY,restored['environment'].data['villages'][old['owner_id']]['extensions'])
        with self.assertRaises(ValueError):restore(restored['environment'],c,p,fid)
        changed=after.edited(lambda d:d['parcels'][p]['polygon'][0].__setitem__(0,d['parcels'][p]['polygon'][0][0]+.01))
        blocked=restore(changed,c,p,fid);self.assertTrue(blocked['blocked']);self.assertEqual(changed.dumps(),blocked['environment'].dumps());self.assertIn(fid,changed.data['villages'][old['owner_id']]['extensions'][KEY]['fences'])
        locked=after.edited(lambda d:d['parcels'][p].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):restore(locked,c,p,fid)
        from building_creator.application.commands.village import merge
        from building_creator.core.city import CityDocument
        bundle=capture(after,c,old['owner_id'],{})
        from building_creator.application.commands.village_retired_history import KEY as VILLAGE_HISTORY
        from building_creator.application.commands.village_exact_recovery import prepare as prepare_recovery
        with self.assertRaises(ValueError):remove(after,c,old['owner_id'],True)
        deleted,remaining,_=remove(after,c,old['owner_id'],True,retain_retired=True)
        saved=deleted.data['extensions'][VILLAGE_HISTORY]['villages'][old['owner_id']]
        self.assertEqual([after.data['villages'][old['owner_id']]],list(saved.values()))
        restored_village=prepare_recovery(deleted,remaining,bundle)
        self.assertEqual(after.data['villages'][old['owner_id']]['extensions'][KEY],restored_village['environment'].data['villages'][old['owner_id']]['extensions'][KEY])
        imported,newcity,_,owner=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0])
        archived=imported.data['villages'][owner]['extensions'][KEY]['fences'];self.assertEqual(1,len(archived));newfid,newf=next(iter(archived.items()))
        self.assertNotEqual(fid,newfid);self.assertEqual(owner,newf['owner_id'])
        from building_creator.core.fence_assets import KEY as ASSETS
        self.assertEqual(list(old['extensions'][ASSETS]['panels'].values()),list(newf['extensions'][ASSETS]['panels'].values()))
        result=restore(imported,newcity,newf['parcel_id'],newfid);self.assertFalse(result['blocked'],result['report']['reasons']);self.assertEqual(newf,result['environment'].data['fences'][newfid])
        again=capture(imported,newcity,owner,{});twice,twicecity,_,owner2=merge(EnvironmentDocument(),CityDocument(),again,[200,0,0]);fences2=twice.data['villages'][owner2]['extensions'][KEY]['fences'];fid2,f2=next(iter(fences2.items()))
        self.assertNotIn(fid2,(fid,newfid));self.assertEqual(list(old['extensions'][ASSETS]['panels'].values()),list(f2['extensions'][ASSETS]['panels'].values()))
        self.assertFalse(restore(twice,twicecity,f2['parcel_id'],fid2)['blocked'])
        changed=after.edited(lambda d:d['parcels'][p]['polygon'][0].__setitem__(0,d['parcels'][p]['polygon'][0][0]+.01))
        with self.assertRaisesRegex(ValueError,'경계'):capture(changed,c,old['owner_id'],{})
        with self.assertRaisesRegex(ValueError,'보존된 담장'):remove(after,c,old['owner_id'])
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        oldzip=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.158.zip';run=subprocess.run([sys.executable,'-c',code,str(oldzip)],input=after.dumps(),encoding='utf8',text=True,capture_output=True);self.assertEqual(0,run.returncode,run.stderr)

    def test_shared_asset_fence_requires_all_owners_to_retire_and_restore(self):
        from test_shared_fences import fixture as shared_fixture,create
        from building_creator.application.commands.shared_fences import propose as shared
        from building_creator.application.commands.fences import restore
        e,c,ids=shared_fixture();q=create(e,c,ids);self.assertFalse(q['blocked'],q['report']);e=q['environment'];fid=q['report']['fence_id']
        part=next(x for x in q['report']['parts'] if x['role']=='PANEL');asset,_=asset_fixture(part['length']);q=propose(e,c,fid,part['part_id'],asset,confirmed_parcels=ids[:2]);e=q['environment'];old=deepcopy(e.data['fences'][fid]);raw=e.dumps()
        q=shared(e,c,ids[0],1,ids[1],3,'REMOVE',fence_id=fid,joint_parcel_ids=ids[:1]);self.assertTrue(q['blocked']);self.assertEqual(raw,q['environment'].dumps())
        q=shared(e,c,ids[0],1,ids[1],3,'REMOVE',fence_id=fid,joint_parcel_ids=ids[:2]);self.assertFalse(q['blocked'],q['report']['reasons']);retired=q['environment'];self.assertEqual(old,retired.data['villages'][old['owner_id']]['extensions'][KEY]['fences'][fid])
        with self.assertRaisesRegex(ValueError,'모든 소속'):restore(retired,c,ids[0],fid,confirmed_parcels=ids[:1])
        locked=retired.edited(lambda d:d['parcels'][ids[1]].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):restore(locked,c,ids[0],fid,confirmed_parcels=ids[:2])
        q=restore(retired,c,ids[0],fid,confirmed_parcels=ids[:2]);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(old,q['environment'].data['fences'][fid]);self.assertEqual(2,len(q['report']['references']))
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        bundle=capture(retired,c,old['owner_id'],{});imported,newcity,_,owner=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0]);archive=imported.data['villages'][owner]['extensions'][KEY]['fences'];newfid,newf=next(iter(archive.items()))
        members=[m['parcel_id'] for m in newf['shared']['members']];self.assertEqual(2,len(set(members)));self.assertNotEqual(fid,newfid)
        from building_creator.core.fence_assets import KEY as ASSETS
        self.assertEqual(list(old['extensions'][ASSETS]['panels'].values()),list(newf['extensions'][ASSETS]['panels'].values()))
        restored=restore(imported,newcity,newf['parcel_id'],newfid,confirmed_parcels=members);self.assertFalse(restored['blocked'],restored['report']['reasons'])
        twice_bundle=capture(imported,newcity,owner,{});twice,city2,_,owner2=merge(EnvironmentDocument(),CityDocument(),twice_bundle,[200,0,0]);fences=twice.data['villages'][owner2]['extensions'][KEY]['fences'];fid2,f2=next(iter(fences.items()))
        self.assertNotIn(fid2,(fid,newfid));self.assertFalse(restore(twice,city2,f2['parcel_id'],fid2,confirmed_parcels=[m['parcel_id'] for m in f2['shared']['members']])['blocked'])

    def test_three_member_archive_village_copy_keeps_joint_fence_and_asset(self):
        from test_shared_boundary_topology import SharedBoundaryTopologyTests
        from building_creator.core.shared_boundary_topology import remap
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        from building_creator.core.fences import layout
        from building_creator.application.commands.shared_fences import propose as shared
        from building_creator.application.commands.fences import restore
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.fence_assets import KEY as ASSETS
        source,c,ids,fid,d,results=SharedBoundaryTopologyTests().fixture();remap(source.data,d,{ids[0]:source.data['parcels'][ids[0]]},results,joint_parcel_ids=[ids[1]])
        e=EnvironmentDocument(d);f=e.data['fences'][fid];members=f['shared']['members'];owners=sorted({m['parcel_id'] for m in members});self.assertEqual(3,len(owners))
        part=next(x for x in layout(e.data,f) if x['role']=='PANEL');asset,_=asset_fixture(part['length']);q=propose(e,c,fid,part['part_id'],asset,confirmed_parcels=owners);self.assertFalse(q['blocked'],q['report']['reasons']);e=q['environment'];f=e.data['fences'][fid]
        from building_creator.core.shared_boundary_spans import validate
        rows=validate(e.data,f);by={m['member_id']:m for m in f['shared']['members']};edge=next(iter(f['edges'].values()));a=next(m for m in f['shared']['members'] if m['parcel_id']==f['parcel_id'] and m['points']==edge['points']);b=by[next(r['member_id'] for r in rows if r['side']!=f['shared']['spine']['normal_sign'])];ps=e.data['parcels']
        q=shared(e,c,a['parcel_id'],ps[a['parcel_id']]['point_ids'].index(a['points'][0]),b['parcel_id'],ps[b['parcel_id']]['point_ids'].index(b['points'][0]),'REMOVE',fence_id=fid,joint_parcel_ids=owners);self.assertFalse(q['blocked'],q['report']['reasons']);retired=q['environment']
        bundle=capture(retired,c,f['owner_id'],{});imported,city,_,owner=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0]);newfid,newf=next(iter(imported.data['villages'][owner]['extensions'][KEY]['fences'].items()));newowners=sorted({m['parcel_id'] for m in newf['shared']['members']})
        self.assertEqual(3,len(newowners));self.assertNotEqual(fid,newfid);self.assertEqual(list(f['extensions'][ASSETS]['panels'].values()),list(newf['extensions'][ASSETS]['panels'].values()))
        q=restore(imported,city,newf['parcel_id'],newfid,confirmed_parcels=newowners);self.assertFalse(q['blocked'],q['report']['reasons'])

if __name__=='__main__':unittest.main()
