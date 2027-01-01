from pathlib import Path
import json
import os
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class InstallationTests(unittest.TestCase):
    def make(self, *args):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        subprocess.run(['make', *args, 'DESTDIR=' + directory.name], cwd=ROOT, check=True, capture_output=True)
        return Path(directory.name)

    def files(self, root):
        return {str(path.relative_to(root)) for path in root.rglob('*') if path.is_file()}

    def test_source_install_layout_permissions_and_removal(self):
        root = self.make('install')
        self.assertEqual(self.files(root), {
            'usr/local/bin/hosplot',
            *(f'usr/local/lib/hosplot/{name}.py' for name in ('control', 'devices', 'errors', 'prepare', 'service')),
            'etc/systemd/system/hosplot.service', 'etc/systemd/system/hosplot-control.service',
            'etc/udev/rules.d/80-hosplot.rules', 'etc/dbus-1/system.d/io.github.hrr_yassin.Hosplot.conf',
            'etc/firewalld/zones/hosplot.xml', 'etc/firewalld/policies/hosplot-out.xml',
            'usr/share/dbus-1/system-services/io.github.hrr_yassin.Hosplot.service',
            'usr/share/polkit-1/actions/io.github.hrr-yassin.hosplot.policy'})
        for name in self.files(root):
            self.assertEqual((root / name).stat().st_mode & 0o777, 0o755 if name.endswith('bin/hosplot') else 0o644)
            self.assertNotRegex((root / name).read_text(), '@[A-Z]+@')
        self.assertIn('ExecStart=/usr/local/bin/hosplot run',
                      (root / 'etc/systemd/system/hosplot.service').read_text())
        subprocess.run(['make', 'uninstall', f'DESTDIR={root}'], cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(self.files(root), set())

    def test_installed_parts_find_each_other_in_any_prefix(self):
        root = self.make('install', 'PREFIX=/usr')
        code = ('import sys; sys.path.insert(0, sys.argv[1] + "/usr/lib/hosplot"); import control; '
                'engine = control.load_engine(); print(control.ENGINE, engine.POLICY_HELPER, engine.POLICY_HELPER.exists())')
        result = subprocess.run(['python3', '-B', '-c', code, str(root)], capture_output=True, text=True, check=True)
        real = root.resolve()
        self.assertEqual(result.stdout.split(), [f'{real}/usr/bin/hosplot', f'{real}/usr/lib/hosplot/prepare.py', 'True'])

    @unittest.skipIf(os.geteuid() == 0, 'Per-user installer intentionally refuses root')
    def test_extension_install_and_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            environment = dict(os.environ, XDG_DATA_HOME=directory)
            for _ in range(2):
                subprocess.run(['bash', 'install-extension.sh'], cwd=ROOT,
                               env=environment, check=True, capture_output=True)
            shell = Path(directory) / 'gnome-shell'
            self.assertEqual({file.name for file in (shell / 'extensions/hosplot@hrr-yassin.github.io').iterdir()},
                             {file.name for file in (ROOT / 'extension').iterdir()})
            backups = list((shell / 'hosplot-backups').iterdir())
            self.assertEqual(len(backups), 1)
            self.assertEqual((backups[0] / 'client.js').read_text(), (ROOT / 'extension/client.js').read_text())

    def test_versions_and_identifiers_agree(self):
        engine = (ROOT / 'backend/hosplot').read_text()
        version = re.search('^VERSION = "(.+)"', engine, re.M)[1]
        self.assertRegex((ROOT / 'packaging/hosplot.spec').read_text(), rf'(?m)^Version:\s+{re.escape(version)}$')
        self.assertIn(f'## {version} ', (ROOT / 'CHANGELOG.md').read_text())
        uuid = json.loads((ROOT / 'extension/metadata.json').read_text())['uuid']
        for name in ('Makefile', 'packaging/hosplot.spec', 'install-extension.sh', 'README.md'):
            self.assertIn(uuid, (ROOT / name).read_text(), name)
        zone = ET.parse(ROOT / 'data/firewalld-policy.xml').getroot().find('ingress-zone').attrib['name']
        self.assertIn(f'FW_ZONE, FW_POLICY, NFT_TABLE = "{zone}"', engine)

    def test_policy_requires_administrator_for_active_session(self):
        root = ET.parse(ROOT / 'data/io.github.hrr-yassin.hosplot.policy').getroot()
        actions = {a.attrib['id']: a for a in root.findall('action')}
        manage = actions['io.github.hrr-yassin.hosplot.manage'].find('defaults')
        self.assertEqual(manage.findtext('allow_active'), 'auth_admin_keep')
        self.assertEqual(manage.findtext('allow_any'), 'no')
        self.assertEqual(manage.findtext('allow_inactive'), 'no')
        share = actions['io.github.hrr-yassin.hosplot.share'].find('defaults')
        self.assertEqual(share.findtext('allow_active'), 'auth_self_keep')
        self.assertEqual(share.findtext('allow_any'), 'no')
        for action in ('read', 'power'):
            defaults = actions['io.github.hrr-yassin.hosplot.' + action].find('defaults')
            self.assertEqual(defaults.findtext('allow_active'), 'yes')
            self.assertEqual(defaults.findtext('allow_any'), 'no')
            self.assertEqual(defaults.findtext('allow_inactive'), 'no')
        ET.parse(ROOT / 'data/io.github.hrr_yassin.Hosplot.conf')

    def test_metadata_and_modules(self):
        metadata = json.loads((ROOT / 'extension/metadata.json').read_text())
        self.assertEqual(metadata['shell-version'], ['50', '51'])
        self.assertNotIn('version', metadata, 'extensions.gnome.org assigns it')
        for path in (ROOT / 'extension').glob('*.js'):
            subprocess.run(['node', '--input-type=module', '--check'],
                           input=path.read_text(), text=True, check=True)

    def test_shell_scripts_parse_and_private_images_are_ignored(self):
        for script in [*ROOT.glob('*.sh'), *ROOT.glob('scripts/*.sh'), *ROOT.glob('tests/*.sh')]:
            subprocess.run(['bash', '-n', script], check=True)
        self.assertIn('screenshots/', (ROOT / '.gitignore').read_text())


if __name__ == '__main__':
    unittest.main()
