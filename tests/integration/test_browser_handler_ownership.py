"""Unregistration must never remove another add-on's same-named handler."""
import unittest
import bpy
from building_creator.ui import preset_browser


class BrowserHandlerOwnershipTests(unittest.TestCase):
    def test_unregister_only_removes_own_named_handler(self):
        handlers=bpy.app.handlers.load_pre
        namespace={'__name__':'external_provider_for_test'}
        exec('def _browser_load_pre(*args): pass',namespace)
        foreign=namespace['_browser_load_pre']
        before=list(handlers);handlers.append(foreign);handlers.append(preset_browser._browser_load_pre)
        try:
            preset_browser.unregister_runtime()
            self.assertIn(foreign,handlers)
            self.assertNotIn(preset_browser._browser_load_pre,handlers)
            self.assertEqual([h for h in before if h in handlers],[h for h in handlers if h is not foreign])
        finally:
            if foreign in handlers:handlers.remove(foreign)
