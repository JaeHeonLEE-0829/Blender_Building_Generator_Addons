from threading import Event
from unittest.mock import patch
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from test_parcel_movement_native import snapshots
from parcel_movement_fixture import fixture
from building_creator.blender.facility_runtime import proposal,contacts
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.validation.reconciliation import reconcile

class FacilitiesNative(GroundModesIntegrationTests):
 def test_explicit_streetlight_asset_uses_selected_emitter_and_light(self):
    from copy import deepcopy
    from test_assets_sdk import asset_document
    from building_creator.assets.spatial import template
    from building_creator.generators.geometry import box,combine
    from building_creator.core.values import canonical_json
    from building_creator.application.commands.material_resources import ASSET_KEY,CAPABILITY
    from building_creator.blender.material_resources import capture
    from building_creator.operators.facilities import _drafts,cancel_all
    self.setup_facility();settings=self.scene.bc_environment;settings.facility_kind='STREETLIGHT';settings.facility_position=(18,8)
    settings.facility_light_energy=231;settings.facility_light_color=(.2,.4,.6);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);fid=q['report']['facility_id']
    material=bpy.data.materials.new('Light asset source');material.use_nodes=True;shader=capture(material)
    asset=asset_document('custom-light');asset['semantic']='LIVING.STREETLIGHT';shape=template(asset['asset_id'],asset['semantic'],[1.4,1.8,5.2])
    asset['anchors']=shape['anchors'];asset['ports']=shape['ports'];asset['clearance']=shape['clearance'];asset['compatibility']['size_range']=shape['size_range'];asset['compatibility']['required_capabilities']=[CAPABILITY]
    mesh=combine([box((1.4,1.8,5.2),(0,0,2.6),'body')]);mesh['kind']='MESH';mesh['material_resources']={'body':shader['sha256']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={shader['sha256']:shader}
    text=bpy.data.texts.new('Registered light asset');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset))
    settings.facility_action='REPLACE';settings.facility_selection_id=fid;self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'));self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version']
    before=self.state();raw=text.as_string()
    try:
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      p=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(p['blocked'],p['report']['reasons']);self.assertEqual(before,self.state())
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'));plan=load_environment_plan(self.scene)
      light=next(e for e in plan.components if e.component['semantic']=='facility-light:'+fid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==light.component_id)
      self.assertEqual('LIGHT',obj.type);self.assertAlmostEqual(231,obj.data.energy);self.assertEqual(raw,text.as_string());self.assertEqual(shader,capture(material));self.health()
    finally:cancel_all()
 def test_replace_facility_from_explicit_registered_asset_operator(self):
    from copy import deepcopy
    from test_facility_asset_candidates import fixture as asset_fixture
    from building_creator.application.commands.material_resources import ASSET_KEY,CAPABILITY
    from building_creator.blender.material_resources import capture
    from building_creator.core.values import canonical_json
    from building_creator.operators.facilities import _drafts,cancel_all
    self.setup_facility();q=proposal(self.scene);self.publish(q);fid=q['report']['facility_id'];settings=self.scene.bc_environment
    source=bpy.data.materials.new('Registered Asset source');source.use_nodes=True
    shader=capture(source);value=asset_fixture();asset=deepcopy(value['asset']);mesh=deepcopy(value['realization'])
    for vertex in mesh['vertices']:vertex[1]*=.975
    mesh['uv_maps']={'OriginalUV':[[[j/4,i/6] for j in range(len(face))] for i,face in enumerate(mesh['faces'])]};mesh['uv_active']='OriginalUV';mesh['uv_render']='OriginalUV'
    mesh['attributes']=[{'name':'user_weight','type':'FLOAT','domain':'POINT','field':'value','values':[i/10 for i in range(len(mesh['vertices']))]}]
    asset['compatibility']['size_range']['min'][1]=.78;asset['compatibility']['size_range']['max'][1]=.78
    mesh['material_resources']={'body':shader['sha256']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['compatibility']['required_capabilities']=[CAPABILITY]
    text=bpy.data.texts.new('User registered facility');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset))
    settings.facility_action='REPLACE';settings.facility_selection_id=fid
    self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'))
    self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version'];before=self.state();original=text.as_string()
    try:
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      draft=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(draft['blocked'],draft['report']['reasons'])
      self.assertEqual(fid,draft['report']['after']['facility_id']);self.assertEqual(before,self.state())
      import json
      mutated=json.loads(original);mutated['extensions']['user_late_edit']={'retain':True}
      text.clear();text.write(canonical_json(mutated))
      self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='APPLY'));self.assertEqual(before,self.state())
      text.clear();text.write(original)
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='CANCEL'));self.assertEqual(before,self.state())
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      env=load_environment(self.scene);self.assertEqual('1.33.0',env.data['version']);self.assertEqual(asset['asset_id'],env.data['facilities'][fid]['asset_binding']['asset_id'])
      self.assertEqual(original,text.as_string());self.assertEqual(shader,capture(source));self.health()
      entry=next(e for e in load_environment_plan(self.scene).components if e.component['semantic']=='facility:'+fid)
      obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
      settings.facility_action='MOVE';self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'));settings.facility_position[0]+=.2
      uv=obj.data.uv_layers['OriginalUV'].data[0];old_uv=tuple(uv.uv);uv.uv=(old_uv[0]+.1,old_uv[1])
      with self.assertRaisesRegex(ValueError,'직접'):proposal(self.scene)
      uv.uv=old_uv
      material=obj.data.materials[0];node=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED');old_color=tuple(node.inputs['Base Color'].default_value);node.inputs['Base Color'].default_value=(.1,.2,.3,1)
      with self.assertRaisesRegex(ValueError,'직접'):proposal(self.scene)
      node.inputs['Base Color'].default_value=old_color
      from building_creator.core.values import new_id
      from building_creator.application.commands.facility_asset_candidates import HISTORY_KEY
      second=deepcopy(asset);second['asset_id']=new_id('ast');second['extensions']['user_note']={'keep':True}
      second_text=bpy.data.texts.new('Second registered facility');second_text['bc_role']='asset';second_text['bc_asset_id']=second['asset_id'];second_text.write(canonical_json(second))
      settings.facility_action='REPLACE';self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'))
      self.scene.bc_settings.asset_choice=second['asset_id']+'@'+second['version'];old_document=load_environment(self.scene).to_dict();old_copy=deepcopy(old_document['facilities'][fid]['asset_copy'])
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      preview=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(preview['blocked'],preview['report']['reasons'])
      self.assertEqual(old_copy,preview['environment'].data['facilities'][fid]['extensions'][HISTORY_KEY]['records'][0])
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      current=load_environment(self.scene).data['facilities'][fid];self.assertEqual(second['asset_id'],current['asset_binding']['asset_id']);self.assertEqual(old_copy,current['extensions'][HISTORY_KEY]['records'][0]);self.assertEqual(original,text.as_string());self.health()
      settings.facility_asset_source='HISTORY';settings.facility_history_id=asset['asset_id']+'@'+asset['version']
      before_history=self.state();resources=inventory();native=snapshots(self.scene)
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      history_preview=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(history_preview['blocked'],history_preview['report']['reasons'])
      self.assertEqual(asset['asset_id'],history_preview['report']['after']['asset_binding']['asset_id'])
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='CANCEL'));self.assertEqual(before_history,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene))
      rollback_proposal=proposal(self.scene);persist_history=EnvironmentAdapter.persist
      def fail_history(adapter,*args):
        persist_history(adapter,*args)
        raise RuntimeError('injected facility history replacement rollback')
      with patch.object(EnvironmentAdapter,'persist',fail_history),self.assertRaisesRegex(Exception,'injected facility history replacement rollback'):
        self.publish(rollback_proposal)
      self.assertEqual(before_history,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      history_current=load_environment(self.scene).data['facilities'][fid]
      self.assertEqual(asset['asset_id'],history_current['asset_binding']['asset_id'])
      self.assertTrue(any(v['asset']['asset_id']==second['asset_id'] for v in history_current['extensions'][HISTORY_KEY]['records']))
      settings.facility_history_id=second['asset_id']+'@'+second['version']
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      settings.facility_asset_source='REGISTRY';current=load_environment(self.scene).data['facilities'][fid]
      import tempfile,json
      from pathlib import Path
      from building_creator.application.commands.facility_asset_export import validate as validate_facility_export
      export_path=Path(tempfile.gettempdir())/'facility-copy-export-test.json';before_export=self.state()
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_export_assets(filepath=str(export_path)))
      exported=validate_facility_export(json.loads(export_path.read_text(encoding='utf8')))
      self.assertEqual(fid,exported['payload']['facility_id']);self.assertEqual(before_export,self.state())
      with self.assertRaisesRegex(RuntimeError,'덮어쓰지'):bpy.ops.building_creator.facility_export_assets(filepath=str(export_path))
      self.assertEqual(exported,validate_facility_export(json.loads(export_path.read_text(encoding='utf8'))))
      settings.facility_asset_source='ARCHIVE';settings.facility_archive_path=str(export_path)
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ARCHIVE_INSPECT'))
      settings.facility_archive_id=asset['asset_id']+'@'+asset['version']
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      archive_before=self.state();original_archive=export_path.read_bytes();export_path.write_bytes(original_archive+b' ')
      self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='APPLY'));self.assertEqual(archive_before,self.state())
      export_path.write_bytes(original_archive)
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ARCHIVE_INSPECT'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      self.assertEqual(asset['asset_id'],load_environment(self.scene).data['facilities'][fid]['asset_binding']['asset_id'])
      settings.facility_asset_source='HISTORY';settings.facility_history_id=second['asset_id']+'@'+second['version']
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      settings.facility_asset_source='REGISTRY';current=load_environment(self.scene).data['facilities'][fid]
      # Cross-facility reuse requires an explicit opt-in and keeps the target ID.
      from building_creator.core.values import digest
      other_bundle=deepcopy(exported);other_bundle['payload']['facility_id']='fac_other';other_bundle['sha256']=digest(other_bundle['payload'])
      other_path=Path(tempfile.gettempdir())/'other-facility-export-test.json';other_path.write_text(canonical_json(other_bundle),encoding='utf8')
      settings.facility_asset_source='ARCHIVE';settings.facility_archive_path=str(other_path);settings.facility_archive_other=False
      self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='ARCHIVE_INSPECT'))
      settings.facility_archive_other=True
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ARCHIVE_INSPECT'))
      from building_creator.operators.facilities import _archive_candidates
      self.assertEqual('fac_other',_archive_candidates[self.scene.as_pointer()]['source']['facility_id'])
      self.assertEqual(fid,_archive_candidates[self.scene.as_pointer()]['target']['facility_id'])
      settings.facility_archive_id=asset['asset_id']+'@'+asset['version']
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      self.assertEqual(fid,load_environment(self.scene).data['facilities'][fid]['facility_id'])
      settings.facility_asset_source='HISTORY';settings.facility_history_id=second['asset_id']+'@'+second['version']
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      settings.facility_asset_source='REGISTRY';current=load_environment(self.scene).data['facilities'][fid]
      from building_creator.core.facility_archive import KEY as ARCHIVE_KEY
      owner=current['owner_id'];saved=deepcopy(current);settings.facility_action='REMOVE'
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'))
      before=self.state();resources=inventory();native=snapshots(self.scene)
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      preview=_drafts[self.scene.as_pointer()]['proposal'];self.assertFalse(preview['blocked'],preview['report']['reasons'])
      self.assertEqual(fid,preview['report']['retained_asset_facility_id'])
      self.assertEqual(saved,preview['environment'].data['villages'][owner]['extensions'][ARCHIVE_KEY]['facilities'][fid])
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene))
      q=proposal(self.scene);persist=EnvironmentAdapter.persist
      def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('injected copied facility removal rollback')
      with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(Exception,'injected copied facility removal rollback'):
        self.publish(q)
      self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      result=load_environment(self.scene);self.assertNotIn(fid,result.data['facilities']);self.assertEqual(saved,result.data['villages'][owner]['extensions'][ARCHIVE_KEY]['facilities'][fid])
      settings.facility_action='RESTORE';settings.facility_retired_id=fid
      retired_path=Path(tempfile.gettempdir())/'facility-retired-export-test.json'
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_export_assets(filepath=str(retired_path)))
      self.assertEqual(exported,validate_facility_export(json.loads(retired_path.read_text(encoding='utf8'))))
      self.assertEqual(original,text.as_string());self.assertEqual(shader,capture(source));self.health()
      settings.facility_action='RESTORE';settings.facility_retired_id=fid
      before=self.state();self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertFalse(_drafts[self.scene.as_pointer()]['proposal']['blocked']);self.assertEqual(before,self.state())
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='CANCEL'));self.assertEqual(before,self.state())
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      result=load_environment(self.scene);self.assertEqual(saved,result.data['facilities'][fid]);self.assertNotIn(ARCHIVE_KEY,result.data['villages'][owner]['extensions'])
      self.assertEqual(original,text.as_string());self.assertEqual(shader,capture(source));self.health()
      # Exercise a saved import mapping through the same real operator; the
      # village merge that creates this mapping is covered by the pure test.
      from building_creator.core.facility_archive import MAPPING_KEY
      settings.facility_action='REMOVE';settings.facility_selection_id=fid
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      mapped_id=new_id('fac');env=load_environment(self.scene)
      mapped=env.edited(lambda d:d['villages'][owner]['extensions'].update({MAPPING_KEY:{'version':'1.0.0','facilities':{fid:{fid:mapped_id}}}}))
      self.publish({'environment':mapped,'city':load_city(self.scene)})
      settings.facility_action='RESTORE';settings.facility_retired_id=fid
      mapped_export=Path(tempfile.gettempdir())/'facility-mapped-export-test.json'
      before_mapped=self.state()
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_export_assets(filepath=str(mapped_export)))
      self.assertEqual(mapped_id,validate_facility_export(json.loads(mapped_export.read_text(encoding='utf8')))['payload']['facility_id'])
      self.assertEqual(before_mapped,self.state())
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
      self.assertEqual(mapped_id,_drafts[self.scene.as_pointer()]['proposal']['report']['facility_id'])
      self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
      actual=load_environment(self.scene).data['facilities'][mapped_id];expected=deepcopy(saved);expected['facility_id']=mapped_id
      self.assertEqual(expected,actual);self.assertEqual(original,text.as_string());self.health()
    finally:cancel_all()
 def test_copied_facility_plan_material_and_failed_commit_restore(self):
    from copy import deepcopy
    from test_facility_asset_candidates import fixture as asset_fixture
    from building_creator.application.commands.village_assets import record
    from building_creator.application.commands.material_resources import ASSET_KEY,CAPABILITY
    from building_creator.application.commands.facility_asset_candidates import candidate
    from building_creator.blender.material_resources import capture
    from building_creator.core.facilities import mount
    self.setup_facility();q=proposal(self.scene);self.publish(q);fid=q['report']['facility_id'];env=load_environment(self.scene);city=load_city(self.scene)
    source=bpy.data.materials.new('User asset original');source.use_nodes=True
    node=next(n for n in source.node_tree.nodes if n.type=='BSDF_PRINCIPLED');node.inputs['Base Color'].default_value=(.18,.4,.7,1)
    shader=capture(source);value=asset_fixture();asset=deepcopy(value['asset']);mesh=deepcopy(value['realization'])
    for vertex in mesh['vertices']:vertex[1]*=.975
    asset['compatibility']['size_range']['min'][1]=.78;asset['compatibility']['size_range']['max'][1]=.78
    mesh['material_resources']={'body':shader['sha256']};asset['extensions']['org.buildingcreator.geometry']=deepcopy(mesh);asset['extensions'][ASSET_KEY]={shader['sha256']:shader};asset['compatibility']['required_capabilities']=[CAPABILITY]
    copied=record(asset,mesh);d=env.to_dict();d['version']='1.33.0';facility=d['facilities'][fid];facility['asset_copy']=copied;facility['asset_binding']=candidate(copied,'VENDING_DRINK')['binding'];mount(facility,facility['support'])
    from building_creator.core.environment import EnvironmentDocument
    desired=EnvironmentDocument(d);before=self.state();resources=inventory();native=snapshots(self.scene)
    persist=EnvironmentAdapter.persist
    def fail(adapter,*args):persist(adapter,*args);raise RuntimeError('injected facility material rollback')
    with patch.object(EnvironmentAdapter,'persist',fail),self.assertRaisesRegex(Exception,'injected facility material rollback'):
      self.publish({'environment':desired,'city':city})
    self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,snapshots(self.scene));self.assertEqual(shader,capture(source))
    self.publish({'environment':desired,'city':city});plan=load_environment_plan(self.scene)
    entry=next(e for e in plan.components if e.component['semantic']=='facility:'+fid)
    support=next(e for e in plan.components if e.component['semantic']=='facility-support:'+fid)
    obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
    self.assertEqual(shader,capture(obj.data.materials[0]));self.assertIsNot(obj.data.materials[0],source)
    self.assertEqual(1,len([o for o in self.scene.objects if o.get('bc_environment_component')==support.component_id]));self.assertEqual(shader,capture(source));self.health()
 def test_registered_candidate_inspection_is_read_only_and_does_not_cancel_other_draft(self):
    from test_facility_asset_candidates import fixture as asset_fixture
    from building_creator.core.values import canonical_json
    from building_creator.operators.facilities import _asset_candidates,_drafts,cancel_all
    self.setup_facility();q=proposal(self.scene);self.publish(q);fid=q['report']['facility_id']
    settings=self.scene.bc_environment;settings.facility_action='MOVE';settings.facility_selection_id=fid
    asset=asset_fixture()['asset'];text=bpy.data.texts.new('Candidate Asset');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset))
    self.scene.bc_settings.asset_choice=asset['asset_id']+'@'+asset['version']
    before=self.state();resources=inventory();raw=text.as_string()
    self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'))
    self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(raw,text.as_string())
    result=_asset_candidates[self.scene.as_pointer()];self.assertEqual(fid,result['facility_id']);self.assertEqual(asset['asset_id'],result['result']['binding']['asset_id'])
    _drafts[self.scene.as_pointer()]={'sentinel':'keep'}
    try:
      settings.facility_selection_id='missing'
      self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='ASSET_INSPECT'))
      self.assertEqual({'sentinel':'keep'},_drafts[self.scene.as_pointer()])
      self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(raw,text.as_string())
    finally:cancel_all()
 def test_facility_cross_ground_collision_uses_world_height_and_preserves_ids(self):
    from copy import deepcopy
    from building_creator.core.values import new_id
    self.setup_facility();e=load_environment(self.scene);s=self.scene.bc_environment;r=s.facility_region_id;other_ground=new_id('gnd');other_region=new_id('region');gid=e.data['regions'][r]['ground_id']
    def layer(d):
      d['grounds'][other_ground]=deepcopy(d['grounds'][gid]);d['regions'][other_region]=deepcopy(d['regions'][r]);d['regions'][other_region]['ground_id']=other_ground
    e=e.edited(layer);self.publish({'environment':e,'city':load_city(self.scene)});q=proposal(self.scene);self.assertFalse(q['blocked']);self.publish(q);first=q['report']['facility_id'];before=self.state();s.facility_region_id=other_region;blocked=proposal(self.scene);self.assertTrue(blocked['blocked']);self.assertIn(first,str(blocked['report']['reasons']));self.assertEqual(before,self.state())
    e=load_environment(self.scene).edited(lambda d:d['grounds'][other_ground]['origin'].__setitem__(2,4));self.publish({'environment':e,'city':load_city(self.scene)});q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);self.publish(q);self.health();doc=load_environment(self.scene);self.assertEqual(2,len(doc.data['facilities']));self.assertIn(first,doc.data['facilities']);levels=sorted(v['position'][2] for v in doc.data['facilities'].values());self.assertAlmostEqual(4,levels[1]-levels[0],places=5)
 def setup_facility(self):
    e,c,p,s,k,b=fixture(False);self.publish({'environment':e,'city':c},blueprints={b.building_id:b});settings=self.scene.bc_environment;settings.facility_region_id=e.data['parcels'][p]['region_id'];settings.facility_action='CREATE';settings.facility_kind='VENDING_DRINK';settings.facility_position=(18,8);settings.facility_yaw=0;return p,s,k,b
 def health(self):
    e,c=load_environment(self.scene),load_city(self.scene);self.assertFalse(reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(e.building_id)));self.assertFalse(reconcile(c.plan(e.data['frames']),CityAdapter(self.scene).bindings(c.building_id)));contacts(self.scene,e,load_environment_plan(self.scene))
 def test_facility_four_actual_assets_keep_existing_and_move_with_unknown_data(self):
    p,s,k,b=self.setup_facility();e=load_environment(self.scene);old_plan=load_environment_plan(self.scene);before={o.as_pointer():facts(o) for o in EnvironmentAdapter(self.scene).objects(e.building_id)};city=load_city(self.scene).dumps();source={o.as_pointer():o.data.as_pointer() if o.data else None for o in source_scene(b.building_id).objects};settings=self.scene.bc_environment;ids=[]
    for kind,y in [('VENDING_DRINK',8),('VENDING_CUP',13),('BENCH',19),('BIN',25)]:
      settings.facility_kind=kind;settings.facility_position=(18,y);q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']['reasons']);ids.append(q['report']['facility_id']);self.publish(q);self.health();entry=next(x for x in load_environment_plan(self.scene).components if x.component['semantic']=='facility:'+ids[-1]);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);self.assertGreater(len(obj.data.polygons),70);self.assertTrue(all(m and m.get('bc_material_fingerprint') for m in obj.data.materials))
      if kind=='VENDING_DRINK':
        self.assertEqual('1.0.1',load_environment(self.scene).data['facilities'][ids[-1]]['asset_binding']['asset_version']);glass=obj.data.materials[entry.geometry_value('materials').index('facility_glass')];shader=next(n for n in glass.node_tree.nodes if n.type=='BSDF_PRINCIPLED');self.assertAlmostEqual(.12,shader.inputs['Alpha'].default_value,places=6);self.assertEqual(0,shader.inputs['Transmission Weight'].default_value)
    self.assertEqual(city,load_city(self.scene).dumps());self.assertTrue(all(facts(o)==before[o.as_pointer()] for o in self.scene.objects if o.as_pointer() in before));self.assertEqual(source,{o.as_pointer():o.data.as_pointer() if o.data else None for o in source_scene(b.building_id).objects})
    fid=ids[-1];entry=next(x for x in load_environment_plan(self.scene).components if x.component['semantic']=='facility:'+fid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);obj['future_facility_data']={'keep':[3]};pointer=obj.as_pointer();settings.facility_action='MOVE';settings.facility_selection_id=fid;settings.facility_position=(18.3,25.1);settings.facility_yaw=.2;q=proposal(self.scene);self.publish(q);self.health();obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);self.assertEqual(pointer,obj.as_pointer());self.assertEqual([3],list(obj['future_facility_data']['keep']));settings.facility_action='REMOVE'
    with self.assertRaisesRegex(ValueError,'사용자'):proposal(self.scene)
 def test_facility_preview_lifecycle_faults_real_write_cancel_and_silent_corruption_restore(self):
    self.setup_facility();before=self.state();native=snapshots(self.scene);resources=inventory();bpy.ops.building_creator.facility_edit(action='PREVIEW');bpy.ops.building_creator.facility_edit(action='CANCEL');self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory());q=proposal(self.scene)
    for phase in ('BEFORE','PRECOMMIT'):
      def fault(at):
        if at==phase:raise RuntimeError('Facility fault '+phase)
      with self.assertRaises(Exception):self.publish(q,fault=fault)
      self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory())
    apply=EnvironmentAdapter.apply;stop=Event()
    def wrote(adapter,change,context):
      value=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('facility:'):stop.set()
      return value
    with patch.object(EnvironmentAdapter,'apply',wrote),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
    self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory())
    def corrupt(adapter,change,context):
      value=apply(adapter,change,context)
      if change.after and change.after.component['semantic'].startswith('facility:'):
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id);obj.data.vertices[0].co.z+=.02
      return value
    with patch.object(EnvironmentAdapter,'apply',corrupt),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory())
    persist=EnvironmentAdapter.persist
    def failed(adapter,*args):persist(adapter,*args);raise RuntimeError('Facility persisted failure')
    with patch.object(EnvironmentAdapter,'persist',failed),self.assertRaises(Exception):self.publish(q)
    self.assertEqual(before,self.state());self.assertEqual(native,snapshots(self.scene));self.assertEqual(resources,inventory());self.health()
 def test_facility_locks_late_changes_blocked_candidate_and_unmanaged_obstacle(self):
    self.setup_facility();settings=self.scene.bc_environment;q=proposal(self.scene);self.publish(q);fid=q['report']['facility_id'];settings.facility_action='MOVE';settings.facility_selection_id=fid;settings.facility_position=(18.4,8);entry=next(x for x in load_environment_plan(self.scene).components if x.component['semantic']=='facility:'+fid);obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);obj['bc_locked']=True
    with self.assertRaises(ValueError):proposal(self.scene)
    del obj['bc_locked'];q=proposal(self.scene);obj['late_attachment']={'keep':True}
    with self.assertRaises(ValueError):q['validate']()
    del obj['late_attachment'];obj['existing_nested']={'values':[1,2]};q=proposal(self.scene);obj['existing_nested']['values'][0]=3
    with self.assertRaises(ValueError):q['validate']()
    obj['existing_nested']['values'][0]=1;settings.facility_action='CREATE';settings.facility_position=(18,8);blocked=proposal(self.scene);self.assertTrue(blocked['blocked']);self.assertIn(fid,str(blocked['report']['reasons']));settings.facility_position=(18,15)
    mesh=bpy.data.meshes.new('User obstacle');mesh.from_pydata([[17.5,14.5,0],[18.5,14.5,0],[18.5,15.5,0],[17.5,15.5,0],[17.5,14.5,2],[18.5,14.5,2],[18.5,15.5,2],[17.5,15.5,2]],[],[[0,1,2,3],[4,5,6,7]]);obstacle=bpy.data.objects.new('User obstacle',mesh);self.scene.collection.objects.link(obstacle);self.scene.view_layers[0].update()
    with self.assertRaisesRegex(ValueError,'사용자 자원'):proposal(self.scene)
    self.assertEqual(obstacle.data,mesh);self.assertEqual(8,len(mesh.vertices))
