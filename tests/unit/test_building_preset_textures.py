from copy import deepcopy
from pathlib import Path
import unittest
from zipfile import ZipFile
from building_creator.application.commands.designs import capture_preset,validate_preset
from building_creator.application.commands import village_textures
from building_creator.profiles.authoring import create_blueprint


class BuildingPresetTextures(unittest.TestCase):
    def test_portable_image_preset_is_versioned_and_does_not_edit_source(self):
        source=create_blueprint('HOUSE',parameters={'vegetation.count':0})
        source=source.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':'C:/original.png'}))
        original=source.dumps();image=village_textures.image(b'\x89PNG\r\n\x1a\nexample','.png')
        preset=capture_preset(source,'portable',images={'C:/original.png':image})
        self.assertEqual('1.1.0',preset['version']);self.assertEqual(original,source.dumps())
        result=validate_preset(preset);self.assertTrue(result.parameters['material.texture_color_image'].startswith(village_textures.PREFIX))
        self.assertEqual('1.0.0',capture_preset(source,'legacy')['version'])
        corrupted=deepcopy(preset);corrupted['texture_resources']['images'][0]['sha256']='0'*64
        with self.assertRaises(ValueError):validate_preset(corrupted)
        legacy=deepcopy(preset);legacy['version']='1.0.0'
        with self.assertRaises(ValueError):validate_preset(legacy)
        with self.assertRaises(ValueError):capture_preset(source,'missing',images={})

    def test_previous_reader_rejects_new_preset_without_mutating_it(self):
        source=create_blueprint('HOUSE',parameters={'vegetation.count':0})
        source=source.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':'C:/original.png'}))
        image=village_textures.image(b'\x89PNG\r\n\x1a\nexample','.png')
        preset=capture_preset(source,'portable',images={'C:/original.png':image});before=deepcopy(preset)
        zip_path=Path(__file__).resolve().parents[2]/'dist'/'building_creator-0.8.100.zip'
        with ZipFile(zip_path) as archive:old_source=archive.read('building_creator/application/commands/designs.py')
        old={'__name__':'actual_0100_designs'};exec(compile(old_source,'actual_0100_designs.py','exec'),old)
        with self.assertRaisesRegex(ValueError,'Unsupported preset'):old['validate_preset'](preset)
        self.assertEqual(before,preset)

    def test_shared_images_are_deduplicated_without_rewriting_unknown_data(self):
        source=create_blueprint('HOUSE',parameters={'vegetation.count':0})
        original_path='C:/preserve/source.png'
        def edit(d):
            d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE',
                                    'material.texture_color_image':original_path,'material.texture_normal_image':original_path})
            d['extensions']['vendor.future']={'opaque_path':original_path,'keep':[1,2]}
        source=source.edited(edit);before=source.dumps();image=village_textures.image(b'\x89PNG\r\n\x1a\nshared','.png')
        preset=capture_preset(source,'shared',images={original_path:image});document=validate_preset(preset).to_dict()
        self.assertEqual(1,len(preset['texture_resources']['images']))
        self.assertEqual(document['parameters']['material.texture_color_image'],document['parameters']['material.texture_normal_image'])
        self.assertEqual(original_path,document['extensions']['vendor.future']['opaque_path']);self.assertEqual(before,source.dumps())
        bad=deepcopy(preset);bad['texture_resources']['images'].append(deepcopy(bad['texture_resources']['images'][0]))
        with self.assertRaisesRegex(ValueError,'중복'):validate_preset(bad)
