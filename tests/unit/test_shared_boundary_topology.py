import unittest
from copy import deepcopy
from test_shared_fences import fixture,create
from building_creator.application.commands.parcels import edit
from building_creator.core.shared_boundary_topology import remap
from building_creator.core.shared_boundary_spans import validate,basis
from building_creator.core.shared_fences import adjacency
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import canonical_json
from building_creator.generators.environment import EnvironmentGenerator


class SharedBoundaryTopologyTests(unittest.TestCase):
    def fixture(self):
        e,c,ids=fixture();q=create(e,c,ids);self.assertFalse(q['blocked']);source=q['environment'];fid=q['report']['fence_id']
        # Prepare only parcel-result values through the existing geometry
        # command. Production command orchestration will own joint selection.
        bare=source.edited(lambda d:d['fences'].clear());desired,_,report=edit(bare,c,bare.data['parcels'][ids[0]]['region_id'],ids[0],'SPLIT',cut=[[-24,.375],[-8,.375]])
        results=[r['parcel_id'] for r in report if r['after']]
        return source,c,ids,fid,desired.to_dict(),results

    def test_explicit_neighbor_cut_keeps_one_fence_ID_all_physical_parts_and_payloads(self):
        source,c,ids,fid,d,results=self.fixture();before=source.dumps();q=remap(source.data,d,{ids[0]:source.data['parcels'][ids[0]]},results,joint_parcel_ids=[ids[1]])
        desired=EnvironmentDocument(d);self.assertEqual('1.27.0',d['version']);self.assertEqual(1,len(d['fences']));f=d['fences'][fid];self.assertEqual(3,len(validate(d,f)))
        self.assertEqual(adjacency(source.data,source.data['fences'][fid]['shared']['members']),basis(d,f))
        old=EnvironmentGenerator().generate(source);new=EnvironmentGenerator().generate(desired)
        a={v.component_id:v.payload_json for v in old.components if v.component['semantic'].startswith('fence:')};b={v.component_id:v.payload_json for v in new.components if v.component['semantic'].startswith('fence:')};self.assertEqual(a,b)
        self.assertTrue(all(v['retained_exact_geometry'] for v in q['parts']));self.assertEqual(source.data['parcels'][ids[1]],d['parcels'][ids[1]]);self.assertEqual(before,source.dumps());self.assertEqual(desired.dumps(),EnvironmentDocument.loads(desired.dumps()).dumps())
        permuted=desired.edited(lambda data:data['fences'][fid]['shared']['members'].reverse())
        self.assertEqual(b,{v.component_id:v.payload_json for v in EnvironmentGenerator().generate(permuted).components if v.component['semantic'].startswith('fence:')})

    def test_missing_neighbor_lock_and_opaque_member_do_not_mutate_values(self):
        source,c,ids,fid,d,results=self.fixture();snapshot=canonical_json(d)
        with self.assertRaisesRegex(ValueError,ids[1]):remap(source.data,d,{ids[0]:source.data['parcels'][ids[0]]},results)
        self.assertEqual(snapshot,canonical_json(d))
        for target in ('parcel','member','opaque'):
            before=source.to_dict()
            if target=='parcel':before['parcels'][ids[1]]['locked']=True
            elif target=='member':before['fences'][fid]['shared']['members'][0]['locked']=True
            else:before['fences'][fid]['shared']['members'][0]['future']={'keep':[1,False]}
            trial=deepcopy(d)
            with self.assertRaises(ValueError):remap(before,trial,{ids[0]:before['parcels'][ids[0]]},results,joint_parcel_ids=[ids[1]])
            self.assertEqual(snapshot,canonical_json(trial))

    def test_merge_back_keeps_same_one_physical_wall_and_existing_member_IDs(self):
        source,c,ids,fid,d,results=self.fixture();remap(source.data,d,{ids[0]:source.data['parcels'][ids[0]]},results,joint_parcel_ids=[ids[1]]);first=EnvironmentDocument(d);old_ids={m['member_id'] for m in d['fences'][fid]['shared']['members']}
        bare=first.edited(lambda d:d['fences'].clear());merged,_,report=edit(bare,c,bare.data['parcels'][ids[0]]['region_id'],results[0],'MERGE',merge_id=results[1]);trial=merged.to_dict();keys=[v['parcel_id'] for v in report if v['after']]
        q=remap(first.data,trial,{pid:first.data['parcels'][pid] for pid in results},keys,joint_parcel_ids=[ids[1]]);final=EnvironmentDocument(trial)
        self.assertEqual(1,len(final.data['fences']));self.assertTrue({m['member_id'] for m in final.data['fences'][fid]['shared']['members']}.issubset(old_ids));self.assertTrue(all(v['retained_exact_geometry'] for v in q['parts']))
        before={v.component_id:v.payload_json for v in EnvironmentGenerator().generate(first).components if v.component['semantic'].startswith('fence:')};after={v.component_id:v.payload_json for v in EnvironmentGenerator().generate(final).components if v.component['semantic'].startswith('fence:')};self.assertEqual(before,after)

    def test_existing_public_command_requires_explicit_neighbor_and_preserves_it(self):
        source,c,ids,fid,unused,keys=self.fixture();raw=source.dumps();r=source.data['parcels'][ids[0]]['region_id']
        with self.assertRaisesRegex(ValueError,ids[1]):edit(source,c,r,ids[0],'SPLIT',cut=[[-24,.375],[-8,.375]])
        d,t,report=edit(source,c,r,ids[0],'SPLIT',cut=[[-24,.375],[-8,.375]],joint_parcel_ids=[ids[1]])
        self.assertEqual(raw,source.dumps());self.assertEqual(c.dumps(),t.dumps());self.assertEqual(source.data['parcels'][ids[1]],d.data['parcels'][ids[1]])
        neighbor=next(v for v in report if v['parcel_id']==ids[1]);self.assertEqual('REFERENCE',neighbor['action']);self.assertEqual(neighbor['before'],neighbor['after']);self.assertEqual(3,len(d.data['fences'][fid]['shared']['members']))

    def test_explicit_mapping_also_keeps_independent_fence_and_external_join_mapping(self):
        from building_creator.application.commands.fences import propose
        source,c,ids,fid,unused,keys=self.fixture();q=propose(source,c,ids[0],'CREATE',omitted=True,sample=lambda q:0);self.assertFalse(q['blocked']);e=q['environment']
        for edge in (0,2,3):
            q=propose(e,c,ids[0],'EDIT',scope='EDGE',edge=edge,gate_kind='KEEP',sample=lambda q:0);self.assertFalse(q['blocked'],q['report']);e=q['environment']
        d,t,report=edit(e,c,e.data['parcels'][ids[0]]['region_id'],ids[0],'SPLIT',cut=[[-24,.375],[-8,.375]],joint_parcel_ids=[ids[1]],sample=lambda f,q:0)
        self.assertEqual(3,len(d.data['fences']));self.assertEqual(1,sum(bool(f.get('shared')) for f in d.data['fences'].values()))
        change=report[0]['attachment_changes'];self.assertTrue(change['shared_correspondence']);self.assertTrue(change['boundary_joins']);EnvironmentGenerator().generate(d)

    def test_bundle_imports_keep_spine_refs_and_independent_member_IDs(self):
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        source,c,ids,fid,d,keys=self.fixture();remap(source.data,d,{ids[0]:source.data['parcels'][ids[0]]},keys,joint_parcel_ids=[ids[1]]);e=EnvironmentDocument(d);owner=e.data['parcels'][ids[0]]['owner_id'];preset=capture(e,c,owner,{})
        a,ac,_,_=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0]);b,bc,_,_=merge(a,ac,preset,[200,0,0]);groups=[]
        for vid in b.data['villages']:
            members={m['member_id'] for f in b.data['fences'].values() if f['owner_id']==vid for m in f['shared']['members']};groups.append(members)
        self.assertTrue(groups[0].isdisjoint(groups[1]));self.assertTrue(all(len(v)==3 for v in groups));EnvironmentGenerator().generate(b)

    def test_existing_fence_edit_requires_all_members_and_keeps_partial_spine(self):
        from building_creator.application.commands.shared_fences import propose
        from building_creator.core.fences import layout
        source,c,ids,fid,d,keys=self.fixture();remap(source.data,d,{ids[0]:source.data['parcels'][ids[0]]},keys,joint_parcel_ids=[ids[1]]);e=EnvironmentDocument(d);f=e.data['fences'][fid];members=f['shared']['members'];a=next(m for m in members if m['parcel_id']==f['parcel_id']);b=next(m for m in members if m['parcel_id']==ids[1]);p=e.data['parcels'];args=(a['parcel_id'],p[a['parcel_id']]['point_ids'].index(a['points'][0]),b['parcel_id'],p[b['parcel_id']]['point_ids'].index(b['points'][0]),'EDIT')
        blocked=propose(e,c,*args,fence_id=fid,height=1.5,sample=lambda q:0);self.assertTrue(blocked['blocked']);self.assertTrue(any('모든 필지' in reason for reason in blocked['report']['reasons']))
        all_ids=sorted({m['parcel_id'] for m in members});raw=e.dumps();q=propose(e,c,*args,fence_id=fid,height=1.5,kit='WOOD',sample=lambda q:0,joint_parcel_ids=all_ids);self.assertFalse(q['blocked'],q['report']);self.assertEqual(raw,e.dumps());self.assertEqual(f['shared'],q['environment'].data['fences'][fid]['shared'])
        self.assertEqual({v['part_id'] for v in layout(e.data,f)},{v['part_id'] for v in q['report']['parts']});self.assertEqual(e.data['parcels'],q['environment'].data['parcels'])
        protected=e.edited(lambda data:data['parcels'][all_ids[-1]].update(locked=True));bad=propose(protected,c,*args,fence_id=fid,height=1.5,sample=lambda q:0,joint_parcel_ids=all_ids);self.assertTrue(bad['blocked'])
