"""Whole-owner deletion uses individual attachment guards before one atomic publication."""
import unittest
from test_facilities import fixture, FLAT
from building_creator.application.commands.facilities import propose
from building_creator.application.commands.village import attachment_targets, capture, merge, remove


class VillageOwnedAttachments(unittest.TestCase):
    def facilities(self):
        e,c,v,r=fixture()
        for position in ((-20,30),(20,30)):
            q=propose(e,c,r,'CREATE',kind='BENCH',position=position,surface_triangles=FLAT)
            self.assertFalse(q['blocked'],q['report'])
            e=q['environment']
        preset=capture(e,c,v,{})
        e,c,_,other=merge(e,c,preset,[200,0,0])
        return e,c,v,other

    def test_only_selected_village_assets_are_retired(self):
        e,c,a,b=self.facilities()
        old=e.dumps(),c.dumps();affected=attachment_targets(e,a)
        self.assertEqual(len(affected['facilities']),2)
        other={k:v for k,v in e.data['facilities'].items() if v['owner_id']==b}
        with self.assertRaisesRegex(ValueError,'생활시설'):remove(e,c,a,True)
        d,t,_=remove(e,c,a,True,remove_owned_attachments=True)
        self.assertEqual(d.data['facilities'],other)
        self.assertEqual(d.data['villages'][b],e.data['villages'][b])
        self.assertEqual(old,(e.dumps(),c.dumps()))

    def test_late_opaque_attachment_rolls_back_earlier_proposals(self):
        e,c,a,_=self.facilities();last=attachment_targets(e,a)['facilities'][-1]
        e=e.edited(lambda d:d['facilities'][last]['extensions'].update(future_data=['unmapped']))
        before=e.dumps(),c.dumps()
        with self.assertRaisesRegex(ValueError,last):
            remove(e,c,a,True,remove_owned_attachments=True)
        self.assertEqual(before,(e.dumps(),c.dumps()))

    def test_regular_fence_and_gate_follow_selected_owner(self):
        from test_fences import fixture,create
        e,c,p,s=fixture();q=create(e,c,p,s);self.assertFalse(q['blocked'],q['report'])
        env=q['environment'];vid=env.data['parcels'][p]['owner_id'];fid=q['report']['fence_id']
        self.assertEqual(attachment_targets(env,vid)['gates'],[env.data['fences'][fid]['gate']['gate_id']])
        result,_,_=remove(env,c,vid,True,remove_owned_attachments=True)
        self.assertNotIn(fid,result.data['fences'])

    def test_shared_fence_requires_explicit_joint_removal(self):
        from test_shared_fences import fixture,create
        e,c,ids=fixture();q=create(e,c,ids);self.assertFalse(q['blocked'],q['report'])
        env=q['environment'];fid=q['report']['fence_id'];owner=env.data['fences'][fid]['owner_id']
        raw=env.dumps()
        with self.assertRaisesRegex(ValueError,fid):remove(env,c,owner,True,remove_owned_attachments=True)
        self.assertEqual(raw,env.dumps())

    def test_implicit_wire_retirement_stays_blocked(self):
        from test_utility_connections import fixture
        from building_creator.core.utility_connections import create
        env,city,ids=fixture();span=create(env.data,ids[0],ids[1],sag=.5)
        def connect(d):
            from building_creator.core.environment import latest_version
            d['version']=latest_version(d['version'],'1.20.0');d.setdefault('utility_spans',{})[span['span_id']]=span
        env=env.edited(connect);owner=env.data['facilities'][ids[0]]['owner_id']
        self.assertEqual(set(attachment_targets(env,owner)['wired']),set(ids[:2]))
        before=env.dumps()
        with self.assertRaisesRegex(ValueError,span['span_id']):
            remove(env,city,owner,True,remove_owned_attachments=True)
        self.assertEqual(env.dumps(),before)
