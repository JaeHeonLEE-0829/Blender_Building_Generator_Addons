from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from building_creator.application.services.compositor_files import Publication,receipt


class CompositorFiles(unittest.TestCase):
    def test_exclusive_publish_and_exact_rollback(self):
        with TemporaryDirectory() as folder:
            parent=Path(folder);source=parent/'render.png';source.write_bytes(b'\x89PNG\r\n\x1a\nverified')
            row={'path':str(source),'receipt':receipt(source),'name':'frame_0000001.png'}
            pub=Publication(parent);manifest=pub.publish([row],{'frames':[1],'frame_rate':{'fps':24,'fps_base':1.001}})
            self.assertTrue(manifest['complete']);self.assertEqual(source.read_bytes(),(pub.root/row['name']).read_bytes())
            pub.rollback();self.assertFalse(pub.root.exists());self.assertTrue(source.exists())

    def test_concurrent_unknown_and_modified_files_are_never_replaced_or_removed(self):
        with TemporaryDirectory() as folder:
            pub=Publication(folder);pub.write('owned.png',b'one');(pub.root/'owned.png').write_bytes(b'user edit');(pub.root/'other.txt').write_text('user')
            with self.assertRaises(FileExistsError):pub.write('other.txt',b'replace')
            retained=pub.rollback();self.assertEqual(2,len(retained));self.assertEqual(b'user edit',(pub.root/'owned.png').read_bytes());self.assertEqual('user',(pub.root/'other.txt').read_text())

    def test_changed_child_bytes_and_partial_publish_do_not_claim_completion(self):
        with TemporaryDirectory() as folder:
            source=Path(folder)/'render.png';source.write_bytes(b'\x89PNG\r\n\x1a\nold');row={'path':str(source),'receipt':receipt(source),'name':'frame.png'}
            pub=Publication(folder);source.write_bytes(b'changed')
            with self.assertRaises(ValueError):pub.publish([row],{})
            self.assertFalse(pub.root.exists());self.assertEqual(b'changed',source.read_bytes())
            pub=Publication(folder);original=pub.write
            def fail(name,data):
                if name=='sequence.json':raise OSError('injected full disk')
                return original(name,data)
            source.write_bytes(b'\x89PNG\r\n\x1a\nnew');row['receipt']=receipt(source)
            with patch.object(pub,'write',side_effect=fail),self.assertRaisesRegex(OSError,'full disk'):pub.publish([row],{})
            self.assertFalse(pub.root.exists());self.assertTrue(source.exists())

    def test_path_traversal_and_missing_parent_do_not_create_output(self):
        with TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):Publication(Path(folder)/'missing')
            pub=Publication(folder)
            with self.assertRaises(ValueError):pub.write('../escape',b'x')
            pub.rollback()
