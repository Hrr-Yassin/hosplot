import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from errors import ServiceQueryError
from devices import Devices, DEFAULT, mac_address, policy_value, associated_macs

MAC = '02:11:22:33:44:55'


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.controller = Mock()
        self.controller.engine.RUN = self.root
        self.controller.engine.UNIT = 'hosplot.service'
        self.controller.engine.load_config.return_value = dict(ap_iface='hotspot0', subnet='10.42.0.0/24')
        self.controller.engine.read_state.return_value = {'phase': 'running'}
        self.controller.service_state.return_value = 'active'
        self.controller.command.return_value = (0, '')
        self.clock = Mock(return_value=100.)
        self.devices = Devices(self.controller, self.root / 'devices.json', self.clock)
        self.devices.hostapd = Mock(return_value=MAC + '\nflags=[AUTH][ASSOC][AUTHORIZED]\n')
        self.devices.firewall = Mock()
        self.devices.bandwidth = Mock()
        self.devices.counters = Mock(return_value=True)
        self.identity = patch('devices.Path.read_text', autospec=True)
        original_read = Path.read_text
        self.identity.start().side_effect = lambda path, *a, **kw: '12' if str(path).startswith('/sys/class/net/') else original_read(path, *a, **kw)
        self.addCleanup(self.identity.stop)

    def test_corrupt_history_is_preserved_and_fails_closed(self):
        for content in ('{', '[]', '{"invalid": {}}'):
            with self.subTest(content=content):
                self.devices.path.write_text(content)
                restarted = Devices(self.controller, self.devices.path)
                self.assertIn('invalid', restarted.snapshot()['error'])
                with self.assertRaises(ValueError):
                    restarted.tick()
                self.assertEqual(self.devices.path.read_text(), content)
                self.controller.command.assert_any_call(
                    ['systemctl', 'stop', 'hosplot.service'], timeout=90)

    def test_stable_poll_skips_acl_and_batches_accounting_writes(self):
        self.devices.tick()
        original = self.devices.path.stat().st_mtime_ns
        self.devices.hostapd.reset_mock()
        self.clock.return_value = 102
        self.devices.tick()
        self.assertEqual(self.devices.path.stat().st_mtime_ns, original)
        self.assertFalse(any(c.args[1] == 'deny_acl' for c in self.devices.hostapd.call_args_list))
        self.clock.return_value = 132
        self.devices.tick()
        self.assertTrue(any(c.args[1] == 'deny_acl' for c in self.devices.hostapd.call_args_list))

    def test_getdevices_does_not_wait_for_blocked_tick(self):
        import service
        self.devices.tick()
        entered, release = threading.Event(), threading.Event()
        def blocked():
            entered.set()
            release.wait(3)
        self.devices._tick = blocked
        worker = threading.Thread(target=self.devices.tick)
        worker.start()
        try:
            self.assertTrue(entered.wait(1))
            api = object.__new__(service.Service)
            api.devices = self.devices
            replies = []
            api.dispatch = lambda sender, action, work, reply, error: reply(work())
            started = time.monotonic()
            api.GetDevices('test', replies.append, self.fail)
            self.assertLess(time.monotonic() - started, .25)
            result = json.loads(replies[0])
            self.assertEqual(result['devices'][0]['mac'], MAC)
            result['devices'][0]['policy']['blocked'] = True
            self.assertFalse(self.devices.snapshot()['devices'][0]['policy']['blocked'])
        finally:
            release.set()
            worker.join(3)

    def test_cache_refreshed_after_mutations_and_off_tick(self):
        self.devices.set_policy(MAC, dict(DEFAULT, upload_kbps=42))
        self.assertEqual(self.devices.snapshot()['devices'][0]['policy']['upload_kbps'], 42)
        self.devices.disconnect(MAC)
        self.assertFalse(self.devices.snapshot()['devices'][0]['connected'])
        self.devices.reset_usage(MAC)
        self.assertEqual(self.devices.snapshot()['devices'][0]['upload_bytes'], 0)
        self.controller.service_state.return_value = 'inactive'
        self.devices.tick()
        self.assertIsNone(self.devices.snapshot()['devices'][0]['connected'])
        self.assertEqual(self.devices.snapshot()['error'], '')

    def test_validation_prevents_injection_and_invalid_limits(self):
        for value in ('ff:ff:ff:ff:ff:ff', '00:00:00:00:00:00', MAC + '; reboot', 'invalid'):
            with self.assertRaises(ValueError):
                mac_address(value)
        self.assertEqual(mac_address(MAC.upper()), MAC)
        self.assertEqual(associated_macs(MAC + '\nflags=[AUTH]\n'), set())
        self.assertEqual(associated_macs(MAC + '\nflags=[AUTH][ASSOC]\n'), {MAC})
        for value in (-1, 1.5, True, 10000001):
            with self.assertRaises(ValueError):
                policy_value(dict(DEFAULT, upload_kbps=value))
        with self.assertRaises(ValueError):
            policy_value(dict(DEFAULT, command='reboot'))

    def test_tracking_lease_expiry_reconnect_and_duration(self):
        (self.root / 'dnsmasq.leases').write_text(f'0 {MAC} 10.42.0.20 phone *\n0 aa:bb:cc:dd:ee:ff 10.42.0.21 stale *\n')
        self.devices.tick()
        self.clock.return_value = 104
        self.devices.tick()
        row = self.devices.snapshot()['devices'][0]
        self.assertTrue(row['connected'])
        self.assertEqual(row['duration_seconds'], 4)
        self.assertEqual(row['name'], 'phone')
        self.assertEqual(row['ipv4'], '10.42.0.20')
        self.assertTrue(row['randomized'])
        (self.root / 'dnsmasq.leases').write_text(f'1 {MAC} 10.42.0.20 expired *\n')
        self.devices.hostapd.return_value = ''
        self.devices.tick()
        self.assertFalse(self.devices.snapshot()['devices'][0]['connected'])
        self.devices.hostapd.return_value = MAC + '\nflags=[ASSOC]\n'
        self.clock.return_value = 110
        self.devices.tick()
        row = self.devices.snapshot()['devices'][0]
        self.assertEqual(row['duration_seconds'], 0)
        self.assertIsNone(row['ipv4'])
        self.assertIsNone(row['name'])

    def test_measured_rates_and_first_sample_unavailable(self):
        self.devices.tick()
        self.assertIsNone(self.devices.snapshot()['devices'][0]['upload_bps'])
        def counters():
            self.devices.records[MAC]['upload_bytes'] += 400
            self.devices.records[MAC]['download_bytes'] += 800
            return True
        self.devices.counters.side_effect = counters
        self.clock.return_value = 102
        self.devices.tick()
        row = self.devices.snapshot()['devices'][0]
        self.assertEqual(row['upload_bps'], 200)
        self.assertEqual(row['download_bps'], 400)
        self.controller.service_state.return_value = 'inactive'
        self.devices.tick()
        self.assertIsNone(self.devices.snapshot()['devices'][0]['connected'])

    def test_policy_persists_and_quota_block_deauthenticates(self):
        self.devices.set_policy(MAC, dict(DEFAULT, upload_kbps=1000, quota_bytes=100))
        self.devices.records[MAC]['upload_bytes'] = 100
        self.devices.save()
        self.devices.tick()
        self.devices.hostapd.assert_any_call(self.controller.engine.load_config(), 'deny_acl', 'ADD_MAC', MAC)
        self.devices.hostapd.assert_any_call(self.controller.engine.load_config(), 'deauthenticate', MAC)
        restarted = Devices(self.controller, self.devices.path)
        self.assertEqual(restarted.records[MAC]['policy']['upload_kbps'], 1000)
        self.assertTrue(restarted.snapshot()['devices'][0]['quota_reached'])
        self.assertEqual(self.devices.path.stat().st_mode & 0o777, 0o600)

    def test_disconnect_quota_does_not_add_mac_to_deny_list(self):
        self.devices.set_policy(MAC, dict(DEFAULT, quota_bytes=1, quota_action='disconnect'))
        self.devices.records[MAC]['upload_bytes'] = 1
        self.devices.save()
        self.devices.tick()
        self.devices.hostapd.assert_any_call(self.controller.engine.load_config(), 'deny_acl', 'DEL_MAC', MAC)
        self.devices.hostapd.assert_any_call(self.controller.engine.load_config(), 'deauthenticate', MAC)

    def test_reset_does_not_restore_old_counter(self):
        self.devices.record(MAC)['upload_bytes'] = 100
        self.devices.save()
        self.devices.identity = ('hotspot0', '12')
        self.devices.reset_usage(MAC)
        self.assertEqual(self.devices.records[MAC]['upload_bytes'], 0)
        self.devices.firewall.assert_any_call('hotspot0', True)

    def test_enforcement_failure_stops_protected_hotspot(self):
        self.devices.record(MAC)['policy']['blocked'] = True
        self.devices.save()
        self.devices.firewall.side_effect = RuntimeError('private error')
        with self.assertRaises(RuntimeError):
            self.devices.tick()
        self.controller.command.assert_any_call(['systemctl', 'stop', 'hosplot.service'], timeout=90)
        snapshot = self.devices.snapshot()
        self.assertFalse(snapshot['available'])
        self.assertNotIn('private error', snapshot['error'])

    def test_slow_systemd_does_not_stop_sharing_until_it_persists(self):
        self.devices.record(MAC)['policy']['blocked'] = True
        self.devices.save()
        stop = ['systemctl', 'stop', 'hosplot.service']
        stopped = lambda: any(call.args[0] == stop for call in self.controller.command.call_args_list)
        self.controller.service_state.side_effect = ServiceQueryError('busy')
        for expected in (False, False, True):
            with self.assertRaises(ServiceQueryError):
                self.devices.tick()
            self.assertEqual(stopped(), expected)

    def test_firewall_shared_quota_and_mac_blocks_both_directions(self):
        self.devices.record(MAC)['policy'].update(blocked=True, quota_bytes=1024)
        with patch.object(self.devices, 'nft') as nft:
            Devices.firewall(self.devices, 'hotspot0', True)
        script = nft.call_args.args[0]
        self.assertIn('ether saddr ' + MAC + ' drop', script)
        self.assertIn('ether daddr ' + MAC + ' drop', script)
        self.assertEqual(script.count('quota name q_021122334455 drop'), 2)
        self.assertEqual(script.count('add quota'), 1)
        self.assertNotIn('flush ruleset', script)

    def test_bandwidth_upload_ingress_download_egress_and_unlimited(self):
        self.devices.record(MAC)['policy'].update(upload_kbps=1000, download_kbps=2000)
        self.devices.run = Mock(return_value='')
        self.controller.command.return_value = (0, 'qdisc clsact')
        Devices.bandwidth(self.devices, 'hotspot0')
        calls = [' '.join(c.args[0]) for c in self.devices.run.call_args_list]
        self.assertTrue(any('ingress' in c and 'src_mac ' + MAC in c and '1000kbit' in c for c in calls))
        self.assertTrue(any('egress' in c and 'dst_mac ' + MAC in c and '2000kbit' in c for c in calls))
        self.devices.records[MAC]['policy'] = dict(DEFAULT)
        self.devices.run.reset_mock()
        Devices.bandwidth(self.devices, 'hotspot0')
        self.assertTrue(all(c.args[0][-2:] == ['gact', 'pass'] for c in self.devices.run.call_args_list))

    def test_disconnect_refuses_stopped_service_and_invalid_mac(self):
        self.controller.service_state.return_value = 'inactive'
        with self.assertRaises(ValueError):
            self.devices.disconnect(MAC)
        with self.assertRaises(ValueError):
            self.devices.disconnect(MAC + '\n')
        self.devices.hostapd.assert_not_called()

    def test_prepare_applies_policies_before_writing_hostapd_deny_file(self):
        self.devices.record(MAC)['policy']['blocked'] = True
        self.devices.save()
        self.devices.prepare()
        self.devices.firewall.assert_called_once()
        self.devices.bandwidth.assert_called_once()
        self.assertEqual((self.root / 'device-deny').read_text(), MAC + '\n')


if __name__ == '__main__':
    unittest.main()
