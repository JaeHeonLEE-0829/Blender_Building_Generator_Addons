import unittest
from copy import deepcopy
from test_shared_fences import fixture,create
from building_creator.core.shared_boundary_spans import upgrade,validate,basis,identity
from building_creator.core.shared_fences import member,adjacency
from building_creator.core.values import new_id


class SharedBoundarySpanTests(unittest.TestCase):
    def test_exact_legacy_basis_and_unknown_values_survive_value_conversion(self):
        e,c,ids=fixture();q=create(e,c,ids);self.assertFalse(q['blocked']);d=q['environment'].to_dict();f=d['fences'][q['report']['fence_id']];f['future']={'opaque':[1,False]};old=deepcopy(f);result=upgrade(d,f)
        self.assertEqual(old,f);self.assertEqual(old['future'],result['future']);self.assertEqual(adjacency(d,old['shared']['members']),basis(d,result));self.assertEqual(2,len(validate(d,result)))
        self.assertEqual([identity(f,m) for m in old['shared']['members']],[m['member_id'] for m in result['shared']['members']])

    def split_values(self):
        from building_creator.application.commands.parcels import edit
        e,c,ids=fixture();q=create(e,c,ids);source=q['environment'];fid=q['report']['fence_id'];old=upgrade(source.data,source.data['fences'][fid])
        empty=source.edited(lambda d:d['fences'].clear());desired,_,report=edit(empty,c,empty.data['parcels'][ids[0]]['region_id'],ids[0],'SPLIT',cut=[[-24,.375],[-8,.375]])
        d=desired.to_dict();members=[];original=old['shared']['members'][0]
        for row in report:
            pid=row['parcel_id']
            if pid not in d['parcels']:continue
            p=d['parcels'][pid]
            for i,(a,b) in enumerate(zip(p['polygon'],p['polygon'][1:]+p['polygon'][:1])):
                if a[0]==b[0]==-8:
                    m=member(d,pid,i);m['member_id']=original['member_id'] if min(a[1],b[1])==-12 else new_id('fmem');members.append(m)
        self.assertEqual(2,len(members));members.sort(key=lambda m:min(q[1] for q in [d['parcels'][m['parcel_id']]['polygon'][d['parcels'][m['parcel_id']]['point_ids'].index(k)] for k in m['points']]))
        result=deepcopy(old);other=deepcopy(old['shared']['members'][1]);result['shared']['members']=[*members,other]
        result['shared']['spine']['start']={'member_id':members[0]['member_id'],'fraction':0};result['shared']['spine']['end']={'member_id':members[1]['member_id'],'fraction':1}
        return source.data,d,old,result

    def test_three_members_partition_one_physical_span_and_order_does_not_change_it(self):
        source,d,old,f=self.split_values();expected=basis(source,old);self.assertEqual(expected,basis(d,f));rows=validate(d,f);self.assertEqual(3,len(rows))
        swapped=deepcopy(f);swapped['shared']['members'].reverse();self.assertEqual(expected,basis(d,swapped));self.assertEqual(sorted(rows,key=lambda r:r['member_id']),sorted(validate(d,swapped),key=lambda r:r['member_id']))

    def test_missing_duplicate_wrong_side_and_broken_endpoint_are_explicit_blocks(self):
        source,d,old,f=self.split_values()
        missing=deepcopy(f);missing['shared']['members'].pop(1)
        with self.assertRaises(ValueError):validate(d,missing)
        duplicate=deepcopy(f);duplicate['shared']['members'].append(deepcopy(duplicate['shared']['members'][0]))
        with self.assertRaises(ValueError):validate(d,duplicate)
        broken=deepcopy(f);broken['shared']['spine']['end']['member_id']=new_id('fmem')
        with self.assertRaises(ValueError):validate(d,broken)
        same=deepcopy(f);same['shared']['members']=[v for v in same['shared']['members'] if v['parcel_id']!=old['shared']['members'][1]['parcel_id']]
        with self.assertRaises(ValueError):validate(d,same)
