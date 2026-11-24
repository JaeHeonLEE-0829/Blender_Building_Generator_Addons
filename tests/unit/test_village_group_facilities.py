"""Grouping existing facilities retains world placement and explicit authority."""
from copy import deepcopy
import unittest

from building_creator.application.commands.facilities import propose
from building_creator.application.commands.village import group_existing
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.frames import point
from building_creator.generators.environment import hillside


FLAT = [[[-50,-50,0],[50,-50,0],[50,50,0]],
        [[-50,-50,0],[50,50,0],[-50,50,0]]]


def ungroup(env):
    data = env.to_dict()
    # Existing non-village Environment documents use a scene-owned identity frame.
    data['villages'] = {}
    for frame in data['frames'].values(): frame['owner_id'] = env.building_id
    for category in ('grounds','regions','roads','sites','water_nodes','water_edges','parcels','facilities','vegetation'):
        for item in data[category].values(): item['owner_id'] = env.building_id
    for category in ('fences','road_junctions'):
        for item in data.get(category,{}).values(): item['owner_id'] = env.building_id
    return EnvironmentDocument(data)


def scene_with_facility():
    original = hillside(size=100,road=False)
    ground = next(iter(original.data['grounds']))
    original = original.edited(lambda d:(d['vegetation'].clear(),d['grounds'][ground].update(slope=[0,0],amplitude=0)))
    env,city,owner = group_existing(original,CityDocument(),'fixture',pivot=[0,0,0])
    region = next(iter(env.data['regions']))
    proposal = propose(env,city,region,'CREATE',kind='BENCH',position=[20,30],surface_triangles=FLAT)
    assert not proposal['blocked'], proposal['report']['reasons']
    return ungroup(proposal['environment']),city,proposal['report']['facility_id']


class VillageGroupFacilitiesTests(unittest.TestCase):
    def test_group_preserves_world_support_identity_and_unknown_metadata(self):
        env,city,fid=scene_with_facility()
        env=env.edited(lambda d:d['facilities'][fid]['extensions'].update({'future':{'value':17}}))
        before=env.dumps(); old=deepcopy(env.data['facilities'][fid]); old_frame=env.data['frames'][old['frame_id']]
        grouped,town,owner=group_existing(env,city,'시설 마을',pivot=[7.25,-3.5,1.25])
        new=grouped.data['facilities'][fid]; frame=grouped.data['frames'][new['frame_id']]
        self.assertEqual(before,env.dumps()); self.assertEqual(owner,new['owner_id'])
        self.assertEqual(old['asset_binding'],new['asset_binding']); self.assertEqual(old['extensions'],new['extensions'])
        for a,b in zip(point(old_frame,old['position']),point(frame,new['position'])): self.assertAlmostEqual(a,b,places=8)
        for t,u in zip(old['support'],new['support']):
            for a,b in zip(t,u):
                for x,y in zip(point(old_frame,a),point(frame,b)): self.assertAlmostEqual(x,y,places=8)
        self.assertEqual(grouped.dumps(),EnvironmentDocument.loads(grouped.dumps()).dumps())
        self.assertEqual(city.data['placements'],town.data['placements'])

    def test_road_bound_facility_retains_exact_selected_segment(self):
        from test_facility_surface import road_fixture,create
        from building_creator.core.facility_surface import resolve
        env,city,_,region,road=road_fixture()
        proposal=create(env,city,region,road)
        self.assertFalse(proposal['blocked'],proposal['report']['reasons'])
        env=ungroup(proposal['environment']); fid=proposal['report']['facility_id']
        old=deepcopy(env.data['facilities'][fid]); before=env.dumps()
        grouped,_,_=group_existing(env,city,'보도 시설',pivot=[7.25,-3.5,1.25])
        new=grouped.data['facilities'][fid]
        self.assertEqual(before,env.dumps())
        self.assertEqual(old['surface_binding']['road_id'],new['surface_binding']['road_id'])
        self.assertEqual(old['surface_binding']['segment_id'],new['surface_binding']['segment_id'])
        resolve(grouped.data,new['surface_binding'],new)

    def test_grouped_road_facility_survives_independent_bundle_imports(self):
        from test_facility_surface import road_fixture,create
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.facility_surface import resolve
        env,city,_,region,road=road_fixture()
        proposal=create(env,city,region,road)
        self.assertFalse(proposal['blocked'],proposal['report']['reasons'])
        source=ungroup(proposal['environment'])
        grouped,town,owner=group_existing(source,city,'묶음 시설',pivot=[7.25,-3.5,1.25])
        bundle=capture(grouped,town,owner,{})
        first,first_city,_,first_owner=merge(EnvironmentDocument(),CityDocument(),bundle,[0,0,0])
        both,_,_,second_owner=merge(first,first_city,bundle,[200,0,0])
        facilities=list(both.data['facilities'].values())
        self.assertEqual({first_owner,second_owner},{f['owner_id'] for f in facilities})
        self.assertEqual(2,len({f['facility_id'] for f in facilities}))
        self.assertEqual(2,len({f['surface_binding']['road_id'] for f in facilities}))
        for facility in facilities: resolve(both.data,facility['surface_binding'],facility)
        self.assertEqual(both.dumps(),EnvironmentDocument.loads(both.dumps()).dumps())

    def test_protected_or_attached_facility_blocks_without_mutation(self):
        env,city,fid=scene_with_facility()
        for field,value in [('locked',True),('detached',True),('user_modified',True),('attachments',[{'unknown':'keep'}])]:
            candidate=env.edited(lambda d:d['facilities'][fid].__setitem__(field,value)); raw=candidate.dumps()
            with self.assertRaisesRegex(ValueError,fid): group_existing(candidate,city,'blocked',pivot=[7,3,1])
            self.assertEqual(raw,candidate.dumps())


if __name__ == '__main__': unittest.main()
