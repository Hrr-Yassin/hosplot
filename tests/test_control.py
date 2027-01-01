import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from control import Controller, load_engine
from errors import ControlError, ServiceQueryError


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.engine = load_engine(Path(__file__).resolve().parents[1] / 'backend/hosplot')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine.CONF = Path(self.tmp.name) / 'hotspot.conf'
        self.control = Controller(self.engine)
        self.state = patch.object(self.control, 'service_state', return_value='inactive').start()
        self.addCleanup(patch.stopall)

    def test_connection_qr_encodes_escaped_credentials_without_changing_config(self):
        from unittest.mock import Mock
        fake = Mock()
        fake.QRCode.return_value.get_matrix.return_value = [[True, False], [False, True]]
        self.engine.CONF.write_text('[hotspot]\nssid = Cafe;Wi:Fi\npassphrase = test;pass:123\n')
        original = self.engine.CONF.read_text()
        with patch.dict(sys.modules, {'qrcode': fake}):
            result = json.loads(self.control.connection_qr())
        fake.QRCode.return_value.add_data.assert_called_once_with(
            r'WIFI:T:WPA;S:Cafe\;Wi\:Fi;P:test\;pass\:123;;')
        self.assertEqual(result['matrix'], [[True, False], [False, True]])
        self.assertEqual(result['ssid'], 'Cafe;Wi:Fi')
        self.assertEqual(result['password'], 'test;pass:123')
        self.assertEqual(self.engine.CONF.read_text(), original)

    def test_preserves_comments_unknown_settings_and_secret(self):
        original = '# custom\n[hotspot]\nssid = Old\npassphrase = keep-this-secret\ncountry = MA\ncustom = value\n'
        self.engine.CONF.write_text(original)
        self.control.configure('New Wi-Fi', '')
        text = self.engine.CONF.read_text()
        self.assertIn('# custom', text)
        self.assertIn('custom = value', text)
        self.assertIn('country = MA', text)
        self.assertIn('passphrase = keep-this-secret', text)
        self.assertEqual(stat.S_IMODE(self.engine.CONF.stat().st_mode), 0o600)

    def test_configure_refused_during_all_live_states(self):
        for state in ('active', 'activating', 'deactivating', 'reloading'):
            self.state.return_value = state
            with self.assertRaises(ControlError):
                self.control.configure('Name', 'password123')
            self.assertFalse(self.engine.CONF.exists())

    def test_invalid_inputs_never_written(self):
        for ssid, password in [('x\ninject', 'password123'), ('x'*33, 'password123'),
                               ('Valid', 'short'), ('Valid', 'password\n123'),
                               (' padded ', 'password123'), ('Valid', ' password123 ')]:
            with self.assertRaises(ControlError):
                self.control.configure(ssid, password)
            self.assertFalse(self.engine.CONF.exists())

    def test_status_allowlist_no_secret_or_raw_error(self):
        self.state.return_value = 'active'
        with patch.object(self.engine, 'read_state', return_value={
                'phase': 'degraded', 'passphrase': 'secret', 'error': 'secret'}):
            status = self.control.status()
        self.assertNotIn('secret', status)
        self.assertEqual(set(json.loads(status)), {'service', 'phase', 'ssid', 'devices', 'error'})

    def test_stale_state_not_reported_after_stop(self):
        with patch.object(self.engine, 'read_state', side_effect=AssertionError('stale state read')):
            self.assertEqual(json.loads(self.control.status())['phase'], 'inactive')

    def test_count_associated_devices_not_dhcp_leases(self):
        self.state.return_value = 'active'
        with patch.object(self.engine, 'read_state', return_value={'phase': 'running'}), \
             patch.object(self.control, 'command', return_value=(0, 'aa:bb:cc:dd:ee:ff\nflags=[ASSOC]\n00:11:22:33:44:55\nflags=[ASSOC]\n02:00:00:00:00:01\nflags=[AUTH]\n')):
            self.assertEqual(json.loads(self.control.status())['devices'], 2)

    def test_command_failure_sanitized(self):
        with patch.object(self.control, 'command', return_value=(1, 'password123')):
            with self.assertRaises(ControlError) as error:
                self.control.set_enabled(True)
            self.assertNotIn('password123', str(error.exception))

    def test_station_timeout_preserves_power_status(self):
        self.state.return_value = 'active'
        with patch.object(self.engine, 'read_state', return_value={'phase': 'running'}), \
             patch.object(self.control, 'command', side_effect=subprocess.TimeoutExpired('hostapd_cli', 3)) as command:
            result = json.loads(self.control.status())
        self.assertEqual(result['service'], 'active')
        self.assertEqual(result['phase'], 'running')
        self.assertEqual(result['devices'], -1)
        args = command.call_args.args[0]
        self.assertEqual(args[args.index('-s') + 1], str(self.engine.RUN / 'hostapd'))

    def test_atomic_failure_preserves_existing_file(self):
        original = '[hotspot]\nssid = Original\npassphrase = original-secret\n'
        self.engine.CONF.write_text(original)
        with patch.object(self.engine.os, 'replace', side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):
                self.control.configure('New', 'password123')
        self.assertEqual(self.engine.CONF.read_text(), original)
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [self.engine.CONF])

    def test_symlink_refused(self):
        target = Path(self.tmp.name) / 'target'
        target.write_text('[hotspot]\nssid = Original\n')
        self.engine.CONF.symlink_to(target)
        with self.assertRaises(ControlError):
            self.control.configure('New', '')
        self.assertIn('Original', target.read_text())

    def test_blank_password_without_existing_one_generates_it(self):
        self.control.configure('New', '')
        self.assertGreaterEqual(len(self.engine.load_config()['passphrase']), 16)

    def test_qr_refuses_an_unset_password(self):
        with patch.dict(sys.modules, {'qrcode': __import__('unittest.mock').mock.Mock()}):
            with self.assertRaisesRegex(ControlError, 'password'):
                self.control.connection_qr()

    def test_known_reasons_are_explained_and_unknown_ones_ignored(self):
        for service, phase in (('active', 'waiting-upstream'), ('failed', 'stopped')):
            self.state.return_value = service
            with patch.object(self.engine, 'read_state', return_value={'phase': phase, 'reason': 'forbidden-channel'}):
                self.assertIn('2.4 GHz', json.loads(self.control.status())['error'])
        self.state.return_value = 'active'
        with patch.object(self.engine, 'read_state', return_value={'phase': 'running', 'reason': 'SECRET'}), \
             patch.object(self.control, 'command', return_value=(0, '')):
            self.assertEqual(json.loads(self.control.status())['error'], '')

    def test_slow_systemd_is_retried_once_then_reported_as_unanswered(self):
        patch.stopall()
        slow = subprocess.TimeoutExpired('systemctl', 3)
        with patch.object(self.control, 'command', side_effect=[slow, (0, 'active\n')]):
            self.assertEqual(self.control.service_state(), 'active')
        with patch.object(self.control, 'command', side_effect=slow), self.assertRaises(ServiceQueryError):
            self.control.service_state()

    def test_restart_reloads_saved_configuration(self):
        self.control.configure('Saved network', 'new-password123')
        restarted = Controller(self.engine)
        with patch.object(restarted, 'service_state', return_value='inactive'):
            result = json.loads(restarted.status())
        self.assertEqual(result['ssid'], 'Saved network')
        self.assertNotIn('new-password123', json.dumps(result))


if __name__ == '__main__':
    unittest.main()
