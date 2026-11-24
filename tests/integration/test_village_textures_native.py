from pathlib import Path
from unittest.mock import patch
import bpy,hashlib
from test_village_assets_native import VillageAssetsNative
from building_creator.blender import runtime,thumbnail_jobs
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.adapters.city import source_scene,load_city
from building_creator.blender.adapters.environment import load_environment,EnvironmentAdapter
from building_creator.blender.village_runtime import inventory,verify_capture
from building_creator.application.services.building import BuildingService
from building_creator.application.commands.village import capture,merge
from building_creator.application.commands import village_textures as transport
from building_creator.blender.persistence import villages,village_textures as textures

class VillageTexturesNative(VillageAssetsNative):
    def bundle(self):
        e,c,owner,bp,obj,text=self.source();path=self.root/'original wall.png';im=bpy.data.images.new('Owned original wall image',width=16,height=16);im.pixels=[v for y in range(16) for x in range(16) for v in ((.8 if (x//4+y//4)%2 else .1),.25,.06,1.)];im.filepath_raw=str(path);im.file_format='PNG';im.save();bpy.data.images.remove(im)
        bp=bp.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':str(path),'material.texture_roughness_image':str(path),'material.texture_normal_image':str(path),'material.texture_height_image':str(path)}))
        with runtime.MutationGuard():bp,_,_=runtime.service(source_scene(bp.building_id)).generate(bp,load_plan(bp.building_id))
        self.publish(e,c);verify_capture(self.scene,e,c)
        from building_creator.blender.village_assets import capture as assets
        source=capture(e,c,owner,assets({bp.building_id:bp}));source['version']='1.3.0';p=transport.export(source,textures.capture({bp.building_id:bp}));return e,c,owner,bp,path,p
    def proposal(self,e,c,p):
        d,t,designs,owner=merge(e,c,p,[150,0,0]);designs,package=textures.prepare(designs,owner,p['payload']['texture_resources']);return d,t,designs,owner,package
    def test_exact_recovery_publishes_copied_textures_and_rolls_back_failure(self):
        from building_creator.application.commands.village import remove
        from building_creator.application.commands.village_exact_recovery import prepare
        from building_creator.operators.village import _drafts,cancel_all
        from test_village import VillageTests
        from building_creator.blender.adapters.city import create_source
        case=VillageTests();case.setUp();e,c,owner=case.group();original=self.root/'recovery-original.png'
        image=bpy.data.images.new('Recovery source image',width=4,height=4);image.pixels=[.2,.4,.6,1.]*16;image.filepath_raw=str(original);image.file_format='PNG';image.save();bpy.data.images.remove(image)
        bp=case.bp.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':str(original)}))
        with runtime.MutationGuard():bp,_,_=BuildingService(BlenderExecutionAdapter(create_source(bp.building_id)),runtime.diagnostics()).generate(bp)
        self.publish(e,c);verify_capture(self.scene,e,c)
        p=transport.export(capture(e,c,owner,{bp.building_id:bp}),textures.capture({bp.building_id:bp}));source_bytes=original.read_bytes()
        from building_creator.core.values import digest
        opaque_image=self.root/'opaque.png';image=bpy.data.images.new('Opaque source image',width=4,height=4);image.pixels=[.7,.1,.4,1.]*16;image.filepath_raw=str(opaque_image);image.file_format='PNG';image.save();bpy.data.images.remove(image)
        extra=transport.image(opaque_image.read_bytes(),'.png');p['payload']['texture_resources']['images'].append(extra)
        p['payload']['blueprints']['opaque_vendor']={'possible_image':'bcvillage-image://'+extra['name'],'keep':[owner,12]};p['sha256']=digest(p['payload'])
        bundle_path=villages.write(self.root/'exact-texture.bcvillage.json',p)
        deleted,town,_=remove(e,c,owner,remove_terrain=True);self.publish(deleted,town)
        q=prepare(deleted,town,p);designs,package=textures.prepare(q['blueprints'],owner,q['texture_resources'],allow_unused=True)
        with textures.thumbnail_inputs(q['blueprints'],q['texture_resources'],allow_unused=True) as thumbnail_designs:
            thumbnail_path=Path(thumbnail_designs[bp.building_id].parameters['material.texture_color_image']);self.assertEqual(source_bytes,thumbnail_path.read_bytes());self.assertEqual(opaque_image.read_bytes(),(thumbnail_path.parent/extra['name']).read_bytes())
        self.assertFalse(thumbnail_path.parent.exists())
        before=self.raw();ids=inventory();root=Path(package['root'])
        def fail(phase):
            if phase=='TEXTURE':raise RuntimeError('injected exact recovery texture failure')
        with self.assertRaisesRegex(RuntimeError,'injected exact recovery texture failure'):
            self.publish(q['environment'],q['city'],blueprints=designs,texture_package=package,fault=fail)
        self.assertFalse(root.exists());self.assertEqual(before,self.raw());self.assertEqual(ids,inventory());self.assertEqual(source_bytes,original.read_bytes())
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(bundle_path)))
            self.assertEqual(owner,_drafts[self.scene.as_pointer()]['result'][3]);self.assertFalse(root.exists())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.raw());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(bundle_path)))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
            restored=load_blueprint(bp.building_id);image_path=Path(restored.parameters['material.texture_color_image'])
            self.assertEqual(source_bytes,image_path.read_bytes());self.assertEqual(source_bytes,original.read_bytes());self.assertIn(owner,load_environment(self.scene).data['villages'])
            self.assertEqual(opaque_image.read_bytes(),(image_path.parent/extra['name']).read_bytes())
            output=self.root/'recovered-unknown-images.bcvillage.json'
            with patch.object(thumbnail_jobs,'village'):
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',filepath=str(output),village_id=owner,include_textures=True))
            resaved,_=villages.read(output);self.assertEqual(p['payload']['blueprints']['opaque_vendor'],resaved['payload']['blueprints']['opaque_vendor']);self.assertEqual(p['payload']['texture_resources'],resaved['payload']['texture_resources'])
            from building_creator.application.commands.village import SOURCE_RECORD
            self.assertNotIn('texture_guard_binding',resaved['payload']['environment']['villages'][owner]['extensions'][SOURCE_RECORD])
            current=load_environment(self.scene);town=load_city(self.scene)
            legacy=current.edited(lambda d:d['villages'][owner]['extensions'][SOURCE_RECORD].pop('texture_guard_binding'));self.publish(legacy,town)
            legacy_raw=self.raw();legacy_ids=inventory();unused=image_path.parent/extra['name'];unused_bytes=unused.read_bytes()
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='REBIND_IMAGES',village_id=owner,directory=str(self.root)))
            self.assertEqual(legacy_raw,self.raw());self.assertEqual(legacy_ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='REBIND_IMAGES',village_id=owner,directory=str(image_path.parent)))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(legacy_raw,self.raw());self.assertEqual(legacy_ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='REBIND_IMAGES',village_id=owner,directory=str(image_path.parent)))
            unused.write_bytes(unused_bytes+b'late edit')
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(legacy_raw,self.raw());self.assertEqual(legacy_ids,inventory());self.assertEqual(unused_bytes+b'late edit',unused.read_bytes());unused.write_bytes(unused_bytes)
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='REBIND_IMAGES',village_id=owner,directory=str(image_path.parent)))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'));self.assertIn('texture_guard_binding',load_environment(self.scene).data['villages'][owner]['extensions'][SOURCE_RECORD])
            with patch.object(thumbnail_jobs,'village'):
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',filepath=str(self.root/'rebound.bcvillage.json'),village_id=owner,include_textures=True))
            unused=image_path.parent/extra['name'];unused_bytes=unused.read_bytes();unused.write_bytes(unused_bytes+b'user edit');changed=self.root/'must-not-save.bcvillage.json'
            with patch.object(thumbnail_jobs,'village'):
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='SAVE',filepath=str(changed),village_id=owner,include_textures=True))
            self.assertFalse(changed.exists());self.assertEqual(unused_bytes+b'user edit',unused.read_bytes());unused.write_bytes(unused_bytes)
            imported=load_environment(self.scene);imported_city=load_city(self.scene);removed,remaining,_=remove(imported,imported_city,owner,remove_terrain=True);self.publish(removed,remaining)
            before_again=self.raw()
            image_path.write_bytes(b'user changed image')
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(bundle_path)))
            self.assertEqual(b'user changed image',image_path.read_bytes());self.assertEqual(before_again,self.raw())
            image_path.write_bytes(source_bytes);stat=image_path.stat()
            again=prepare(removed,remaining,p);reused,existing=textures.prepare(again['blueprints'],owner,again['texture_resources'],allow_existing=True,allow_unused=True)
            with self.assertRaisesRegex(RuntimeError,'injected exact recovery texture failure'):
                self.publish(again['environment'],again['city'],blueprints=reused,texture_package=existing,fault=fail)
            self.assertEqual(stat.st_mtime_ns,image_path.stat().st_mtime_ns);self.assertEqual(source_bytes,image_path.read_bytes());self.assertEqual(before_again,self.raw())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(bundle_path)))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
            self.assertEqual(stat.st_mtime_ns,image_path.stat().st_mtime_ns);self.assertEqual(source_bytes,image_path.read_bytes())
        finally:cancel_all()
    def test_backup_review_compares_actual_copied_images_and_asset_sources(self):
        from building_creator.operators.village import _backup_reviews,cancel_all
        from building_creator.core.values import canonical_json
        e,c,owner,bp,path,p=self.bundle();target=self.root/'review-textures.bcvillage.json';target.write_text(canonical_json(p),encoding='utf8')
        before=self.raw();ids=inventory();image_before=path.read_bytes()
        try:
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village_backup_review(filepath=str(target),village_id=owner))
            report=_backup_reviews[self.scene.as_pointer()]['result'];self.assertTrue(report['documents_equal'],report);self.assertEqual(['texture_resources'],report['tested_resources']);self.assertFalse(report['deletion_authorized'])
            self.assertEqual(before,self.raw());self.assertEqual(ids,inventory());self.assertEqual(image_before,path.read_bytes())
        finally:cancel_all()
    def test_textures_public_save_preview_cancel_import_and_all_actual_image_channels(self):
        e,c,owner,bp,path,p=self.bundle();raw=self.raw();ids=inventory();original=path.read_bytes();original_bp=load_blueprint(bp.building_id).dumps();export=self.root/'portable textures.bcvillage.json'
        with patch.object(thumbnail_jobs,'village'):
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='SAVE',village_id=owner,filepath=str(export),include_assets=True));self.assertFalse(export.exists())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=owner,filepath=str(export),include_assets=True,include_textures=True))
        preset,_=villages.read(export);self.assertEqual('1.4.0',preset['version']);self.assertEqual(original,transport.decode(preset['payload']['texture_resources']['images'][0]));self.assertEqual(original_bp,load_blueprint(bp.building_id).dumps())
        path.rename(path.with_suffix('.original-retained'))
        self.scene.cursor.location=(150,0,0)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(export)))
        from building_creator.operators.village import _drafts
        q=_drafts[self.scene.as_pointer()];target=Path(q['texture_package']['root']);self.assertFalse(target.exists());self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertFalse(target.exists());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(export)));q=_drafts[self.scene.as_pointer()];expected=[x.dumps() for x in q['result'][:2]];target=Path(q['texture_package']['root']);designs=q['result'][2]
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(expected,[load_environment(self.scene).dumps(),load_city(self.scene).dumps()]);self.assertEqual(original,next(target.iterdir()).read_bytes())
        for bid in designs:
            current=load_blueprint(bid);self.assertEqual(str(next(target.iterdir())),current.parameters['material.texture_color_image']);_,plan,_=BuildingService(None,runtime.diagnostics()).prepare(current);self.assertEqual({x.component_id:x.hash for x in plan.components},{x.component_id:x.hash for x in load_plan(bid).components})
            mats={m for o in source_scene(bid).objects if o.type=='MESH' for m in o.data.materials if m};images=[n.image for m in mats if m.use_nodes for n in m.node_tree.nodes if n.type=='TEX_IMAGE'];self.assertTrue(images);self.assertTrue(all(im and len(im.pixels)>0 for im in images));self.assertTrue({'sRGB','Non-Color'}<={im.colorspace_settings.name for im in images})
        verify_capture(self.scene,load_environment(self.scene),load_city(self.scene));self.assertEqual(original,path.with_suffix('.original-retained').read_bytes())
    def test_textures_phase_cancel_native_apply_persist_and_cleanup_failure_restore_exact(self):
        e,c,owner,bp,path,p=self.bundle();d,t,designs,_,package=self.proposal(e,c,p);raw=self.raw();ids=inventory();original=path.read_bytes();root=Path(package['root'])
        for phase in ('TEXTURE','SOURCE','PRECOMMIT'):
            seen=[]
            def fail(at):
                seen.append(at)
                if at==phase:raise RuntimeError('Owned texture failure '+phase)
            with self.assertRaises(Exception):self.publish(d,t,blueprints=designs,texture_package=package,fault=fail)
            self.assertIn(phase,seen);self.assertFalse(root.exists());self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        flag=[False]
        def cancel(at):
            if at=='TEXTURE':flag[0]=True
        with self.assertRaises(Exception):self.publish(d,t,blueprints=designs,texture_package=package,fault=cancel,cancelled=lambda:flag[0])
        self.assertTrue(flag[0]);self.assertFalse(root.exists());self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        for method in ('apply','persist'):
            original_method=getattr(EnvironmentAdapter,method);seen=[]
            def fail(adapter,*args):seen.append(method);original_method(adapter,*args);raise RuntimeError('Owned native texture fault')
            with patch.object(EnvironmentAdapter,method,fail),self.assertRaises(Exception):self.publish(d,t,blueprints=designs,texture_package=package)
            self.assertIn(method,seen);self.assertFalse(root.exists());self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        from building_creator.blender import village_runtime
        def fail(at):
            if at=='TEXTURE':raise RuntimeError('Owned texture failure')
        with patch.object(village_runtime,'cleanup_new_unused',side_effect=RuntimeError('Owned cleanup failure')),self.assertRaisesRegex(RuntimeError,'cleanup failure'):self.publish(d,t,blueprints=designs,texture_package=package,fault=fail)
        self.assertFalse(root.exists());self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());self.assertEqual(original,path.read_bytes());verify_capture(self.scene,e,c)
    def test_textures_changed_copy_preserved_and_changed_original_blocks_export(self):
        e,c,owner,bp,path,p=self.bundle();d,t,designs,_,package=self.proposal(e,c,p);raw=self.raw();ids=inventory();root=Path(package['root']);copy=root/package['resource']['images'][0]['name'];changed=b'Owned concurrent user edit'
        def edit(at):
            if at=='TEXTURE':copy.write_bytes(changed)
        with self.assertRaises(Exception):self.publish(d,t,blueprints=designs,texture_package=package,fault=edit)
        self.assertEqual(changed,copy.read_bytes());self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
        old=path.read_bytes();path.write_bytes(old+b'external modification')
        with self.assertRaisesRegex(ValueError,'원본 버전'):textures.capture({bp.building_id:bp})
        self.assertEqual(old+b'external modification',path.read_bytes());self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory())
    def test_textures_header_valid_but_undecodable_image_restores_files_and_native_IDs(self):
        e,c,owner,bp,path,p=self.bundle();old_uri=next(iter(transport.slots(next(iter(p['payload']['blueprints'].values())))))[0]['material.texture_color_image'];bad=transport.image(b'\x89PNG\r\n\x1a\nno actual PNG chunks','.png');p=transport.export(p,{old_uri:bad});d,t,designs,_,package=self.proposal(e,c,p);raw=self.raw();ids=inventory();seen=[]
        writes=[];original=textures.Publication.write
        def written(publication,path,raw):original(publication,path,raw);writes.append(path)
        with patch.object(textures.Publication,'write',written),self.assertRaisesRegex(Exception,'이미지|Unsupported|image format|Cannot read'):self.publish(d,t,blueprints=designs,texture_package=package,fault=seen.append)
        self.assertEqual(1,len(writes));self.assertNotIn('TEXTURE',seen);self.assertFalse(Path(package['root']).exists());self.assertEqual(raw,self.raw());self.assertEqual(ids,inventory());verify_capture(self.scene,e,c)
    def test_textures_factory_inputs_do_not_initialize_cache_and_preserve_changed_scratch(self):
        from building_creator.blender import cache_runtime
        from building_creator.core.blueprint.model import BuildingBlueprint
        e,c,owner,bp,path,p=self.bundle();designs={bid:BuildingBlueprint(d) for bid,d in p['payload']['blueprints'].items()};ids=inventory();raw=self.raw();original=path.read_bytes();resource=p['payload']['texture_resources'];copies=[]
        with patch.object(cache_runtime,'store',side_effect=AssertionError('No cache initialization')),patch.object(cache_runtime,'temporary_store',side_effect=AssertionError('No fallback initialization')):
            with textures.thumbnail_inputs(designs,resource) as resolved:
                copy=Path(next(iter(resolved.values())).parameters['material.texture_color_image']);copies.append(copy);self.assertEqual(original,copy.read_bytes())
            self.assertFalse(copy.exists());self.assertFalse(copy.parent.exists());self.assertEqual(ids,inventory())
            with self.assertRaisesRegex(ValueError,'변경/누락'):
                with textures.thumbnail_inputs(designs,resource) as resolved:
                    copy=Path(next(iter(resolved.values())).parameters['material.texture_color_image']);copy.write_bytes(b'Owned changed thumbnail input')
            self.assertEqual(b'Owned changed thumbnail input',copy.read_bytes());self.assertEqual(ids,inventory());self.assertEqual(raw,self.raw());self.assertEqual(original,path.read_bytes())
