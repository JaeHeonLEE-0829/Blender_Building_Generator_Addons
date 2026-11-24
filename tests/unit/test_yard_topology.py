import unittest
from copy import deepcopy
from test_parcels import fixture,create
from test_yards import SUPPORT
from building_creator.application.commands.yards import propose
from building_creator.application.commands.parcels import edit
from building_creator.core.yards import token
from building_creator.core.frames import point
from building_creator.generators.environment import EnvironmentGenerator


class YardTopologyTests(unittest.TestCase):
    def fixture(self,patch=None):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r,[[-24,-20],[0,-20],[0,10],[-24,10]],'POLYGON')
        patch=patch or [[-22,5],[-18,5],[-18,8],[-22,8]]
        e=propose(e,c,p,'CREATE',points=patch,surface_triangles=SUPPORT)['environment']
        e=e.edited(lambda d:d['parcels'][p]['yard'].update(future={'opaque':[1,.125,'keep']},extensions={'custom':{'literal':True}}))
        return e,c,r,p

    def test_whole_patch_and_stable_geometry_ids_follow_unique_child_and_merge_back(self):
        e,c,r,p=self.fixture();raw=e.dumps();old=deepcopy(e.data['parcels'][p]['yard']);before=EnvironmentGenerator().generate(e)
        d,t,report=edit(e,c,r,p,'SPLIT',cut=[[-24,0],[0,0]])
        owners=[pid for pid,parcel in d.data['parcels'].items() if parcel.get('yard')]
        self.assertEqual(1,len(owners));target=owners[0]
        self.assertEqual(1,len(report[0]['yard_changes']));self.assertEqual(target,report[0]['yard_changes'][0]['after_parcel_id'])
        actual=deepcopy(d.data['parcels'][target]['yard']);self.assertEqual(token(d.data,target),actual.pop('support_token'))
        expected=deepcopy(old);expected.pop('support_token');self.assertEqual(expected,actual)
        after=EnvironmentGenerator().generate(d);semantic='yard:'+old['yard_id'];a=next(x for x in before.components if x.component['semantic']==semantic);b=next(x for x in after.components if x.component['semantic']==semantic)
        self.assertEqual(a.component_id,b.component_id);self.assertEqual(a.payload_json,b.payload_json)
        other=next(k for k in d.data['parcels'] if k!=p);merged,_,rep=edit(d,t,r,p,'MERGE',merge_id=other)
        restored=deepcopy(merged.data['parcels'][p]['yard']);restored.pop('support_token');self.assertEqual(expected,restored)
        self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),t.dumps());self.assertEqual(1,len(rep[0]['yard_changes']))

    def test_cut_through_yard_and_locked_modified_unknown_yards_are_explicit_blocks(self):
        e,c,r,p=self.fixture();raw=e.dumps()
        with self.assertRaisesRegex(ValueError,'미지'):edit(e,c,r,p,'SPLIT',cut=[[-24,6],[0,6]])
        for flag in ('locked','detached','user_modified','overrides'):
            d=e.edited(lambda v:v['parcels'][p]['yard'].update({flag:True}))
            with self.assertRaisesRegex(ValueError,'마당'):edit(d,c,r,p,'SPLIT',cut=[[-24,0],[0,0]])
        self.assertEqual(raw,e.dumps())

    def test_two_yards_merge_and_split_again_without_silent_overwrite(self):
        from test_shared_fences import fixture as adjacent
        e,c,ids=adjacent()
        for pid,patch in zip(ids,([[-22,-8],[-18,-8],[-18,-4],[-22,-4]],[[-6,-8],[-2,-8],[-2,-4],[-6,-4]])):
            e=propose(e,c,pid,'CREATE',points=patch,surface_triangles=SUPPORT)['environment']
        raw=e.dumps();old={p:e.data['parcels'][p]['yard'] for p in ids[:2]}
        r=e.data['parcels'][ids[0]]['region_id'];merged,_,report=edit(e,c,r,ids[0],'MERGE',merge_id=ids[1])
        from building_creator.core.yards import patches
        self.assertEqual('1.25.0',merged.data['version']);self.assertEqual(2,len(report[0]['yard_changes']))
        self.assertEqual({v['yard_id'] for v in old.values()},{v['yard_id'] for v in patches(merged.data['parcels'][ids[0]]['yard'])})
        old_entries={v.component_id:v.payload_json for v in EnvironmentGenerator().generate(e).components if v.component['semantic'].startswith('yard:')}
        self.assertEqual(old_entries,{v.component_id:v.payload_json for v in EnvironmentGenerator().generate(merged).components if v.component['semantic'].startswith('yard:')})
        split,_,_=edit(merged,c,r,ids[0],'SPLIT',cut=[[-8,-12],[-8,12]])
        actual=[y for p in split.data['parcels'].values() for y in patches(p.get('yard'))]
        self.assertEqual(2,len(actual))
        for y in actual:
            original=next(v for v in old.values() if v['yard_id']==y['yard_id']);self.assertEqual({k:v for k,v in original.items() if k!='support_token'},{k:v for k,v in y.items() if k!='support_token'})
        self.assertEqual(raw,e.dumps())

    def test_whole_patch_mapping_preserves_rotated_owner_frame_and_saved_document(self):
        from building_creator.core.environment import EnvironmentDocument
        e,c,r,p=self.fixture();fid=e.data['parcels'][p]['frame_id']
        # Explicit test preparation of a distinct frame; local patch and measured
        # support values do not move within it or get reinterpreted as world XY.
        e=e.edited(lambda d:d['frames'][fid].update(origin=[230,-31,4],yaw=.37))
        # Physical dependencies use the same owner frame; token is refreshed only
        # in test setup, before the actual topology operation under test.
        e=e.edited(lambda d:d['parcels'][p]['yard'].update(support_token=token(d,p)))
        frame=e.data['frames'][fid];cut=[point(frame,q) for q in [[-24,0],[0,0]]]
        d,_,_=edit(e,c,r,p,'SPLIT',cut=cut);raw=d.dumps();loaded=EnvironmentDocument.loads(raw)
        self.assertEqual(raw,loaded.dumps());self.assertEqual(e.data['frames'],loaded.data['frames'])
        old=e.data['parcels'][p]['yard'];found=[x['yard'] for x in loaded.data['parcels'].values() if x.get('yard')]
        self.assertEqual(1,len(found));self.assertEqual(old['yard_id'],found[0]['yard_id']);self.assertEqual(old['surface'],found[0]['surface']);self.assertEqual(old['point_ids'],found[0]['point_ids'])
