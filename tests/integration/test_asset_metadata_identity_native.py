"""Installed Asset value preservation through actual preset/import application."""
from copy import deepcopy
from pathlib import Path
from test_preset_asset_closure_native import PresetAssetClosureNative
from test_preset_asset_closure import PresetAssetClosureTests
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.persistence import presets
from building_creator.blender.village_runtime import inventory
from building_creator.application.commands import village_assets as resources
from building_creator.application.commands.designs import capture_preset
from building_creator.core.design_identity import imported
from building_creator.core.values import new_id


class AssetMetadataIdentityNative(PresetAssetClosureNative):
    def setUp(self):
        self.previous=bpy.context.window.scene;self.scene=bpy.data.scenes.new('Private opaque Asset metadata');bpy.context.window.scene=self.scene;self.ids=inventory();self.helper=PresetAssetClosureTests()
        incoming,_,_,_=self.helper.portable('Native incoming namespace')
        _,_,_,source=self.helper.portable('Native opaque metadata source',rich=True)
        asset=deepcopy(source['asset']);asset['ports'][0]['capacity']['vendor_opaque_owner_id']=incoming.building_id
        record=resources.record(asset,source['realization'])
        self.bp,_,self.cid,self.record=self.helper.portable('unused',record)
        self.bp,self.plan,_=runtime.service(self.scene).generate(self.bp);synchronize(self.scene.bc_settings,self.bp)
        self.obj=next(o for o in self.scene.objects if o.get('bc_component_id')==self.cid)
        for o in self.scene.objects:o.select_set(False)
        self.obj.select_set(True);self.scene.view_layers[0].objects.active=self.obj
        self.root=Path(bpy.app.tempdir)/('library-'+self.bp.building_id);self.root.mkdir()
        incoming=incoming.edited(lambda d:d['parameters'].update({'material.color':[.24,.39,.30,1]}))
        self.path=presets.save(capture_preset(incoming,'Native incoming'),self.root)

    def test_independent_native_import_keeps_capacity_value_but_changes_local_identity(self):
        fork=imported(self.bp,new_id('bldg'));old=self.bp.component(self.cid);slot=old['slot_key']
        bp,plan,_=runtime.service(self.scene).generate(fork)
        new=next(c for c in bp.to_dict()['components'].values() if c['slot_key']==slot)
        self.assertNotEqual(old['component_id'],new['component_id']);self.assertNotEqual(old['ports'][0]['port_id'],new['ports'][0]['port_id'])
        self.assertEqual(old['ports'][0]['capacity'],new['ports'][0]['capacity']);self.assertEqual([self.record],bp.to_dict()['extensions'][resources.KEY]['records'])
        import json
        observed={'blueprint':new,'planned':plan.by_id[new['component_id']].component}
        (Path(bpy.app.tempdir)/'native-import-comparison.json').write_text(json.dumps(observed,indent=2),encoding='utf8')
        # The generator adds derived rule_values to planned parameters; that
        # is not an authoritative metadata change. Check both layers exactly.
        planned=observed['planned'];parameters=deepcopy(planned['parameters'])
        self.assertEqual({},parameters.pop('rule_values'));self.assertEqual(new['parameters'],parameters)
        for field in ('anchors','ports','clearances','component_id','host_id','transform'):
            self.assertEqual(new[field],planned[field])
        self.assertEqual([],runtime.service(self.scene).health(bp,plan))
        self.assertEqual(self.bp.dumps(),load_blueprint(self.bp.building_id).dumps());self.assertEqual(self.plan.manifest(),load_plan(self.bp.building_id).manifest())

    def test_after_document_publication_fault_cancel_restore_exact_raw_text_and_resources(self):
        from unittest.mock import patch
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter
        from building_creator.blender import thumbnail_jobs
        from building_creator.operators import jobs
        # An existing dormant OBJECT material under a DATA-linked slot is user
        # data too. Rollback must restore it, not just clear all dormant slots.
        wall=next(o for o in self.scene.objects if o.type=='MESH' and any(s.material and s.material.get('bc_material_role')=='wall' for s in o.material_slots))
        user_material=bpy.data.materials.new('Existing dormant user material')
        wall.material_slots[0].link='OBJECT';wall.material_slots[0].material=user_material;wall.material_slots[0].link='DATA'
        # Deliberately valid, noncanonical whitespace must survive rollback;
        # equivalent decoded documents alone are insufficient evidence.
        for text in bpy.data.texts:
            if text.get('bc_building_id')==self.bp.building_id and text.get('bc_role') in ('blueprint','manifest'):
                text.from_string('\n'+text.as_string()+'\n  ')
        # Plan storage2 is the existing canonical line transport. Keep that
        # actual input framing, and verify its exact raw bytes on rollback too.
        raw=lambda:{t['bc_role']:t.as_string() for t in bpy.data.texts if t.get('bc_building_id')==self.bp.building_id}
        before=raw();ids=inventory();signature=BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id);users={m.as_pointer():m.users for m in bpy.data.materials}
        persist=BlenderExecutionAdapter.persist_steps
        with patch.object(thumbnail_jobs,'design') as thumbs:
            for mode in ('FAIL','CANCEL'):
                observed=[]
                def interrupted(adapter,blueprint,plan):
                    yield from persist(adapter,blueprint,plan)
                    # Both authority Text IDs really changed before the fault.
                    self.assertNotEqual(before,raw());self.assertEqual(blueprint.dumps(),load_blueprint(blueprint.building_id).dumps())
                    self.assertEqual(self.bp.component(self.cid)['ports'],blueprint.component(self.cid)['ports']);observed.append(True)
                    if mode=='FAIL':raise RuntimeError('Injected after preset document publication')
                    next(iter(jobs._active))._task.request_cancel()
                with patch.object(BlenderExecutionAdapter,'persist_steps',interrupted):self.start();state=self.drain()
                self.assertTrue(observed,runtime.monitor.recent()[0]);self.assertEqual('ROLLED_BACK' if mode=='FAIL' else 'CANCELLED',state)
                current=inventory()
                extra={kind:[{'name':v.name,'users':v.users,'fake':v.use_fake_user} for v in getattr(bpy.data,kind) if v.as_pointer() in current[kind]-ids[kind]] for kind in current if current[kind]!=ids[kind]}
                import json
                (Path(bpy.app.tempdir)/('persist-'+mode+'-resource-difference.json')).write_text(json.dumps({'extra':extra,'signature_equal':signature==BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id)},indent=2),encoding='utf8')
                self.assertEqual(before,raw());self.assertEqual(ids,current);self.assertEqual(signature,BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id))
                self.assertEqual(users,{m.as_pointer():m.users for m in bpy.data.materials})
                self.assertEqual(self.plan.manifest(),load_plan(self.bp.building_id).manifest());thumbs.assert_not_called()
