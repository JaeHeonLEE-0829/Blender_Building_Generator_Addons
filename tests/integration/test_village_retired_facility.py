"""Native village recovery with a retired, user-provided facility asset."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bpy
from test_fences import FenceIntegrationTests
from test_ground_modes import inventory
from test_facility_asset_candidates import fixture as asset_fixture
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.facility_runtime import proposal
from building_creator.blender.material_resources import capture as capture_material
from building_creator.blender.persistence import villages
from building_creator.application.commands.material_resources import ASSET_KEY, CAPABILITY
from building_creator.application.commands.village import capture
from building_creator.core.facility_archive import KEY
from building_creator.core.values import canonical_json
from building_creator.operators.facilities import cancel_all as cancel_facilities
from building_creator.operators.village import cancel_all as cancel_village


class RetiredFacilityVillageTests(FenceIntegrationTests):
    def test_retired_facility_survives_village_delete_and_recovery(self):
        self.fixture()
        from test_fence_asset_candidates import fixture as fence_asset_fixture
        from building_creator.blender.fence_runtime import proposal as fence_proposal
        from building_creator.application.commands.fence_asset_replace import propose as replace_fence_asset
        from building_creator.application.commands.village_assets import record
        from building_creator.core.fence_archive import KEY as FENCE_KEY
        from building_creator.operators.fences import cancel_all as cancel_fences
        fence=fence_proposal(self.scene); self.assertFalse(fence['blocked'],fence['report']); self.publish(fence)
        fence_id=fence['report']['fence_id']; part=next(x for x in fence['report']['parts'] if x['role']=='PANEL')
        fence_value,_=fence_asset_fixture(part['length']); fence_asset=deepcopy(fence_value['asset']); fence_mesh=deepcopy(fence_value['realization'])
        fence_material=bpy.data.materials.new('Fence original material'); fence_material.use_nodes=True
        fence_shader=capture_material(fence_material); fence_mesh['material_resources']={'body':fence_shader['sha256']}
        fence_asset['extensions'][ASSET_KEY]={fence_shader['sha256']:fence_shader}; fence_asset['extensions']['org.buildingcreator.geometry']=deepcopy(fence_mesh)
        fence_change=replace_fence_asset(load_environment(self.scene),load_city(self.scene),fence_id,part['part_id'],record(fence_asset,fence_mesh))
        self.assertFalse(fence_change['blocked'],fence_change['report']); self.publish(fence_change)
        saved_fence=deepcopy(load_environment(self.scene).data['fences'][fence_id])
        self.scene.bc_environment.fence_action='REMOVE'; fence=fence_proposal(self.scene); self.assertFalse(fence['blocked'],fence['report']); self.publish(fence)
        env=load_environment(self.scene); region=next(iter(env.data['regions']))
        settings=self.scene.bc_environment; settings.facility_region_id=region
        settings.facility_action='CREATE'; settings.facility_kind='VENDING_DRINK'
        settings.facility_position=(20,20); settings.facility_yaw=0
        q=proposal(self.scene); self.assertFalse(q['blocked'],q['report']['reasons']); self.publish(q)
        fid=q['report']['facility_id']
        material=bpy.data.materials.new('Facility original material'); material.use_nodes=True
        shader=capture_material(material); value=asset_fixture()
        asset=deepcopy(value['asset']); mesh=deepcopy(value['realization'])
        for vertex in mesh['vertices']: vertex[1]*=.975
        asset['compatibility']['size_range']['min'][1]=.78; asset['compatibility']['size_range']['max'][1]=.78
        mesh['material_resources']={'body':shader['sha256']}
        asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh)
        asset['extensions'][ASSET_KEY]={shader['sha256']:shader}
        asset['compatibility']['required_capabilities']=[CAPABILITY]
        text=bpy.data.texts.new('Facility asset source'); text['bc_role']='asset'; text['bc_asset_id']=asset['asset_id']; text.write(canonical_json(asset))
        original=text.as_string(); settings.facility_action='REPLACE'; settings.facility_selection_id=fid
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'))
            self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version']
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
            saved=deepcopy(load_environment(self.scene).data['facilities'][fid]); vid=saved['owner_id']
            settings.facility_action='REMOVE'; self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
            env=load_environment(self.scene); city=load_city(self.scene)
            self.assertEqual(saved,env.data['villages'][vid]['extensions'][KEY]['facilities'][fid])
            bundle=capture(env,city,vid,{})
            with TemporaryDirectory() as tmp,patch('building_creator.blender.thumbnail_jobs.village'):
                path=villages.write(Path(tmp)/'retired-facility.bcvillage.json',bundle)
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='DELETE',village_id=vid,remove_terrain=True,retain_retired=True))
                before=self.state(); resources=inventory()
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
                self.assertEqual(before,self.state()); self.assertEqual(resources,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                self.assertEqual(saved,load_environment(self.scene).data['villages'][vid]['extensions'][KEY]['facilities'][fid])
                self.assertEqual(saved_fence,load_environment(self.scene).data['villages'][vid]['extensions'][FENCE_KEY]['fences'][fence_id])
                settings.facility_action='RESTORE'; settings.facility_retired_id=fid
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
                self.assertEqual(saved,load_environment(self.scene).data['facilities'][fid])
                self.scene.bc_environment.fence_action='RESTORE'; self.scene.bc_environment.fence_retired_id=fence_id
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='PREVIEW'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.fence(action='APPLY'))
                self.assertEqual(saved_fence,load_environment(self.scene).data['fences'][fence_id])
                self.assertEqual(original,text.as_string()); self.assertEqual(shader,capture_material(material))
        finally:
            cancel_facilities(); cancel_village(); cancel_fences()
