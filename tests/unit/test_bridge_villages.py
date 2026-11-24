from copy import deepcopy
import math
import unittest

from test_bridges import road_fixture
from building_creator.application.commands.village import group_existing,transform,capture,merge,remove
from building_creator.application.commands.village_bridges import refresh
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.frames import point
from building_creator.core.bridges import shape
from building_creator.generators.bridges import geometry
from building_creator.generators.environment import EnvironmentGenerator


def scene_owned():
    d,b,_=road_fixture();owner=d['environment_id'];d['villages']={}
    d['bridges'][b['bridge_id']]['extensions']={'future':{'keep':[1,False,'authored']}}
    for frame in d['frames'].values():frame['owner_id']=owner
    for category in ('grounds','regions','roads','sites','water_nodes','water_edges','parcels','facilities','vegetation','bridges'):
        for v in d.get(category,{}).values():v['owner_id']=owner
    refresh(d)
    return EnvironmentDocument(d),CityDocument().edited(lambda x:x.update(version='1.2.0')),b['bridge_id']


class BridgeVillageTests(unittest.TestCase):
    def test_group_and_decimal_frame_move_preserve_authored_foundations_and_mesh_shape(self):
        env,city,bid=scene_owned();raw=env.dumps();original=env.to_dict()['bridges'][bid];before=geometry(env.data,original)
        grouped,town,vid=group_existing(env,city,'Bridge village',[1.25,-2.75,.7]);b=grouped.to_dict()['bridges'][bid];frame=grouped.data['frames'][b['frame_id']]
        self.assertEqual(original['point_ids'],b['point_ids']);self.assertEqual(original['extensions'],b['extensions']);self.assertEqual(shape(original)['part_ids'],shape(b)['part_ids'])
        after=geometry(grouped.data,b)
        for old,new in zip(before,after):
            self.assertEqual(old['part_id'],new['part_id'])
            for p,q in zip(old['geometry']['vertices'],new['geometry']['vertices']):self.assertLess(math.dist(p,point(frame,q)),1e-10)
        moved=transform(grouped,vid,[125.125,40.375,5.3],.37);self.assertEqual(b['points'],moved.to_dict()['bridges'][bid]['points']);self.assertEqual(b['foundations'],moved.to_dict()['bridges'][bid]['foundations'])
        self.assertEqual(b['extensions'],moved.to_dict()['bridges'][bid]['extensions']);self.assertEqual(grouped.data['water_edges'],moved.data['water_edges']);self.assertEqual(raw,env.dumps())
        EnvironmentGenerator().generate(moved)

    def test_capture_and_two_imports_fork_only_declared_bridge_water_and_road_ids(self):
        env,city,bid=scene_owned();env,city,vid=group_existing(env,city,'Original',[1.25,-2.75,.7]);raw=env.dumps();preset=capture(env,city,vid,{})
        first,town,_,a=merge(EnvironmentDocument(),CityDocument(),preset,[150.125,0,2.5],.37)
        both,town,_,b=merge(first,town,preset,[300.25,0,4.75],-.29)
        bridges=both.to_dict()['bridges'];self.assertEqual(2,len(bridges));self.assertNotIn(bid,bridges)
        first_bridge=next(v for v in bridges.values() if v['owner_id']==a);second=next(v for v in bridges.values() if v['owner_id']==b)
        self.assertTrue(set(shape(first_bridge)['part_ids']).isdisjoint(shape(second)['part_ids']));self.assertTrue(set(first_bridge['point_ids']).isdisjoint(second['point_ids']));self.assertTrue(set(first_bridge['water_ids']).isdisjoint(second['water_ids']))
        for bridge in bridges.values():
            self.assertEqual(env.data['bridges'][bid]['extensions'],bridge['extensions']);self.assertEqual(4,len(shape(bridge)['piers']))
            self.assertEqual(set(bridge['foundations']),{v['part_id'] for v in shape(bridge)['supports']})
        exported=capture(both,town,a,{});self.assertEqual(1,len(exported['payload']['environment']['bridges']));self.assertEqual(a,next(iter(exported['payload']['environment']['bridges'].values()))['owner_id']);self.assertEqual(raw,env.dumps())
        EnvironmentGenerator().generate(both)

    def test_locks_and_opaque_identity_refs_are_blocked_without_changing_source(self):
        env,city,bid=scene_owned();env,city,vid=group_existing(env,city,'Protected',[0,0,0]);d=env.to_dict();d['bridges'][bid]['foundations'][next(iter(d['bridges'][bid]['foundations']))]['locked']=True;protected=EnvironmentDocument(d);raw=protected.dumps()
        with self.assertRaisesRegex(ValueError,'보호 대상'):transform(protected,vid,[100,0,0],.2)
        self.assertEqual(raw,protected.dumps());preset=capture(protected,city,vid,{})
        self.assertTrue(next(iter(preset['payload']['environment']['bridges'][bid]['foundations'].values()))['locked'])
        copied,_,_,_=merge(EnvironmentDocument(),CityDocument(),preset,[150,0,0]);self.assertTrue(any(f.get('locked') for v in copied.data['bridges'].values() for f in v['foundations'].values()));self.assertEqual(raw,protected.dumps())
        preset=capture(env,city,vid,{});preset['payload']['environment']['bridges'][bid]['extensions']['future_ref']=bid
        from building_creator.core.values import digest
        preset['sha256']=digest(preset['payload'])
        with self.assertRaisesRegex(ValueError,'미지 데이터.*ID'):merge(EnvironmentDocument(),CityDocument(),preset,[150,0,0])

    def test_village_remove_reuses_bridge_protection_and_keeps_unselected_village(self):
        env,city,bid=scene_owned();d=env.to_dict();d['bridges'][bid]['extensions']={};env=EnvironmentDocument(d);env,city,vid=group_existing(env,city,'Removable',[0,0,0]);preset=capture(env,city,vid,{})
        both,town,_,other=merge(env,city,preset,[150,0,0]);saved=deepcopy({k:v for k,v in both.to_dict()['bridges'].items() if v['owner_id']==other})
        gone,_,_=remove(both,town,vid,remove_terrain=True);self.assertNotIn(vid,gone.data['villages']);self.assertEqual(saved,gone.to_dict()['bridges'])
        env,city,bid=scene_owned();env,city,vid=group_existing(env,city,'Metadata retained',[0,0,0]);raw=env.dumps()
        with self.assertRaisesRegex(ValueError,'미지 데이터'):remove(env,city,vid,remove_terrain=True)
        self.assertEqual(raw,env.dumps())

    def test_independent_copy_retains_locked_binding_and_opaque_frame_fields(self):
        env,city,bid=scene_owned();env,city,vid=group_existing(env,city,'Bound',[0,0,0]);d=env.to_dict();ref=d['bridges'][bid]['road_binding'][0];ref['locked']=True;ref['frame']['future_frame']={'keep':[1,False]};env=EnvironmentDocument(d);raw=env.dumps();preset=capture(env,city,vid,{})
        copy,_,_,_=merge(EnvironmentDocument(),CityDocument(),preset,[150.125,0,2.75],.37);saved=next(iter(copy.data['bridges'].values()))['road_binding'][0]
        self.assertTrue(saved['locked']);self.assertEqual(ref['frame']['future_frame'],saved['frame']['future_frame']);self.assertEqual(raw,env.dumps())
        with self.assertRaisesRegex(ValueError,'보호 대상'):transform(env,vid,[100,0,0],.2)


if __name__=='__main__':unittest.main()
