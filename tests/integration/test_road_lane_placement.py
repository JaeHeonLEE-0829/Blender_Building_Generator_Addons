"""An Environment1.22 road remains usable by the existing parcel/site path."""
from test_parcels import ParcelIntegrationTests
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.road_runtime import proposal
from building_creator.core.road_lanes import KEY


class RoadLanePlacementNative(ParcelIntegrationTests):
    def setup_parcels(self):
        values=super().setup_parcels()
        s=self.scene.bc_environment
        s.road_action='CREATE';s.road_connection='NONE'
        s.road_region_id=values[2]
        s.road_position=(-12,-10,.06);s.road_end_position=(12,-10,.06)
        s.road_edit_width=4;s.road_edit_sidewalk=1
        created=proposal(self.scene)
        # The original fixture contains frozen plants in this explicit corridor.
        # Keep the real creation guard, then prepare it through the production
        # REMOVE brush instead of weakening collision checks or clearing data.
        self.assertTrue(created['blocked'])
        self.assertTrue(any('식생' in reason for reason in created['report']['reasons']))
        from building_creator.blender.vegetation_runtime import proposal as brush
        import math
        s.veg_ground_id=next(iter(load_environment(self.scene).data['grounds']))
        ground=load_environment(self.scene).data['grounds'][s.veg_ground_id]
        # Preserve every remaining plant through the exact geometry guard. The
        # explicit preparation includes grading blend and one terrain-cell
        # diagonal, not just the road's physical footprint.
        s.veg_radius=math.ceil(s.road_edit_width/2+s.road_edit_sidewalk+3+ground['cell_size']*math.sqrt(2))
        self.publish(brush(self.scene,[[x,-10,0] for x in range(-12,13,3)],'REMOVE'))
        created=proposal(self.scene)
        if created['blocked']:
            # Retain concrete old/new geometry; this is observational and does
            # not publish a replacement or loosen the production guard.
            from pathlib import Path
            import json,tempfile
            from building_creator.blender.environment_runtime import prepare_environment
            from building_creator.blender.adapters.environment import load_environment_plan
            before=load_environment_plan(self.scene)
            after,_=prepare_environment(created['environment'],load_environment(self.scene),before)
            differences=[]
            for entry in after.components:
                previous=before.by_id.get(entry.component_id)
                if previous and previous.payload['geometry']!=entry.payload['geometry']:
                    a,b=previous.payload['geometry'],entry.payload['geometry']
                    rows=[]
                    for kind,values in a.get('groups',{}).items():
                        target=b.get('groups',{}).get(kind,[])
                        rows.extend({'kind':kind,'before':x,'after':y} for x,y in zip(values,target) if x!=y)
                    differences.append({'semantic':entry.component['semantic'],'changed_keys':[k for k in set(a)|set(b) if a.get(k)!=b.get(k)],'first_row_changes':rows[:8]})
            (Path(tempfile.gettempdir()).parent/'plan-difference.json').write_text(json.dumps({'road':created['report']['after'],'differences':differences},indent=2),encoding='utf8')
        self.assertFalse(created['blocked'],created['report']['reasons'])
        self.publish(created)
        s.road_action='LANES';s.road_selection_id=created['report']['road_id']
        s.road_lane_count=2;s.road_lane_forward=1;s.road_lane_side='RIGHT'
        lanes=proposal(self.scene)
        self.assertFalse(lanes['blocked'],lanes['report']['reasons'])
        self.publish(lanes)
        env=load_environment(self.scene)
        self.assertEqual('1.22.0',env.data['version'])
        self.assertEqual(2,env.data['roads'][s.road_selection_id]['extensions'][KEY]['count'])
        return values

    def test_existing_manual_parcel_site_placement_after_lane_publication(self):
        self.test_parcel_manual_placement_uses_real_site_reference_and_blocks_occupied_edits()
        self.assertEqual('1.22.0',load_environment(self.scene).data['version'])
