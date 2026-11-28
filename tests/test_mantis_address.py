import importlib.util
import pathlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

root = pathlib.Path(__file__).resolve().parents[1]
library = types.ModuleType('libinithooks')
library.inithooks_cache = types.SimpleNamespace(write=lambda *args: None)
dialog = types.ModuleType('libinithooks.dialog_wrapper')
dialog.Dialog = object
sys.modules['libinithooks'] = library
sys.modules['libinithooks.dialog_wrapper'] = dialog
spec = importlib.util.spec_from_file_location(
    'mantis_address', root / 'overlay/usr/lib/inithooks/bin/mantis-address.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AddressTest(unittest.TestCase):
    def test_address_validation(self):
        for valid, expected in [('wiki.example.org', 'wiki.example.org'),
                                ('https://127.0.0.1:18780/', '127.0.0.1:18780'),
                                ('[2001:db8::1]:443', '[2001:db8::1]'),
                                ('https://wiki.example.org/mantis/', 'wiki.example.org/mantis'),
                                ('https://wiki.example.org/team%20wiki/', 'wiki.example.org/team%20wiki')]:
            self.assertEqual(module.site_address(valid), expected)
        for invalid in ('DEFAULT', 'www.example.com', 'http://example.org',
                        'example.org/%zz', 'example.org/../private',
                        'example.org/%0aheader', 'example.org/path?query=1',
                        'bad@host', "host';echo"):
            self.assertIsNone(module.site_address(invalid))

    def test_existing_config_preserved_and_updated(self):
        with tempfile.TemporaryDirectory() as directory:
            config = pathlib.Path(directory) / 'config_inc.php'
            config.write_text("<?php\n$g_hostname = 'db';\n$g_path = 'https://old.test/';\n?>\n")
            with patch.object(module, 'CONF', str(config)), patch.object(
                    sys, 'argv', ['mantis-address', '--domain=wiki.test']):
                self.assertEqual(module.main(), 0)
            result = config.read_text()
            self.assertIn("$g_hostname = 'db';", result)
            self.assertIn("$g_path = 'https://wiki.test/';", result)
            self.assertNotIn('old.test', result)
            self.assertLess(result.index('$g_path'), result.index('?>'))

    def test_reconfigure_preserves_existing_proxy_subpath(self):
        with tempfile.TemporaryDirectory() as directory:
            config = pathlib.Path(directory) / 'config_inc.php'
            config.write_text("<?php\n$g_path = 'https://wiki.test/bugs/';\n")
            seen = []
            class FakeDialog:
                def __init__(self, *_):
                    pass
                def get_input(self, title, message, current):
                    seen.append((message, current))
                    return current
            with patch.object(module, 'CONF', str(config)), patch.object(
                    module, 'Dialog', FakeDialog), patch.object(
                    sys, 'argv', ['mantis-address']):
                self.assertEqual(module.main(), 0)
            self.assertEqual(seen[0][1], 'wiki.test/bugs')
            self.assertIn('including any path', seen[0][0])
            self.assertIn("$g_path = 'https://wiki.test/bugs/';", config.read_text())


if __name__ == '__main__':
    unittest.main()
