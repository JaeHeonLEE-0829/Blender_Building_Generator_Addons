"""Focused coverage of occupied paving + authored access on a current road."""
from pathlib import Path
import json
import bpy
from test_yards_native import YardsNative
from parcel_movement_fixture import fixture
from building_creator.core.roads import promote
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,source_scene
from building_creator.blender.fence_runtime import proposal as fence
from building_creator.blender.yard_runtime import proposal as yard
from building_creator.blender.parcel_movement import proposal as move
from building_creator.core.access import metadata

class OccupiedYardMovement(YardsNative):
 def test_occupied_yard_authored_access_current_road_fractional_whole(self):
    e,c,p,s,k,b=fixture(False);region=e.data['parcels'][p]['region_id']
    # Explicit current authored-road fixture, not a silent migration of a user
    # document. Legacy sampled-road protected-height blocks remain recorded.
    def current(d):
      d['version']='1.7.0'
      for rid,road in d['roads'].items():promote(road,rid,region)
    e=e.edited(current);self.publish({'environment':e,'city':c},blueprints={b.building_id:b})
    settings=self.scene.bc_environment;settings.fence_parcel_id=p;settings.fence_site_id=s;settings.fence_gate='SWING';settings.fence_opened=True
    q=fence(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q)
    settings.yard_parcel_id=p;settings.yard_action='CREATE';settings.yard_polygon='[[-14,23],[-5,23],[-5,25],[-14,25]]';self.publish(yard(self.scene))
    settings.move_mode='ACCESS';settings.move_parcel_id=p;settings.reconnect_site_id=s;settings.access_action='ADD';settings.access_index=2;settings.access_position=(-9,9.25,0)
    q=move(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health()
    initial=load_environment(self.scene);initial_city=load_city(self.scene);access_ids=metadata(initial.data['sites'][s])['point_ids'];source={o.as_pointer():o.data.as_pointer() if o.data else None for o in source_scene(b.building_id).objects};seen=[];total=[0.,0.]
    for delta in ((.17,0),(.73,.19),(1.37,-.19),(2.,0)):
      before=load_environment(self.scene);q=move(self.scene,mode='PARCEL',placement_id='',parcel_id=p,delta=delta,follow=False)
      row={'delta':delta,'blocked':q['blocked'],'reasons':q['report']['reasons']};seen.append(row)
      if q['blocked']:
        self.assertEqual(before.dumps(),load_environment(self.scene).dumps());continue
      self.publish(q);self.health();total=[a+b for a,b in zip(total,delta)];after=load_environment(self.scene)
      self.assertEqual(access_ids,metadata(after.data['sites'][s])['point_ids'])
      self.assertEqual(initial.data['parcels'][p]['yard']['yard_id'],after.data['parcels'][p]['yard']['yard_id'])
      self.assertEqual(initial.data['parcels'][p]['yard']['point_ids'],after.data['parcels'][p]['yard']['point_ids'])
      for a,z in zip(initial.data['parcels'][p]['yard']['polygon'],after.data['parcels'][p]['yard']['polygon']):
        for i in (0,1):self.assertAlmostEqual(a[i]+total[i],z[i],places=7)
      self.assertEqual(initial.data['roads'],after.data['roads']);self.assertEqual(initial.data['vegetation'],after.data['vegetation']);self.assertEqual(initial_city.data['designs'],load_city(self.scene).data['designs']);self.assertEqual(source,{o.as_pointer():o.data.as_pointer() if o.data else None for o in source_scene(b.building_id).objects})
      self.assertEqual(set(load_environment_plan(self.scene).by_id),set(q['plan'].by_id))
    out=Path(bpy.app.driver_namespace['bc_occupied_yard_evidence']);(out/'fractional-cases.json').write_text(json.dumps(seen,ensure_ascii=False,indent=2),encoding='utf8')
    self.assertTrue(any(not item['blocked'] for item in seen),seen)
