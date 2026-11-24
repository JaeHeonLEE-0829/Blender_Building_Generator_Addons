import unittest
from copy import deepcopy
from test_road_crossings import fixture
from building_creator.application.commands.road_crossings import propose
from building_creator.application.commands.village import transform,remove,group_existing,CATEGORIES
from building_creator.core.road_junctions import geometry
from building_creator.core.road_crossings import layout
from building_creator.core.frames import point
from building_creator.generators.road_crossings import geometry as crossing_geometry

class CrossingSafetyTests(unittest.TestCase):
 def ready(self):
    e,c,jid,a=fixture();q=propose(e,c,jid,'CREATE',road_id=a['road_a']);self.assertFalse(q['blocked']);return q['environment'],c,jid,q['report']['crossing_id'],a
 def test_parent_attachment_blocks_surface_replacement(self):
    e,c,jid,a=fixture();e=e.edited(lambda d:d['road_junctions'][jid].update(attachments=[{'attachment_id':'external-attachment','keep':[1,2]}]));raw=e.dumps()
    with self.assertRaisesRegex(ValueError,'부착물'):propose(e,c,jid,'CREATE',road_id=a['road_a'])
    self.assertEqual(raw,e.dumps())
 def test_village_transform_protects_parent_and_crossing_flags(self):
    e,c,jid,cid,a=self.ready();vid=e.data['road_junctions'][jid]['owner_id']
    for scope in ('parent','crossing'):
      for flag,value in (('locked',True),('detached',True),('user_modified',True),('overrides',{'artist':[3]}),('attachments',[{'id':'external'}])):
       with self.subTest(scope=scope,flag=flag):
        def guard(d):
          target=d['road_junctions'][jid] if scope=='parent' else d['road_junctions'][jid]['crossings'][cid];target[flag]=deepcopy(value)
        locked=e.edited(guard);raw=locked.dumps()
        with self.assertRaisesRegex(ValueError,jid if scope=='parent' else cid):transform(locked,vid,[20,0,0],.13)
        self.assertEqual(raw,locked.dumps())
 def test_village_delete_preserves_crossing_lock_and_opaque_data(self):
    e,c,jid,cid,a=self.ready();vid=e.data['road_junctions'][jid]['owner_id']
    for key,value in (('locked',True),('extensions',{'artist_note':{'keep':[1,2]}})):
      with self.subTest(key=key):
       doc=e.edited(lambda d:d['road_junctions'][jid]['crossings'][cid].update({key:value}));raw=doc.dumps()
       with self.assertRaisesRegex(ValueError,cid):remove(doc,c,vid,remove_terrain=True)
       self.assertEqual(raw,doc.dumps())
 def test_scene_grouping_reframes_snapshot_keeps_ids_and_actual_world_shape(self):
    e,c,jid,cid,a=self.ready()
    def scene_owned(d):
      d['villages'].clear()
      for f in d['frames'].values():f['owner_id']=e.building_id
      for category in (*CATEGORIES,'road_junctions'):
       for item in d.get(category,{}).values():item['owner_id']=e.building_id
      d['road_junctions'][jid]['crossings'][cid]['junction_binding']['provider_opaque']={'identity':cid}
    e=e.edited(scene_owned);raw=e.dumps();grouped,town,vid=group_existing(e,c,'Grouped crossings',pivot=[7.13,-2.17,.3]);self.assertEqual(raw,e.dumps());self.assertIn(cid,grouped.data['road_junctions'][jid]['crossings'])
    for doc in (e,grouped):layout(doc.data,doc.data['road_junctions'][jid],doc.data['road_junctions'][jid]['crossings'][cid])
    def world(doc,factory):
      j=doc.data['road_junctions'][jid];f=doc.data['frames'][j['frame_id']];g=factory(doc.data,j)
      return sorted(tuple(round(v,9) for v in point(f,p)) for p in g['vertices'])
    self.assertEqual(world(e,geometry),world(grouped,geometry));self.assertEqual(world(e,lambda d,j:crossing_geometry(d,j,j['crossings'][cid])),world(grouped,lambda d,j:crossing_geometry(d,j,j['crossings'][cid])))
    self.assertEqual({'identity':cid},grouped.data['road_junctions'][jid]['crossings'][cid]['junction_binding']['provider_opaque'])
