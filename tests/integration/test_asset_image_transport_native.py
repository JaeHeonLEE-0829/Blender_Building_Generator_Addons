"""Private native generation from the explicitly copied Asset image."""
from pathlib import Path
import bpy
from unittest.mock import patch
from test_village_bundles_native import VillageBundlesNative
from test_asset_image_transport import fixture
from building_creator.application.commands.designs import capture_preset,validate_preset
from building_creator.blender.persistence import village_textures as textures
from building_creator.blender.adapters.execution import BlenderExecutionAdapter
from building_creator.application.services.building import BuildingService
from building_creator.blender import runtime
from building_creator.core.design_identity import imported
from building_creator.core.values import new_id


class AssetImageNative(VillageBundlesNative):
    def test_large_real_images_decode_from_published_preset_copies(self):
        import os,struct,zlib
        from building_creator.blender.persistence import presets
        from building_creator.application.commands import village_textures as transport
        def png(path):
            width=height=2048
            def chunk(kind,data):
                return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
            compressor=zlib.compressobj(1);parts=[]
            for _ in range(height):parts.append(compressor.compress(b'\0'+os.urandom(width*3)))
            parts.append(compressor.flush())
            data=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',b''.join(parts))+chunk(b'IEND',b'')
            path.write_bytes(data)
            return data
        first=self.root/'real-first.png';second=self.root/'real-second.png'
        raw_first=png(first);raw_second=png(second)
        bp,_,_=fixture(path=str(first));bp=bp.edited(lambda d:d['parameters'].update({'material.texture_normal_image':str(second)}))
        original=bp.dumps();captured=textures.capture({bp.building_id:bp})
        preset=capture_preset(bp,'real large images',images=captured);path=presets.save(preset,root=self.root)
        self.assertGreater(path.stat().st_size,32*1024**2)
        portable=validate_preset(presets.read(path))
        resolved,package=textures.prepare({bp.building_id:portable},new_id('ptx'),preset['texture_resources'],preset=True)
        publication=textures.PresetPublication(package);publication.publish()
        loaded=[]
        try:
            doc=resolved[bp.building_id].to_dict();paths=doc['extensions']['org.buildingcreator.asset_image_aliases']['paths']
            copied_first=Path(paths[str(first)]);copied_second=Path(doc['parameters']['material.texture_normal_image'])
            self.assertEqual(raw_first,copied_first.read_bytes());self.assertEqual(raw_second,copied_second.read_bytes())
            for copied in (copied_first,copied_second):
                image=bpy.data.images.load(str(copied),check_existing=False);loaded.append(image)
                self.assertEqual((2048,2048),tuple(image.size));self.assertTrue(image.has_data)
            publication.verify();self.assertEqual(original,bp.dumps())
        finally:
            for image in loaded:bpy.data.images.remove(image)
            publication.rollback()

    def test_portable_preset_larger_than_legacy_file_limit_round_trips(self):
        from building_creator.blender.persistence import presets
        from building_creator.application.commands import village_textures as transport
        from unittest.mock import patch
        bp,_,_=fixture(path='first.png')
        bp=bp.edited(lambda d:d['parameters'].update({'material.texture_normal_image':'second.png'}))
        before=bp.dumps()
        # Both individual payloads and their sum remain within the transport
        # contract, but base64 makes the complete file exceed the old cap.
        first=transport.image(b'\x89PNG\r\n\x1a\n'+b'a'*(15*1024**2),'.png')
        second=transport.image(b'\x89PNG\r\n\x1a\n'+b'b'*(10*1024**2),'.png')
        preset=capture_preset(bp,'large portable image bundle',images={'first.png':first,'second.png':second})
        path=presets.save(preset,root=self.root)
        self.assertGreater(path.stat().st_size,32*1024**2)
        self.assertEqual(preset,presets.read(path))
        self.assertEqual(before,bp.dumps())
        with patch.object(presets,'PRESET_BYTES_LIMIT',1024):
            with self.assertRaisesRegex(ValueError,'size limit'):presets.read(path)
            with self.assertRaisesRegex(ValueError,'size limit'):presets.save(preset,root=self.root)

    def test_catalog_reports_missing_legacy_asset_image(self):
        from building_creator.blender.city_catalog import missing_references
        original=self.root/'missing.png';bp,_,_=fixture(path=str(original))
        self.assertTrue(any(str(original) in message for message in missing_references(bp)))
        im=bpy.data.images.new('Catalog source',width=2,height=2);im.filepath_raw=str(original);im.file_format='PNG';im.save();bpy.data.images.remove(im)
        self.assertFalse(any(str(original) in message for message in missing_references(bp)))

    def test_copied_asset_image_survives_original_unavailable(self):
        original=self.root/'original.png';im=bpy.data.images.new('Test source image',width=8,height=8)
        im.pixels=[value for _ in range(64) for value in (.7,.2,.1,1.)];im.filepath_raw=str(original);im.file_format='PNG';im.save();bpy.data.images.remove(im)
        bp,cid,record=fixture(path=str(original));original_bytes=original.read_bytes()
        with runtime.MutationGuard():bp,plan,_=BuildingService(BlenderExecutionAdapter(self.scene),runtime.diagnostics()).generate(bp)
        observed=textures.capture({bp.building_id:bp});preset=capture_preset(bp,'portable asset image',images=observed)
        self.assertEqual('1.2.0',preset['version']);portable=validate_preset(preset)
        resolved,package=textures.prepare({bp.building_id:portable},new_id('ptx'),preset['texture_resources'],preset=True)
        publication=textures.PresetPublication(package);publication.publish();path=Path(package['root'])/package['resource']['images'][0]['name']
        self.assertEqual(original_bytes,path.read_bytes());retained=original.with_suffix('.retained');original.rename(retained)
        try:
            copied=imported(resolved[bp.building_id],new_id('bldg'))
            with runtime.MutationGuard():built,newplan,_=BuildingService(BlenderExecutionAdapter(self.scene),runtime.diagnostics()).generate(copied)
            images=[node.image for obj in self.scene.objects if obj.get('bc_building_id')==built.building_id for slot in obj.material_slots if slot.material and slot.material.use_nodes for node in slot.material.node_tree.nodes if node.type=='TEX_IMAGE' and node.image]
            self.assertTrue(any(Path(bpy.path.abspath(image.filepath)).resolve()==path.resolve() for image in images))
            self.assertEqual(record,built.to_dict()['extensions']['org.buildingcreator.asset_realizations']['records'][0]);publication.verify()
        finally:
            retained.rename(original);publication.rollback()
        self.assertEqual(original_bytes,original.read_bytes());self.assertFalse(path.exists())

    def test_actual_village_save_and_import_uses_owned_asset_image(self):
        import test_village
        from building_creator.blender import thumbnail_jobs
        from building_creator.blender.adapters.city import create_source,load_city
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.blender.village_runtime import verify_capture
        from building_creator.blender.persistence import villages
        from building_creator.blender.adapters.execution import load_blueprint,load_plan
        case=test_village.VillageTests();case.setUp();e,c,owner=case.group()
        original=self.root/'user-image.png';im=bpy.data.images.new('Test image',width=8,height=8)
        im.pixels=[value for _ in range(64) for value in (.15,.45,.8,1.)];im.filepath_raw=str(original);im.file_format='PNG';im.save();bpy.data.images.remove(im)
        bp,cid,record=fixture(case.bp,str(original));source=create_source(bp.building_id)
        with runtime.MutationGuard():bp,plan,_=BuildingService(BlenderExecutionAdapter(source),runtime.diagnostics()).generate(bp)
        self.publish(e,c);verify_capture(self.scene,e,c);raw=bp.dumps();image_bytes=original.read_bytes();path=self.root/'assets-with-image.bcvillage.json'
        with patch.object(thumbnail_jobs,'village'):
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=owner,filepath=str(path),include_assets=True,include_textures=True))
        bundle,_=villages.read(path);self.assertEqual('1.6.0',bundle['version']);self.assertEqual(raw,load_blueprint(bp.building_id).dumps())
        retained=original.with_suffix('.retained');original.rename(retained)
        try:
            self.scene.cursor.location=(150,0,0);self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(path)))
            from building_creator.operators.village import _drafts
            from building_creator.blender.village_runtime import inventory
            draft=_drafts[self.scene.as_pointer()];d,t,designs,_=draft['result'];package=draft['texture_package'];root=Path(package['root']);before=self.raw();ids=inventory()
            def fail(phase):
                if phase=='TEXTURE':raise RuntimeError('injected copied asset image failure')
            with self.assertRaisesRegex(Exception,'injected copied asset image failure'):self.publish(d,t,blueprints=designs,texture_package=package,fault=fail)
            self.assertEqual(before,self.raw());self.assertEqual(ids,inventory());self.assertFalse(root.exists())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(path)))
            draft=_drafts[self.scene.as_pointer()];new_ids=list(draft['result'][2]);self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
            for bid in new_ids:
                new=load_blueprint(bid);self.assertEqual(record,new.to_dict()['extensions']['org.buildingcreator.asset_realizations']['records'][0])
                aliases=new.to_dict()['extensions']['org.buildingcreator.asset_image_aliases']['paths'];copy=Path(aliases[str(original)])
                self.assertEqual(image_bytes,copy.read_bytes());self.assertTrue(any(part.geometry_value('appearance').get('material.texture_color_image')==str(copy) for part in load_plan(bid).components))
            verify_capture(self.scene,load_environment(self.scene),load_city(self.scene))
        finally:retained.rename(original)
        self.assertEqual(image_bytes,original.read_bytes())
