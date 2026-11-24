"""Pure Python virtual-group transactions; does not import/register Blender."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid

source = Path(__file__).resolve().parents[2] / 'src/building_creator/core/preset_groups.py'
spec = importlib.util.spec_from_file_location('preset_groups_test', source)
groups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(groups)


class GroupsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.library_id = str(uuid.uuid4())
        self.store = groups.GroupStore(self.temporary.name, self.library_id)
        self.ids = [str(uuid.uuid4()) for _ in range(4)]
        self.items = [dict(identity=i, name=name, catalog='Building Creator/마법/화염')
                      for i, name in zip(self.ids, ['가', '나', '다', '라'])]
        self.index = {i['identity']: i for i in self.items}
        self.store.initialize(self.items)
        self.leaf = next(g['id'] for g in self.store.data['groups'] if g['name'] == '화염')
        self.parent = self.store.group(self.leaf)['parent_id']

    def test_membership_order_restart_and_one_time_import(self):
        other = self.store.change('CREATE', name='필살기')
        self.store.change('ADD', group_id=other, preset_id=self.ids[0])
        self.store.change('ADD', group_id=other, preset_id=self.ids[1])
        revision = self.store.data['revision']
        self.store.change('ADD', group_id=other, preset_id=self.ids[0])
        self.assertEqual(self.store.data['revision'], revision)
        self.store.change('REORDER', group_id=other, preset_id=self.ids[1], before_id=self.ids[0])
        self.assertEqual(self.store.group(other)['preset_ids'], self.ids[1::-1])
        self.assertEqual(self.store.group(self.leaf)['preset_ids'], self.ids)
        self.assertEqual(self.store.items(self.index, self.parent), [])
        self.store.change('REMOVE', group_id=self.leaf, preset_id=self.ids[2])
        self.assertEqual([i['identity'] for i in self.store.items(self.index, groups.UNASSIGNED)], [self.ids[2]])
        reopened = groups.GroupStore(self.temporary.name, self.library_id)
        reopened.initialize(self.items)
        self.assertEqual(reopened.data, self.store.data)
        self.assertNotIn(self.ids[2], reopened.group(self.leaf)['preset_ids'])
        self.assertEqual([i['name'] for i in reopened.items(self.index, other, '나')], ['나'])

    def test_hierarchy_duplicates_cycles_delete_and_history(self):
        snapshot = deepcopy(self.store.data['groups'])
        for action, args in [('REPARENT', dict(group_id=self.parent, parent_id=self.leaf)),
                             ('REPARENT', dict(group_id=self.parent, parent_id=self.parent)),
                             ('CREATE', dict(name='화염', parent_id=self.parent))]:
            with self.assertRaises(ValueError):
                self.store.change(action, **args)
        self.assertEqual(self.store.data['groups'], snapshot)
        empty = self.store.change('CREATE', name='빈 폴더', parent_id=self.leaf)
        self.assertIn(empty, [g['id'] for g, _, _ in self.store.tree()])
        self.store.change('DELETE', group_id=self.parent)
        self.assertEqual(self.store.data['groups'], [])
        self.assertTrue(self.store.history())
        self.assertIsNotNone(self.store.group(empty))
        self.assertTrue(self.store.history(redo=True))
        self.assertEqual(self.store.data['groups'], [])
        self.assertTrue(self.store.history())
        self.store.change('REPARENT', group_id=empty, parent_id=None)
        self.store.change('RENAME', group_id=empty, name='한글 폴더')
        self.assertEqual(self.store.group(empty)['parent_id'], None)
        self.assertEqual(self.store.redo_stack, [])
        for i in range(25):
            self.store.change('RENAME', group_id=empty, name='폴더 %d' % i)
        self.assertEqual(len(self.store.undo_stack), 20)

    def test_write_failure_conflict_lock_and_corrupt_document(self):
        snapshot = deepcopy(self.store.data)
        original = self.store.path.read_bytes()
        with patch.object(groups.os, 'replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.store.change('RENAME', group_id=self.leaf, name='실패')
        self.assertEqual(self.store.data, snapshot)
        self.assertEqual(self.store.path.read_bytes(), original)
        self.assertEqual(list(self.store.path.parent.glob('.vfx_groups_*')), [])
        with groups.file_lock(self.store.path.with_suffix('.lock')):
            with self.assertRaises(groups.ConflictError):
                self.store.change('RENAME', group_id=self.leaf, name='잠금')
        second = groups.GroupStore(self.temporary.name, self.library_id)
        second.reload()
        second.change('RENAME', group_id=self.leaf, name='외부 변경')
        with self.assertRaises(groups.ConflictError):
            self.store.change('RENAME', group_id=self.leaf, name='덮어쓰기')
        self.assertEqual(self.store.data, second.data)
        self.assertEqual(self.store.undo_stack, [])
        self.store.path.write_text('{broken', encoding='utf8')
        with self.assertRaises(ValueError):
            self.store.change('RENAME', group_id=self.leaf, name='손실')
        self.assertEqual(self.store.path.read_text(encoding='utf8'), '{broken')

    def test_explicit_delete_forgets_all_memberships_and_history(self):
        other = self.store.change('CREATE', name='다른 그룹')
        self.store.change('ADD', group_id=other, preset_id=self.ids[0])
        self.store.forget_preset(self.ids[0])
        self.assertTrue(all(self.ids[0] not in g['preset_ids'] for g in self.store.data['groups']))
        self.assertEqual(self.store.undo_stack, [])
        # A temporarily unavailable file does not destroy stored membership.
        partial = {k: v for k, v in self.index.items() if k != self.ids[1]}
        self.store.items(partial, self.leaf)
        self.assertIn(self.ids[1], self.store.group(self.leaf)['preset_ids'])

    def test_take_out_is_atomic_preserves_other_memberships_and_undo(self):
        other = self.store.change('CREATE', name='다른 소속')
        self.store.change('ADD', group_id=other, preset_id=self.ids[0])
        before = deepcopy(self.store.data['groups'])
        revision = self.store.data['revision']
        self.store.change('TAKE_OUT', group_id=self.leaf, preset_id=self.ids[0], destination_id=self.parent)
        self.assertEqual(self.store.data['revision'], revision + 1)
        self.assertNotIn(self.ids[0], self.store.group(self.leaf)['preset_ids'])
        self.assertEqual(self.store.group(self.parent)['preset_ids'], self.ids[:1])
        self.assertEqual(self.store.group(other)['preset_ids'], self.ids[:1])
        self.assertTrue(self.store.history())
        self.assertEqual(self.store.data['groups'], before)
        self.assertTrue(self.store.history(redo=True))
        self.store.change('TAKE_OUT', group_id=self.parent, preset_id=self.ids[0])
        self.assertIn(self.ids[0], self.store.group(other)['preset_ids'])
        self.assertNotIn(self.ids[0], self.store.group(self.parent)['preset_ids'])
        unchanged = deepcopy(self.store.data)
        for destination in [other, str(uuid.uuid4())]:
            with self.assertRaises(ValueError):
                self.store.change('TAKE_OUT', group_id=other, preset_id=self.ids[0], destination_id=destination)
        with patch.object(groups.os, 'replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.store.change('TAKE_OUT', group_id=other, preset_id=self.ids[0], destination_id=self.parent)
        self.assertEqual(self.store.data, unchanged)

    def test_batch_add_take_out_reorder_and_failure_are_one_transaction(self):
        outside = self.store.change('CREATE',name='바깥')
        other = self.store.change('CREATE',name='다른 소속')
        self.store.change('ADD',group_id=other,preset_ids=self.ids[:3])
        revision = self.store.data['revision']
        self.store.change('ADD',group_id=outside,preset_ids=self.ids[:3]+self.ids[:1])
        self.assertEqual(self.store.data['revision'],revision+1)
        self.assertEqual(self.store.group(outside)['preset_ids'],self.ids[:3])
        self.store.change('REORDER',group_id=self.leaf,preset_ids=self.ids[1:3],before_id=self.ids[0])
        self.assertEqual(self.store.group(self.leaf)['preset_ids'],self.ids[1:3]+self.ids[:1]+self.ids[3:])
        before=deepcopy(self.store.data['groups'])
        revision=self.store.data['revision']
        self.store.change('TAKE_OUT',group_id=self.leaf,preset_ids=self.ids[:3],destination_id=outside)
        self.assertEqual(self.store.data['revision'],revision+1)
        self.assertEqual(self.store.group(self.leaf)['preset_ids'],self.ids[3:])
        self.assertEqual(self.store.group(other)['preset_ids'],self.ids[:3])
        self.assertEqual(self.store.group(outside)['preset_ids'],self.ids[:3])
        self.store.history()
        self.assertEqual(self.store.data['groups'],before)
        unchanged=deepcopy(self.store.data)
        raw=self.store.path.read_bytes()
        for args in [dict(preset_ids=[self.ids[0],str(uuid.uuid4())]),dict(preset_ids=[self.ids[0],'broken'])]:
            with self.assertRaises(ValueError):
                self.store.change('TAKE_OUT',group_id=self.leaf,destination_id=outside,**args)
        with patch.object(groups.os,'replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.store.change('TAKE_OUT',group_id=self.leaf,preset_ids=self.ids[:3],destination_id=outside)
        self.assertEqual(self.store.data,unchanged)
        self.assertEqual(self.store.path.read_bytes(),raw)

    def test_invalid_schema_identity_and_casefold_import(self):
        document = deepcopy(self.store.data)
        for invalid in [dict(document, schema_version=2), dict(document, library_id=str(uuid.uuid4()))]:
            with self.assertRaises(ValueError):
                groups.validate(invalid, self.library_id)
        malformed = deepcopy(document)
        malformed['groups'][0]['id'] = None
        with self.assertRaises(ValueError):
            groups.validate(malformed, self.library_id)
        with tempfile.TemporaryDirectory() as other_root:
            store = groups.GroupStore(other_root, self.library_id)
            variants = [dict(self.items[0], catalog='Building Creator/Fire'),
                        dict(self.items[1], catalog='Building Creator/fire')]
            store.initialize(variants)
            self.assertEqual(len(store.data['groups']), 1)
            self.assertEqual(len(store.data['groups'][0]['preset_ids']), 2)


if __name__ == '__main__':
    unittest.main()
