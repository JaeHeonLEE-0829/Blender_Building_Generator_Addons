import unittest,json,zipfile,types
from pathlib import Path
from copy import deepcopy
from test_yard_topology import YardTopologyTests
from test_yards import SUPPORT
from building_creator.application.commands.yards import propose
from building_creator.core.yards import patches,selected,collection,token
from building_creator.core.environment import EnvironmentDocument

class YardCollectionTests(unittest.TestCase):
    def fixture(self):
        e,c,r,p=YardTopologyTests().fixture()
        y=deepcopy(e.data['parcels'][p]['yard'])
        q=propose(e,c,p,'CREATE',points=[[-22,-12],[-18,-12],[-18,-9],[-22,-9]],surface_triangles=SUPPORT)
        return q['environment'],c,r,p,y,q['report']['yard_id']

    def test_explicit_patch_selection_edits_one_preserves_opaque_other_and_legacy(self):
        e,c,r,p,old,new_id=self.fixture();value=e.data['parcels'][p]['yard'];raw=e.dumps()
        self.assertTrue(collection(value));self.assertEqual(2,len(patches(value)))
        self.assertEqual(old,selected(value,old['yard_id']))
        with self.assertRaisesRegex(ValueError,'명시적으로'):propose(e,c,p,'STYLE',material='rock')
        with self.assertRaisesRegex(ValueError,'소속 필지'):propose(e,c,p,'STYLE',yard_id='yard_missing',material='rock')
        d=propose(e,c,p,'STYLE',yard_id=new_id,material='rock')['environment']
        self.assertEqual(old,selected(d.data['parcels'][p]['yard'],old['yard_id']))
        d=propose(d,c,p,'ADD',yard_id=new_id,index=0,position=[-20,-12],surface_triangles=SUPPORT)['environment']
        self.assertEqual(old,selected(d.data['parcels'][p]['yard'],old['yard_id']))
        d=propose(d,c,p,'REMOVE',yard_id=new_id)['environment'];self.assertTrue(collection(d.data['parcels'][p]['yard']))
        self.assertEqual((old,),patches(d.data['parcels'][p]['yard']));self.assertEqual(raw,e.dumps())
        legacy,c,_,p=YardTopologyTests().fixture();self.assertEqual(legacy.dumps(),EnvironmentDocument.loads(legacy.dumps()).dumps())

    def test_overlap_container_locks_unknown_last_delete_and_old_reader(self):
        e,c,r,p,old,new_id=self.fixture();raw=e.dumps()
        with self.assertRaisesRegex(ValueError,'중첩'):propose(e,c,p,'CREATE',points=old['polygon'],surface_triangles=SUPPORT)
        for flag in ('locked','detached','user_modified','overrides'):
            d=e.edited(lambda v:v['parcels'][p]['yard'].update({flag:True}))
            with self.assertRaises(ValueError):propose(d,c,p,'STYLE',yard_id=new_id,material='rock')
        d=e.edited(lambda v:v['parcels'][p]['yard'].update(extensions={'future':[True,.125]}))
        d=propose(d,c,p,'REMOVE',yard_id=new_id)['environment']
        with self.assertRaisesRegex(ValueError,'미지'):propose(d,c,p,'REMOVE',yard_id=old['yard_id'])
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.56.zip';legacy=types.ModuleType('actual056_environment')
        with zipfile.ZipFile(archive) as z:exec(compile(z.read('building_creator/core/environment.py'),'actual0.8.56environment','exec'),legacy.__dict__)
        reader=legacy.EnvironmentDocument.loads(raw);self.assertTrue(reader.read_only);self.assertEqual(raw,reader.dumps())
        self.assertEqual(raw,e.dumps());self.assertFalse(EnvironmentDocument.loads(raw).read_only)

    def test_multiple_patches_whole_translation_keeps_ids_and_surface_breakpoints(self):
        from building_creator.core.yards import refresh
        e,c,r,p,old,new_id=self.fixture();d=e.to_dict();before=deepcopy(d['parcels'][p]['yard'])
        delta=[.375,-.125];d['parcels'][p]['polygon']=[[x+delta[0],y+delta[1]] for x,y in d['parcels'][p]['polygon']]
        report={'parcel_ids':[p]};refresh(e.data,d,report,moving=[p],delta=delta)
        self.assertEqual(2,len(report['yards']))
        for a,b in zip(patches(before),patches(d['parcels'][p]['yard'])):
            self.assertEqual(a['yard_id'],b['yard_id']);self.assertEqual(a['point_ids'],b['point_ids']);self.assertEqual(a['extensions'],b['extensions'])
            self.assertEqual([[[v[0]+delta[0],v[1]+delta[1],v[2]] for v in t] for t in a['surface']],b['surface']);self.assertEqual(token(d,p),b['support_token'])

    def test_village_multiple_patch_remap_independent_import_and_unknown_data(self):
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        e,c,r,p,old,new_id=self.fixture();vid=e.data['parcels'][p]['owner_id'];bundle=capture(e,c,vid,{})
        a,b,_,first=merge(EnvironmentDocument(),CityDocument(),bundle,[120,0,0])
        d,t,_,second=merge(a,b,bundle,[240,0,0])
        owners={owner:[y for item in d.data['parcels'].values() if item['owner_id']==owner for y in patches(item.get('yard'))] for owner in (first,second)}
        self.assertEqual([2,2],[len(owners[k]) for k in (first,second)])
        self.assertTrue({y['yard_id'] for y in owners[first]}.isdisjoint(y['yard_id'] for y in owners[second]))
        self.assertTrue({v for y in owners[first] for v in y['point_ids']}.isdisjoint(v for y in owners[second] for v in y['point_ids']))
        self.assertEqual(sorted(v['surface_hash'] for v in patches(e.data['parcels'][p]['yard'])),sorted(v['surface_hash'] for v in owners[first]))
        self.assertEqual(old['future'],next(v for v in owners[first] if 'future' in v)['future'])
        self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
