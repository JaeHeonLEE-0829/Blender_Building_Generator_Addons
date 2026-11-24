"""Internal scene-owned wires follow one explicitly moved village."""
import unittest
from copy import deepcopy
from test_utility_connections import fixture
from test_utility_document import document
from building_creator.application.commands.village import transform,remove
from building_creator.core.utility_connections import create,layout
from building_creator.core.frames import point


class VillageUtilityMove(unittest.TestCase):
    def setUp(self):
        e,self.city,ids=fixture();self.vid=next(iter(e.data['villages']))
        self.span=create(e.data,*ids);self.env=document(e,[self.span]);self.sid=self.span['span_id']

    def test_internal_wire_keeps_ids_local_shape_and_unrelated_data(self):
        before=self.env.dumps();old=layout(self.env.data,self.span)
        changed=transform(self.env,self.vid,[17.25,28.5,1.25],.25)
        self.assertEqual(before,self.env.dumps());value=changed.data['utility_spans'][self.sid]
        self.assertEqual(self.span['channels'],value['channels']);self.assertEqual(self.span['scope'],value['scope'])
        self.assertEqual(self.span['span_id'],value['span_id']);self.assertEqual(self.span['sag'],value['sag'])
        self.assertEqual(self.env.data['facilities'],changed.data['facilities'])
        self.assertEqual([x['points'] for x in old],[x['points'] for x in layout(changed.data,value)])
        self.assertNotEqual(point(old[0]['frame'],old[0]['points'][0]),point(layout(changed.data,value)[0]['frame'],old[0]['points'][0]))
        self.assertEqual([e['frame'] for e in value['endpoint_binding']],[{'origin':[17.25,28.5,1.25],'yaw':.25,'scale':1}]*2)

    def test_exact_recovery_restores_internal_wire_and_pole_ids(self):
        from building_creator.application.commands.village import capture
        from building_creator.application.commands.village_exact_recovery import prepare
        preset=capture(self.env,self.city,self.vid,{},include_connections=True)
        removed,town,_=remove(self.env,self.city,self.vid,True,remove_internal_utility=True)
        before=(removed.dumps(),town.dumps());q=prepare(removed,town,preset)
        self.assertEqual(before,(removed.dumps(),town.dumps()))
        self.assertEqual(self.env.data['utility_spans'],q['environment'].data['utility_spans'])
        self.assertEqual(self.env.data['facilities'],q['environment'].data['facilities'])
        with self.assertRaisesRegex(ValueError,'이미 사용'):prepare(self.env,self.city,preset)

    def test_locked_detached_and_opaque_spans_are_blocked_without_mutation(self):
        for fields in ({'locked':True},{'detached':True},{'user_modified':True},{'attachments':[{'keep':'value'}]},{'future_extension':{'keep':[1,2]}}):
            with self.subTest(fields=fields):
                altered=self.env.edited(lambda d:d['utility_spans'][self.sid].update(deepcopy(fields)));raw=altered.dumps()
                with self.assertRaisesRegex(ValueError,self.sid):transform(altered,self.vid,[5,0,0],0)
                self.assertEqual(raw,altered.dumps())

    def test_delete_requires_opt_in_and_reuses_protection_rules(self):
        before=self.env.dumps();city_before=self.city.dumps()
        with self.assertRaisesRegex(ValueError,self.sid):remove(self.env,self.city,self.vid,True)
        desired,town,_=remove(self.env,self.city,self.vid,True,remove_internal_utility=True)
        self.assertEqual(before,self.env.dumps());self.assertEqual(city_before,self.city.dumps())
        self.assertNotIn(self.vid,desired.data['villages']);self.assertFalse(desired.data['utility_spans'])
        self.assertFalse(desired.data['facilities']);self.assertEqual({},town.data['placements'])
        for target,fields in (('span',{'locked':True}),('span',{'extensions':{'future':1}}),('pole',{'attachments':[{'keep':'x'}]}),('pole',{'user_modified':True})):
            with self.subTest(target=target,fields=fields):
                fid=self.span['source_facility_id']
                changed=self.env.edited(lambda d:d['utility_spans'][self.sid].update(deepcopy(fields)) if target=='span' else d['facilities'][fid].update(deepcopy(fields)))
                raw=changed.dumps()
                with self.assertRaises(ValueError):remove(changed,self.city,self.vid,True,remove_internal_utility=True)
                self.assertEqual(raw,changed.dumps())
        with self.assertRaises(ValueError):remove(self.env,self.city,self.vid,True,remove_internal_utility='yes')

    def test_opt_in_never_removes_cross_village_wire(self):
        from test_intervillage_utility import two_villages
        env,city,villages,_,source,target=two_villages()
        span=create(env.data,source,target,allow_cross_village=True);linked=document(env,[span]);raw=linked.dumps()
        for vid in villages:
            with self.subTest(village=vid),self.assertRaisesRegex(ValueError,span['span_id']):
                remove(linked,city,vid,True,remove_internal_utility=True)
            self.assertEqual(raw,linked.dumps())

    def test_explicit_cross_disconnect_preserves_other_village_and_its_pole(self):
        from test_intervillage_utility import two_villages
        from building_creator.application.commands.facilities import propose
        env,city,villages,ground,source,target=two_villages()
        span=create(env.data,source,target,allow_cross_village=True);linked=document(env,[span]);vid=villages[0]
        for fid,facility in list(linked.data['facilities'].items()):
            if facility['owner_id']==vid and fid!=source:
                q=propose(linked,city,facility['region_id'],'REMOVE',facility_id=fid)
                self.assertFalse(q['blocked'],q['report']);linked=q['environment']
        raw=linked.dumps();other=deepcopy(linked.data['facilities'][target]);other_village=deepcopy(linked.data['villages'][villages[1]])
        for kwargs in ({},{'remove_internal_utility':True},{'disconnect_cross_utility':True}):
            with self.subTest(options=kwargs),self.assertRaisesRegex(ValueError,span['span_id']):remove(linked,city,vid,True,**kwargs)
        desired,town,_=remove(linked,city,vid,True,remove_internal_utility=True,disconnect_cross_utility=True)
        self.assertEqual(raw,linked.dumps());self.assertNotIn(vid,desired.data['villages'])
        self.assertNotIn(span['span_id'],desired.data['utility_spans']);self.assertNotIn(source,desired.data['facilities'])
        self.assertEqual(other,desired.data['facilities'][target]);self.assertEqual(other_village,desired.data['villages'][villages[1]])
        self.assertEqual(linked.data['grounds'][ground],desired.data['grounds'][ground])
        for key in ('designs','placements','extensions'):self.assertEqual(city.data[key],town.data[key])
        from building_creator.application.commands.utility_connections import HISTORY,propose as wires
        retained,_,_=remove(linked,city,vid,True,remove_internal_utility=True,disconnect_cross_utility=True,retain_utility=True)
        self.assertEqual(span,retained.data['extensions'][HISTORY]['retired'][span['span_id']]);self.assertEqual(other,retained.data['facilities'][target])
        self.assertTrue(wires(retained,city,'RESTORE',span_id=span['span_id'])['blocked'])
        with self.assertRaises(ValueError):remove(linked,city,vid,True,remove_internal_utility=True,disconnect_cross_utility=True,retain_utility='yes')
        locked=linked.edited(lambda d:d['facilities'][target].update(locked=True));before=locked.dumps()
        with self.assertRaisesRegex(ValueError,target):remove(locked,city,vid,True,remove_internal_utility=True,disconnect_cross_utility=True)
        self.assertEqual(before,locked.dumps())
