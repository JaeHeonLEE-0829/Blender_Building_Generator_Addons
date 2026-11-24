import json
import threading
import time
import unittest
from building_creator.application.services.display_environment import DisplayReads, read
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import canonical_json


class DisplayEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.cache = DisplayReads()
        self.addCleanup(self.cache.close)

    def ready(self, key, raw):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            result = self.cache.request(key, raw)
            if result.status != 'PENDING':
                return result
            time.sleep(.005)
        self.fail('Display worker did not finish')

    def test_worker_read_preserves_all_data_types_and_is_immutable(self):
        document = EnvironmentDocument()
        document.data['extensions']['opaque'] = {'typed': [1, 1.0, False, None, {'text': '유지'}]}
        before = document.dumps()
        raw = json.dumps(document.data, ensure_ascii=False); data = json.loads(raw)
        threads = []
        def observed(value):
            threads.append(threading.get_ident()); return read(value)
        self.cache.reader = observed
        view = self.ready(1, raw).view
        self.assertNotEqual(threads, [threading.get_ident()])
        self.assertEqual(view.data, data); self.assertEqual(canonical_json(view.data), canonical_json(data))
        self.assertIs(type(view.data['extensions']['opaque']['typed'][0]), int)
        self.assertIs(type(view.data['extensions']['opaque']['typed'][1]), float)
        with self.assertRaises(TypeError):view.data['seed'] = 99
        with self.assertRaises(TypeError):view.data['extensions']['opaque']['typed'].append('change')
        with self.assertRaises(TypeError):view.data['extensions'].update(opaque={})
        self.assertEqual(before, document.dumps())
        self.assertIs(view, self.ready(1, raw).view)
        self.assertIsNot(view, self.ready(1, raw+' ').view)

    def test_changed_raw_does_not_wait_or_publish_late_old_result(self):
        started = threading.Event(); release = threading.Event(); seen = []
        self.addCleanup(release.set)
        a = EnvironmentDocument().dumps(); b = a+' '
        def blocked(raw):
            seen.append(raw)
            if raw == a:started.set(); release.wait(10)
            return read(raw)
        self.cache.reader = blocked
        self.assertEqual('PENDING', self.cache.request(1, a).status)
        self.assertTrue(started.wait(5))
        self.assertEqual('PENDING', self.cache.request(1, b).status)
        self.assertEqual(b, self.cache.slots[1]['raw'])
        release.set(); self.assertEqual('READY', self.ready(1, b).status)
        self.assertEqual([a, b], seen)
        self.assertEqual(b, self.cache.slots[1]['raw'])

    def test_error_is_visible_without_retries_or_default_authority(self):
        self.assertEqual('ERROR', self.ready(1, '{broken').status)
        state = self.cache.request(1, '{broken')
        self.assertIsNone(state.view); self.assertTrue(state.error)
        self.assertIsNone(self.cache.slots[1]['future'])
        self.assertEqual('READY', self.ready(1, EnvironmentDocument().dumps()).status)

    def test_non_string_native_property_is_error_and_discards_old_view(self):
        raw = EnvironmentDocument().dumps()
        for damaged in (False, 0, 7, ['not', 'raw'], {'future': True}):
            self.ready(1, raw)
            result = self.cache.request(1, damaged)
            self.assertEqual('ERROR', result.status); self.assertIsNone(result.view)
            self.assertTrue(result.error); self.assertNotIn(1, self.cache.slots)

    def test_future_version_is_read_only_and_raw_is_untouched(self):
        raw = EnvironmentDocument().dumps(); data = json.loads(raw)
        data['version'] = '900.0.0'; data['future'] = {'unknown': [1, 1.0]}
        raw = json.dumps(data, ensure_ascii=False)
        view = self.ready(1, raw).view
        self.assertTrue(view.read_only); self.assertEqual(data, view.data)
        self.assertEqual(raw, self.cache.slots[1]['raw'])

    def test_retention_empty_and_close_discard_every_slot(self):
        raw = EnvironmentDocument().dumps()
        self.cache.max_slots = 2
        for key in range(4):self.ready(key, raw)
        self.assertEqual([2, 3], list(self.cache.slots))
        self.cache.raw_budget = len(raw)
        self.ready(4, raw+' ')
        self.assertEqual([4], list(self.cache.slots))
        self.assertEqual('EMPTY', self.cache.request(4, None).status)
        self.assertFalse(self.cache.slots)
        self.ready(5, raw); self.cache.close()
        self.assertFalse(self.cache.slots); self.assertFalse(self.cache.pending)
        self.assertIsNone(self.cache.executor)

    def test_close_does_not_accept_a_previous_running_worker(self):
        release = threading.Event(); started = threading.Event()
        self.addCleanup(release.set)
        raw = EnvironmentDocument().dumps()
        def blocked(value):started.set(); release.wait(10); return read(value)
        self.cache.reader = blocked
        self.cache.request(1, raw); self.assertTrue(started.wait(5))
        self.cache.close(); release.set()
        self.assertFalse(self.cache.slots)
        self.cache.reader = read
        self.assertEqual('READY', self.ready(1, raw+' ').status)
