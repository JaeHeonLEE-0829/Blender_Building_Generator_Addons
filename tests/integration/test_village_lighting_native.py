"""Portable HDRI transport and exact resource/native rollback in isolated scenes."""
from pathlib import Path
from unittest.mock import patch
import bpy,hashlib
from test_village_bundles_native import VillageBundlesNative
from building_creator.blender.persistence import villages,village_resources as resources
from building_creator.application.commands import village_resources as transport
from building_creator.application.commands.village import capture,merge
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,verify_capture
from building_creator.blender import look_runtime as look,thumbnail_jobs
from building_creator.blender.adapters.scene_look import load_look,world_facts

class VillageLightingNative(VillageBundlesNative):
    def test_backup_review_compares_lighting_bytes_without_granting_deletion(self):
        from building_creator.operators.village import _backup_reviews,cancel_all
        from building_creator.core.values import canonical_json
        e,c,owner,path,_=self.bundle();preset=transport.export(capture(e,c,owner,{},name='Village name differs'),resources.capture(self.scene,'Portable village'))
        target=self.root/'lighting-review.bcvillage.json';target.write_text(canonical_json(preset),encoding='utf8');raw=self.raw();native=inventory();original=path.read_bytes();world=self.scene.world;lookraw=self.scene['bc_scene_look_document']
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village_backup_review(filepath=str(target),village_id=owner));result=_backup_reviews[self.scene.as_pointer()]['result']
            self.assertTrue(result['documents_equal'],result);self.assertIn('resources.lighting',result['tested_resources']);self.assertFalse(result['deletion_authorized'])
            self.assertEqual(raw,self.raw());self.assertEqual(native,inventory());self.assertEqual(original,path.read_bytes());self.assertEqual(world,self.scene.world);self.assertEqual(lookraw,self.scene['bc_scene_look_document'])
            path.write_bytes(original+b'changed')
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village_backup_review(filepath=str(target),village_id=owner));self.assertEqual(original+b'changed',path.read_bytes());self.assertEqual(raw,self.raw());self.assertEqual(native,inventory())
        finally:cancel_all()

    def bundle(self):
        e,c,owner=self.shared();path=self.root/'original.exr';image=bpy.data.images.new('Owned village HDRI',width=16,height=8,float_buffer=True);image.pixels=[v for y in range(8) for x in range(16) for v in (.1+x*.1,.2,.05+y*.1,1.)];image.filepath_raw=str(path);image.file_format='OPEN_EXR';image.save();bpy.data.images.remove(image)
        look.load_controls(self.scene);s=self.scene.bc_environment;s.look_mode='HDRI';s.look_hdri=str(path);s.look_strength=.65
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_controls(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_confirm())
        source=capture(e,c,owner,{});preset=transport.export(source,resources.capture(self.scene,'Portable village'));return e,c,owner,path,preset
    def tearDown(self):
        look.cancel(self.scene);super().tearDown()
    def test_lighting_public_export_default_World_preserved_import_and_explicit_load(self):
        e,c,owner,hdri,preset=self.bundle();before=hdri.read_bytes();raw_look=self.scene['bc_scene_look_document'];world=self.scene.world;world_signature=world_facts(world,2)
        export_path=self.root/'UI-operator-export.bcvillage.json'
        with patch.object(thumbnail_jobs,'village'):
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=owner,filepath=str(export_path),name='Source copied light',include_lighting=True))
        source,binding=villages.read(export_path);self.assertEqual('1.2.0',source['version']);self.assertEqual(before,resources.transport.lighting(source['payload']['resources']['lighting'])[1]);self.assertEqual(before,hdri.read_bytes())
        self.scene.cursor.location=(150,0,0);raw=self.raw();native=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(export_path)))
        from building_creator.operators.village import _drafts
        draft=_drafts[self.scene.as_pointer()];package=draft['resource_package'];target=Path(package['root']);planned=draft['result'][0].dumps();self.assertFalse(target.exists());self.assertEqual(raw,self.raw());self.assertEqual(native,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertFalse(target.exists());self.assertEqual(native,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(export_path)));draft=_drafts[self.scene.as_pointer()];package=draft['resource_package'];planned=draft['result'][0].dumps()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(planned,load_environment(self.scene).dumps());self.assertEqual(raw_look,self.scene['bc_scene_look_document']);self.assertEqual(world,self.scene.world);self.assertEqual(world_signature,world_facts(world,2))
        copied=Path(package['root'])/'environment.exr';self.assertEqual(before,copied.read_bytes());self.assertNotEqual(copied.resolve(),hdri.resolve());self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='LIGHTING'));self.assertEqual(str(copied),self.scene.bc_environment.look_hdri);self.assertEqual(world,self.scene.world)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_controls(action='PREVIEW'));self.assertEqual({'FINISHED'},bpy.ops.building_creator.scene_look_controls(action='CANCEL'));self.assertEqual(raw_look,self.scene['bc_scene_look_document']);verify_capture(self.scene,load_environment(self.scene),load_city(self.scene));self.assertEqual(before,hdri.read_bytes())
        copied.write_bytes(before+b'changed copy')
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='LIGHTING'));self.assertEqual(before,hdri.read_bytes());self.assertEqual(world,self.scene.world)
    def test_lighting_resource_phase_cancel_native_apply_and_persist_failure_restore_exact(self):
        e,c,owner,hdri,preset=self.bundle();d,t,_,v=merge(e,c,preset,[150,0,0]);d,package=resources.prepare(d,v,preset['payload']['resources']);raw=self.raw();native=inventory();lookraw=self.scene['bc_scene_look_document'];world=self.scene.world;source=hdri.read_bytes();root=Path(package['root'])
        for phase in ('BEFORE','RESOURCE','PRECOMMIT'):
            seen=[]
            def fail(at):
                seen.append(at)
                if at==phase:raise RuntimeError('Owned resource failure '+phase)
            with self.subTest(phase=phase),self.assertRaises(Exception):self.publish(d,t,resource_package=package,fault=fail)
            self.assertIn(phase,seen)
            self.assertFalse(root.exists());self.assertEqual(raw,self.raw());self.assertEqual(native,inventory());self.assertEqual(lookraw,self.scene['bc_scene_look_document']);self.assertEqual(world,self.scene.world)
        flag=[False]
        def cancel(at):
            if at=='RESOURCE':flag[0]=True
        with self.assertRaises(Exception):self.publish(d,t,resource_package=package,fault=cancel,cancelled=lambda:flag[0])
        self.assertTrue(flag[0])
        self.assertFalse(root.exists());self.assertEqual(raw,self.raw());self.assertEqual(native,inventory())
        for method in ('apply','persist'):
            original=getattr(EnvironmentAdapter,method);seen=[]
            def fail_native(adapter,*args):seen.append(method);original(adapter,*args);raise RuntimeError('Owned native fault '+method)
            with patch.object(EnvironmentAdapter,method,fail_native),self.assertRaises(Exception):self.publish(d,t,resource_package=package)
            self.assertIn(method,seen)
            self.assertFalse(root.exists());self.assertEqual(raw,self.raw());self.assertEqual(native,inventory())
        self.assertEqual(source,hdri.read_bytes());verify_capture(self.scene,e,c)
    def test_lighting_changed_new_resource_is_preserved_and_prevents_publication(self):
        e,c,owner,hdri,preset=self.bundle();d,t,_,v=merge(e,c,preset,[150,0,0]);d,package=resources.prepare(d,v,preset['payload']['resources']);raw=self.raw();native=inventory();root=Path(package['root']);copy=root/'environment.exr';changed=b'user changed exact newly-created copy'
        def edit(at):
            if at=='RESOURCE':copy.write_bytes(changed)
        with self.assertRaises(Exception):self.publish(d,t,resource_package=package,fault=edit)
        self.assertEqual(changed,copy.read_bytes());self.assertFalse((root/'preset.json').exists());self.assertEqual(raw,self.raw());self.assertEqual(native,inventory());verify_capture(self.scene,e,c)
    def test_lighting_invalid_native_image_restores_files_and_IDs_before_publication(self):
        from test_village_lighting_resources import fixture
        e,c,owner=self.shared();preset=transport.export(capture(e,c,owner,{}),fixture());d,t,_,v=merge(e,c,preset,[150,0,0]);d,package=resources.prepare(d,v,preset['payload']['resources']);raw=self.raw();native=inventory()
        with self.assertRaises(Exception):self.publish(d,t,resource_package=package)
        self.assertFalse(Path(package['root']).exists());self.assertEqual(raw,self.raw());self.assertEqual(native,inventory());verify_capture(self.scene,e,c)
    def test_lighting_resource_rollback_still_runs_if_native_cleanup_raises(self):
        from building_creator.blender import village_runtime
        e,c,owner,hdri,preset=self.bundle();d,t,_,v=merge(e,c,preset,[150,0,0]);d,package=resources.prepare(d,v,preset['payload']['resources']);raw=self.raw();native=inventory();seen=[]
        def fail(at):
            if at=='RESOURCE':seen.append(at);raise RuntimeError('Owned post-resource failure')
        with patch.object(village_runtime,'cleanup_new_unused',side_effect=RuntimeError('Owned cleanup failure')),self.assertRaisesRegex(RuntimeError,'cleanup failure'):self.publish(d,t,resource_package=package,fault=fail)
        self.assertEqual(['RESOURCE'],seen);self.assertFalse(Path(package['root']).exists());self.assertEqual(raw,self.raw());self.assertEqual(native,inventory());verify_capture(self.scene,e,c)
