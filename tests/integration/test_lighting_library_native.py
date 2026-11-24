from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
import tempfile,os
from test_look_preview_native import LookPreviewNative
from building_creator.blender import look_runtime as look
from building_creator.blender.persistence import lighting_presets as library
from building_creator.core.lighting_presets import LightingPreset

class LightingLibraryNative(LookPreviewNative):
    def root(self,name):
        p=Path(tempfile.gettempdir())/name;p.mkdir(exist_ok=True);return p
    def test_lighting_library_copy_and_reference_are_independent_exact_and_unique(self):
        doc=look.desired(self.scene)[1];doc=doc.edited(lambda d:d['extensions'].update(future={'user':'keep'}));raw=doc.dumps();original=sha256(self.path.read_bytes()).hexdigest();root=self.root('owned-light-copy');a=library.save(doc,'낮 복사',copy_hdri=True,root=root);b=library.save(doc,'낮 참조',root=root);self.assertNotEqual(a,b);pa,pb=library.read(a),library.read(b);self.assertEqual(original,sha256(Path(library.resolve_hdri(pa,a)).read_bytes()).hexdigest());self.assertEqual(str(self.path),library.resolve_hdri(pb,b));self.assertEqual('keep',pa.data['look']['extensions']['future']['user']);self.assertEqual(raw,doc.dumps());self.assertEqual(original,sha256(self.path.read_bytes()).hexdigest());self.assertFalse(Path(pa.data['look']['lighting']['hdri']).is_absolute());self.assertNotEqual(pa.data['preset_id'],pb.data['preset_id'])
    def test_lighting_library_source_changes_and_path_escape_are_blocked(self):
        doc=look.desired(self.scene)[1];path=library.save(doc,'reference',root=self.root('owned-light-ref'));p=library.read(path);original=self.path.read_bytes();self.path.write_bytes(original+b'owned source change')
        try:
            with self.assertRaisesRegex(ValueError,'변경'):library.resolve_hdri(p,path)
        finally:self.path.write_bytes(original)
        p.data['look']['lighting']['hdri']='../'+self.path.name
        with self.assertRaisesRegex(ValueError,'상위 경로'):library.resolve_hdri(LightingPreset(p.data),path)
    def test_lighting_library_copy_io_failure_removes_only_exact_owned_prefix(self):
        doc=look.desired(self.scene)[1];root=self.root('owned-light-fault');before=set(root.iterdir());original=self.path.read_bytes()
        with patch.object(os,'fsync',side_effect=OSError('owned disk exhaustion')):
            with self.assertRaisesRegex(OSError,'disk exhaustion'):library.save(doc,'fault',copy_hdri=True,root=root)
        self.assertEqual(before,set(root.iterdir()));self.assertEqual(original,self.path.read_bytes())
    def test_lighting_library_changed_new_file_is_preserved_on_io_failure(self):
        doc=look.desired(self.scene)[1];root=self.root('owned-light-protection');original=self.path.read_bytes()
        def changed_then_failed(fd):
            target=next(root.glob('*/environment.exr'));target.write_bytes(b'owned user modification to a new file');raise OSError('owned concurrent modification')
        with patch.object(os,'fsync',changed_then_failed):
            with self.assertRaisesRegex(OSError,'concurrent'):library.save(doc,'changed',copy_hdri=True,root=root)
        target=next(root.glob('*/environment.exr'));self.assertEqual(b'owned user modification to a new file',target.read_bytes());self.assertFalse(list(root.glob('*/preset.json')));self.assertEqual(original,self.path.read_bytes())
    def test_lighting_library_originals_are_not_written_into_managed_cache(self):
        from building_creator.blender import cache_runtime
        doc=look.desired(self.scene)[1];target=cache_runtime.temporary_store().root/'not-a-user-library';self.assertFalse(target.exists())
        with self.assertRaisesRegex(ValueError,'managed'):library.save(doc,'unsafe root',root=target)
        self.assertFalse(target.exists())
