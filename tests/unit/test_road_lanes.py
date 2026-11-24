from copy import deepcopy
from pathlib import Path
import types,unittest,zipfile
from test_road_frontage import setup
from building_creator.application.commands.roads import propose
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.road_lanes import KEY,edit,layout,markings
from building_creator.generators.environment import road_mesh,EnvironmentGenerator
from building_creator.core.roads import identities


class RoadLaneTests(unittest.TestCase):
    def apply(self,e,c,r,rd,count=2,forward=1,side='RIGHT',width=None):
        return propose(e,c,rd,r,'LANES',width=width if width is not None else e.data['roads'][rd]['width'],sidewalk=e.data['roads'][rd].get('sidewalk',0),lane_count=count,lane_forward=forward,lane_side=side)

    def test_lane_authority_marking_directions_unknown_data_and_stable_ids(self):
        e,c,r,g,v,rd=setup();raw=e.dumps();p=self.apply(e,c,r,rd,4,3,width=12);self.assertFalse(p['blocked'],p['report']['reasons']);q=p['environment'];road=q.data['roads'][rd]
        self.assertEqual('1.22.0',q.data['version']);self.assertEqual(identities(e.data['roads'][rd],rd),identities(road,rd));self.assertEqual([(-3.,'crosswalk_white'),(0.,'crosswalk_white'),(3.,'marking')],markings(road))
        road=deepcopy(road);road['extensions'][KEY]['vendor']={'opaque':[1,2]};edit(road,4,3,'LEFT')
        self.assertEqual([(-3.,'marking'),(0.,'crosswalk_white'),(3.,'crosswalk_white')],markings(road));self.assertEqual({'opaque':[1,2]},layout(road)['vendor'])
        edit(road,3,3,'LEFT');self.assertEqual(['crosswalk_white']*2,[role for _,role in markings(road)])
        self.assertEqual(raw,e.dumps());self.assertEqual(c.dumps(),p['city'].dumps());self.assertEqual(q.dumps(),EnvironmentDocument.loads(q.dumps()).dumps())

    def test_legacy_mesh_bytes_equal_actual_048_generator_and_new_paint_is_real_geometry(self):
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.48.zip';old=types.ModuleType('legacy_road_mesh')
        with zipfile.ZipFile(archive) as z:exec(compile(z.read('building_creator/generators/environment.py'),'actual0.8.48','exec'),old.__dict__)
        for version in (1,2,3):
            for pts in ([[-10,0,.06],[10,0,.06]],[[-10,0,.06],[0,0,.16],[10,3,.26]]):
                road={'points':pts,'width':8,'sidewalk':1,'surface_version':version};self.assertEqual(old.road_mesh(road),road_mesh(road))
        road={'points':[[-10,0,.06],[10,0,.06]],'width':12,'sidewalk':1,'surface_version':3};edit(road,4,3,'RIGHT');mesh=road_mesh(road)
        roles=[mesh['materials'][n] for n in mesh['face_materials']];self.assertIn('marking',roles);self.assertIn('crosswalk_white',roles)
        before=sum(x in ('marking','crosswalk_white') for x in roles);edit(road,3,3,'RIGHT');mesh=road_mesh(road);self.assertNotIn('marking',mesh['materials']);self.assertGreater(before,0)

    def test_connected_lane_paint_keeps_all_junctions_and_blocks_implicit_width_change(self):
        from test_road_network import connected
        e,c,roads,jids,_=connected();rd=roads[0];r=e.data['roads'][rd]['region_id'];before=deepcopy(e.data['road_junctions'])
        p=self.apply(e,c,r,rd,2,2);self.assertFalse(p['blocked'],p['report']['reasons']);self.assertEqual(before,p['environment'].data['road_junctions']);self.assertEqual([rd],p['report']['road_ids']);self.assertEqual(set(jids),set(p['report']['retained_junction_ids']))
        for other in roads[1:]:self.assertEqual(e.data['roads'][other],p['environment'].data['roads'][other])
        with self.assertRaisesRegex(ValueError,'공동 편집'):self.apply(e,c,r,rd,2,1,width=6)

    def test_frontage_refs_preserved_and_width_change_protected(self):
        from building_creator.application.commands.road_frontage import propose as frontage
        e,c,r,g,v,rd=setup();e,c,rows=frontage(e,c,r,rd,offset=2,width=12,depth=10);self.assertFalse(rows[0]['reasons'])
        p=self.apply(e,c,r,rd,2,2);self.assertFalse(p['blocked'],p['report']['reasons']);self.assertEqual(e.data['parcels'][rows[0]['parcel_id']]['polygon'],p['environment'].data['parcels'][rows[0]['parcel_id']]['polygon'])
        blocked=self.apply(e,c,r,rd,2,1,width=6);self.assertTrue(blocked['blocked']);self.assertEqual(e.dumps(),blocked['environment'].dumps())

    def test_bundle_roundtrip_and_actual_old_environment_reader_read_only(self):
        from building_creator.application.commands.village import capture,merge
        e,c,r,g,v,rd=setup();p=self.apply(e,c,r,rd,2,2);q=p['environment'];preset=capture(q,c,v,{})
        merged,town,_,owner=merge(e,c,preset,[128,0,0]);incoming=next(x for x in merged.data['roads'].values() if x['owner_id']==owner);self.assertEqual(layout(q.data['roads'][rd]),layout(incoming))
        old=types.ModuleType('legacy_environment');archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.48.zip'
        with zipfile.ZipFile(archive) as z:exec(compile(z.read('building_creator/core/environment.py'),'actual0.8.48environment','exec'),old.__dict__)
        previous_reader=old.EnvironmentDocument.loads(q.dumps());self.assertTrue(previous_reader.read_only);self.assertEqual(q.dumps(),previous_reader.dumps())

    def test_invalid_and_unknown_lane_data_never_overwritten_or_auto_widened(self):
        e,c,r,g,v,rd=setup();raw=e.dumps()
        for count,forward,side in ((8,1,'RIGHT'),(True,1,'RIGHT'),(2,3,'RIGHT'),(2,1,'GUESS')):
            with self.assertRaises(ValueError):self.apply(e,c,r,rd,count,forward,side)
            self.assertEqual(raw,e.dumps())
        for value in ({'version':'9.0.0','opaque':[1,2]},None):
            d=e.to_dict();d['version']='1.22.0';d['roads'][rd].setdefault('extensions',{})[KEY]=value;q=EnvironmentDocument(d)
            self.assertTrue(q.read_only);self.assertEqual(d,q.to_dict())
            with self.assertRaises(ValueError):self.apply(q,c,r,rd)
