from pathlib import Path
import ast
import json
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class InstallationTests(unittest.TestCase):
    def test_staged_controller_layout_and_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(['bash', 'install-desktop.sh'], cwd=ROOT,
                           env=dict(os.environ, DESTDIR=directory), check=True, capture_output=True)
            staged = Path(directory)
            for name in ('usr/local/lib/fedora-mobile-hotspot/control.py',
                         'usr/local/lib/fedora-mobile-hotspot/devices.py',
                         'usr/local/lib/fedora-mobile-hotspot/prepare.py',
                         'usr/local/lib/fedora-mobile-hotspot/service.py',
                         'usr/share/dbus-1/system-services/org.fedoraproject.MobileHotspot1.service',
                         'etc/dbus-1/system.d/org.fedoraproject.MobileHotspot1.conf',
                         'usr/share/polkit-1/actions/org.fedoraproject.mobile-hotspot.policy',
                         'etc/systemd/system/fedora-mobile-hotspot-control.service'):
                self.assertTrue((staged / name).is_file(), name)
                self.assertEqual((staged / name).stat().st_mode & 0o777, 0o644)
            self.assertFalse((staged / 'etc/fedora-mobile-hotspot.conf').exists())
            self.assertFalse((staged / 'usr/local/sbin/fedora-mobile-hotspot').exists())

    @unittest.skipIf(os.geteuid() == 0, 'Per-user installer intentionally refuses root')
    def test_extension_install_and_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            environment = dict(os.environ, XDG_DATA_HOME=directory)
            for _ in range(2):
                subprocess.run(['bash', 'install-extension.sh'], cwd=ROOT,
                               env=environment, check=True, capture_output=True)
            target = Path(directory) / 'gnome-shell/extensions/mobile-hotspot@fedora-mobile-hotspot.local'
            self.assertEqual({file.name for file in target.iterdir()},
                             {'metadata.json', 'client.js', 'extension.js', 'prefs.js', 'state.js', 'devices.js'})
            backups = list((Path(directory) / 'gnome-shell/mobile-hotspot-backups').iterdir())
            self.assertEqual(len(backups), 1)
            self.assertEqual((backups[0] / 'client.js').read_text(),
                             (ROOT / 'extension/client.js').read_text())

    def test_policy_requires_administrator_for_active_session(self):
        root = ET.parse(ROOT / 'data/org.fedoraproject.mobile-hotspot.policy').getroot()
        actions = {a.attrib['id']: a for a in root.findall('action')}
        manage = actions['org.fedoraproject.mobile-hotspot.manage'].find('defaults')
        self.assertEqual(manage.findtext('allow_active'), 'auth_admin_keep')
        self.assertEqual(manage.findtext('allow_any'), 'no')
        self.assertEqual(manage.findtext('allow_inactive'), 'no')
        for action in ('read', 'power'):
            defaults = actions['org.fedoraproject.mobile-hotspot.' + action].find('defaults')
            self.assertEqual(defaults.findtext('allow_active'), 'yes')
            self.assertEqual(defaults.findtext('allow_any'), 'no')
            self.assertEqual(defaults.findtext('allow_inactive'), 'no')
        ET.parse(ROOT / 'data/org.fedoraproject.MobileHotspot1.conf')

    def test_metadata_and_modules(self):
        metadata = json.loads((ROOT / 'extension/metadata.json').read_text())
        self.assertEqual(metadata['shell-version'], ['50', '51'])
        for name in ('client.js', 'extension.js', 'prefs.js', 'devices.js', 'state.js'):
            subprocess.run(['node', '--input-type=module', '--check'],
                           input=(ROOT / 'extension' / name).read_text(), text=True, check=True)

    def test_missing_historical_commit_skips_cleanly(self):
        result = subprocess.CompletedProcess([], 128, '', 'unavailable')
        with patch('subprocess.run', return_value=result):
            with self.assertRaisesRegex(unittest.SkipTest, 'e6dda45 is unavailable'):
                self.test_historical_engine_security_helpers()

    def test_repository_hygiene_and_test_entrypoints(self):
        self.assertFalse((ROOT / 'fedora-mobile-hotspot.original').exists())
        self.assertFalse((ROOT / 'test_hotspot.py').exists())
        ignore = (ROOT / '.gitignore').read_text()
        for pattern in ('__pycache__/', '*.py[cod]', 'fedora-mobile-hotspot.original'):
            self.assertIn(pattern, ignore)
        for name in ('README.md', 'install.sh', 'docs/INSTALLATION.md'):
            self.assertNotIn('-v test_hotspot.py', (ROOT / name).read_text())
        self.assertIn('gnome-shell --version', (ROOT / 'README.md').read_text())

    def test_historical_engine_security_helpers(self):
        result = subprocess.run(['git', 'show', 'e6dda45:fedora-mobile-hotspot'],
                                cwd=ROOT, text=True, capture_output=True)
        if result.returncode:
            self.skipTest('Historical commit e6dda45 is unavailable in this checkout')
        def helpers(source):
            return {node.name: ast.dump(node) for node in ast.parse(source).body
                    if isinstance(node, ast.FunctionDef) and node.name in ('sh', 'validate', 'kill_pid')}
        self.assertEqual(helpers(result.stdout), helpers((ROOT / 'fedora-mobile-hotspot').read_text()))


if __name__ == '__main__':
    unittest.main()
