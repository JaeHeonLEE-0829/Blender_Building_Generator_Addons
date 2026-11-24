"""Existing whole-preset operator must keep protected copied Asset closure."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import time,unittest
import bpy
from test_preset_asset_closure import PresetAssetClosureTests
from building_creator.blender import runtime,thumbnail_jobs
from building_creator.blender.adapters.execution import load_blueprint,load_plan,object_facts,BlenderExecutionAdapter
from building_creator.blender.persistence import presets
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.village_runtime import inventory
from building_creator.application.commands.designs import capture_preset
from building_creator.application.commands import village_assets
from building_creator.operators import jobs


class PresetAssetClosureNative(unittest.TestCase):
    def setUp(self):
        self.previous=bpy.context.window.scene;self.scene=bpy.data.scenes.new('Private copied preset transition');bpy.context.window.scene=self.scene
        self.ids=inventory();self.helper=PresetAssetClosureTests()
        self.bp,_,self.cid,self.record=self.helper.portable('Native retained window',rich=True)
        self.bp,self.plan,_=runtime.service(self.scene).generate(self.bp)
        synchronize(self.scene.bc_settings,self.bp)
        self.obj=next(o for o in self.scene.objects if o.get('bc_component_id')==self.cid)
        for o in self.scene.objects:o.select_set(False)
        self.obj.select_set(True);self.scene.view_layers[0].objects.active=self.obj
        self.root=Path(bpy.app.tempdir)/('library-'+self.bp.building_id);self.root.mkdir()
        incoming,_,_,_=self.helper.portable('Native incoming window')
        # Exercise an actual native write, not only an authority/resource edit.
        incoming=incoming.edited(lambda d:d['parameters'].update({'material.color':[.24,.39,.30,1]}))
        self.path=presets.save(capture_preset(incoming,'Native incoming'),self.root)

    def tearDown(self):
        jobs.cancel_all();bpy.context.window.scene=self.previous
        for o in list(self.scene.objects):bpy.data.objects.remove(o,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for kind in ('texts','collections','meshes','materials','images','node_groups'):
            values=getattr(bpy.data,kind)
            for v in list(values):
                if v.as_pointer() not in self.ids[kind] and v.users==0:values.remove(v)

    def drain(self):
        end=time.monotonic()+90
        while jobs._active:
            op=next(iter(jobs._active));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>end:raise TimeoutError('Preset transition did not finish')
        return runtime.monitor.recent()[0]['state']

    def start(self,path=None):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.design_transition(preset_path=str(path or self.path),building_id=self.bp.building_id,expected_hash=self.bp.hash,save_before='DISCARD'))

    def test_explicit_preset_asset_copy_and_direct_edit_guard(self):
        from building_creator.operators.presets import save_design
        from building_creator.assets import AssetRegistry
        from building_creator.blender import village_assets as native_assets
        from building_creator.application.commands.designs import validate_preset
        asset=self.record['asset'];registry=AssetRegistry();registry.register(asset)
        key=(asset['asset_id'],asset['version']);geometry=deepcopy(self.record['realization'])
        unfrozen=self.bp.edited(lambda d:(d['extensions'].pop(village_assets.KEY),d['generator'].update(generator_api_version=2)))
        original=unfrozen.dumps();before=inventory();facts=object_facts(self.obj)
        with patch.object(presets,'directory',return_value=self.root),patch.object(thumbnail_jobs,'preset'),patch.object(native_assets,'registry',return_value=registry),patch.object(native_assets,'source_snapshots',return_value={key:geometry}):
            path=save_design(unfrozen,'Explicit copied asset',include_assets=True);saved=validate_preset(presets.read(path))
            self.assertEqual(original,unfrozen.dumps());self.assertEqual(before,inventory());self.assertEqual(facts,object_facts(self.obj))
            self.assertEqual([self.record],saved.to_dict()['extensions'][village_assets.KEY]['records'])
            files=set(self.root.glob('*.json'));self.obj.data.vertices[0].co.x+=.125;changed=object_facts(self.obj)
            with self.assertRaisesRegex(ValueError,'직접 편집'):save_design(unfrozen,'Do not overwrite',include_assets=True)
            self.assertEqual(files,set(self.root.glob('*.json')));self.assertEqual(changed,object_facts(self.obj))

    def test_explicit_preset_copy_reads_actual_registered_asset(self):
        from building_creator.operators.presets import save_design
        from building_creator.core.values import canonical_json
        from building_creator.application.commands.designs import validate_preset
        asset=deepcopy(self.record['asset']);asset.setdefault('extensions',{})['org.buildingcreator.geometry']=deepcopy(self.record['realization'])
        text=bpy.data.texts.new('Explicit user asset');text['bc_role']='asset';text['bc_asset_id']=asset['asset_id'];text.write(canonical_json(asset))
        unfrozen=self.bp.edited(lambda d:(d['extensions'].pop(village_assets.KEY),d['generator'].update(generator_api_version=2)))
        before=inventory();original=text.as_string()
        with patch.object(presets,'directory',return_value=self.root),patch.object(thumbnail_jobs,'preset'):
            path=save_design(unfrozen,'Actual registered asset',include_assets=True)
        saved=validate_preset(presets.read(path));records=saved.to_dict()['extensions'][village_assets.KEY]['records']
        self.assertEqual(1,len(records));self.assertEqual(asset,records[0]['asset']);self.assertEqual(self.record['realization'],records[0]['realization'])
        self.assertEqual(original,text.as_string());self.assertEqual(before,inventory())

    def test_existing_operator_retains_bound_geometry_metadata_and_local_ids(self):
        old=self.bp.component(self.cid);facts=object_facts(self.obj);pointer=self.obj.as_pointer();raw=self.bp.dumps()
        with patch.object(thumbnail_jobs,'design'):self.start();self.assertEqual('SUCCESS',self.drain())
        bp=load_blueprint(self.bp.building_id);plan=load_plan(bp.building_id)
        self.assertNotEqual(raw,bp.dumps());self.assertEqual(old,bp.component(self.cid));self.assertEqual(pointer,self.obj.as_pointer());self.assertEqual(facts,object_facts(self.obj))
        self.assertIn(self.record,bp.to_dict()['extensions'][village_assets.KEY]['records']);self.assertEqual([],runtime.service(self.scene).health(bp,plan))

    def test_actual_write_failure_and_cancel_restore_raw_plan_and_all_native_resources(self):
        signature=BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id);ids=inventory();apply=BlenderExecutionAdapter.apply
        with patch.object(thumbnail_jobs,'design'):
            for mode in ('FAIL','CANCEL'):
                seen=[]
                def interrupted(adapter,*args):
                    result=apply(adapter,*args);seen.append(True)
                    if mode=='FAIL':raise RuntimeError('Injected preset closure publication fault')
                    next(iter(jobs._active))._task.request_cancel();return result
                with patch.object(BlenderExecutionAdapter,'apply',interrupted):self.start();state=self.drain()
                self.assertTrue(seen);self.assertEqual('ROLLED_BACK' if mode=='FAIL' else 'CANCELLED',state)
                self.assertEqual(self.bp.dumps(),load_blueprint(self.bp.building_id).dumps());self.assertEqual(self.plan.manifest(),load_plan(self.bp.building_id).manifest());self.assertEqual(ids,inventory());self.assertEqual(signature,BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id))

    def test_immutable_metadata_conflict_blocks_before_scene_write(self):
        from building_creator.core.values import digest
        other=deepcopy(self.record);other['asset']['display_name']={'en':'Conflicting immutable source'};other['document_sha256']=digest(other['asset'])
        incoming,_,_,_=self.helper.portable('unused',other);path=presets.save(capture_preset(incoming,'Conflict'),self.root)
        ids=inventory();facts=object_facts(self.obj)
        with patch.object(thumbnail_jobs,'design'):self.start(path);self.assertEqual('FAILED',self.drain())
        self.assertEqual(self.bp.dumps(),load_blueprint(self.bp.building_id).dumps());self.assertEqual(self.plan.manifest(),load_plan(self.bp.building_id).manifest());self.assertEqual(ids,inventory());self.assertEqual(facts,object_facts(self.obj))

    def test_disk_preset_roundtrip_keeps_owned_records_and_rebuilds_without_provider(self):
        from building_creator.application.services.building import BuildingService
        from building_creator.application.services.diagnostics import Diagnostics
        from building_creator.application.commands.designs import validate_preset
        with patch.object(thumbnail_jobs,'design'):self.start();self.assertEqual('SUCCESS',self.drain())
        bp=load_blueprint(self.bp.building_id);plan=load_plan(bp.building_id)
        path=presets.save(capture_preset(bp,'Protected result'),self.root);decoded=presets.read(path);copy=validate_preset(decoded)
        rebuilt,new,_=BuildingService(None,Diagnostics()).prepare(copy)
        self.assertEqual(bp.component(self.cid),rebuilt.component(self.cid))
        # capture_preset intentionally omits recovery snapshots. Its document
        # hash differs, while deterministic component payloads must not.
        a=plan.manifest();b=new.manifest();a.pop('input_hash');b.pop('input_hash')
        self.assertEqual(a,b);self.assertEqual(rebuilt.hash,new.input_hash)
        self.assertEqual(bp.to_dict()['extensions'][village_assets.KEY],rebuilt.to_dict()['extensions'][village_assets.KEY])
