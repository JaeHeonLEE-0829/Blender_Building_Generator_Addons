"""Grouping retains one physical fence and its existing parcel/gate references."""
import unittest
from copy import deepcopy
from building_creator.application.commands.village import group_existing
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.fences import layout
from building_creator.core.frames import point
from test_village_group_facilities import ungroup


class VillageGroupFencesTests(unittest.TestCase):
    def check_world_parts(self,old,new,fid):
        a=old.data['fences'][fid]; b=new.data['fences'][fid]
        af=old.data['frames'][a['frame_id']]; bf=new.data['frames'][b['frame_id']]
        before=layout(old.data,a); after=layout(new.data,b)
        self.assertEqual([v['part_id'] for v in before],[v['part_id'] for v in after])
        for x,y in zip(before,after):
            for end in ('a','b'):
                for aa,bb in zip(point(af,x[end]),point(bf,y[end])): self.assertAlmostEqual(aa,bb,places=8)
            for aa,bb in zip(a['samples'][x['part_id']],b['samples'][y['part_id']]):
                self.assertAlmostEqual(aa+af['origin'][2],bb+bf['origin'][2],places=8)

    def test_independent_gate_and_site_preserve_ids_and_world_geometry(self):
        from test_fences import fixture,create
        env,city,pid,sid=fixture(); proposal=create(env,city,pid,sid)
        self.assertFalse(proposal['blocked'],proposal['report'])
        old=ungroup(proposal['environment']); fid=proposal['report']['fence_id']
        old=old.edited(lambda d:d['fences'][fid].update(future={'keep':[1,2]}))
        raw=old.dumps(); gate=deepcopy(old.data['fences'][fid]['gate'])
        grouped,town,owner=group_existing(old,city,'담장 마을',pivot=[7.25,-3.5,1.25])
        self.assertEqual(raw,old.dumps()); self.assertEqual(owner,grouped.data['fences'][fid]['owner_id'])
        self.assertEqual(gate['gate_id'],grouped.data['fences'][fid]['gate']['gate_id'])
        self.assertEqual(gate['site_id'],grouped.data['fences'][fid]['gate']['site_id'])
        self.assertEqual({'keep':[1,2]},grouped.data['fences'][fid]['future'])
        self.check_world_parts(old,grouped,fid)
        self.assertEqual(grouped.dumps(),EnvironmentDocument.loads(grouped.dumps()).dumps())

    def test_two_shared_fences_and_paved_yards_keep_one_physical_authority(self):
        from test_shared_fences import fixture,create
        from building_creator.application.commands.yards import propose as yard
        env,city,ids=fixture()
        for i in (0,1):
            q=create(env,city,ids,i); self.assertFalse(q['blocked'],q['report']); env=q['environment']
        ground=[[[-40,-40,0],[40,-40,0],[40,40,0]],[[-40,-40,0],[40,40,0],[-40,40,0]]]
        q=yard(env,city,ids[0],'CREATE',points=[[-22,-8],[-18,-8],[-18,-4],[-22,-4]],surface_triangles=ground)
        self.assertFalse(q['blocked'],q['report']); old=ungroup(q['environment']); raw=old.dumps()
        grouped,_,owner=group_existing(old,city,'공유 담장',pivot=[7.25,-3.5,1.25])
        self.assertEqual(raw,old.dumps()); self.assertEqual(set(old.data['fences']),set(grouped.data['fences']))
        for fid,fence in grouped.data['fences'].items():
            self.assertEqual(owner,fence['owner_id']); self.check_world_parts(old,grouped,fid)
            self.assertEqual([m['parcel_id'] for m in old.data['fences'][fid]['shared']['members']],
                             [m['parcel_id'] for m in fence['shared']['members']])
        a=old.data['parcels'][ids[0]]['yard'];b=grouped.data['parcels'][ids[0]]['yard']
        self.assertEqual(a['yard_id'],b['yard_id']); self.assertEqual(a['point_ids'],b['point_ids'])

    def test_locked_fence_or_edge_blocks_without_changing_raw_document(self):
        from test_fences import fixture,create
        env,city,pid,sid=fixture(); q=create(env,city,pid,sid); env=ungroup(q['environment']); fid=q['report']['fence_id']
        edge=next(iter(env.data['fences'][fid]['edges']))
        for mutate in (lambda d:d['fences'][fid].update(locked=True),
                       lambda d:d['fences'][fid]['edges'][edge].update(user_modified=True),
                       lambda d:d['fences'][fid].update(attachments={'unknown':{'keep':1}})):
            candidate=env.edited(mutate);raw=candidate.dumps()
            with self.assertRaises(ValueError):group_existing(candidate,city,'blocked',pivot=[7,3,1])
            self.assertEqual(raw,candidate.dumps())


if __name__=='__main__':unittest.main()
