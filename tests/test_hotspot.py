import importlib.machinery
import importlib.util
import unittest
from unittest.mock import patch, Mock
from contextlib import ExitStack
import json

loader = importlib.machinery.SourceFileLoader('hotspot', 'fedora-mobile-hotspot')
spec = importlib.util.spec_from_loader(loader.name, loader)
h = importlib.util.module_from_spec(spec)
loader.exec_module(h)

ORIGINAL = '11111111-1111-1111-1111-111111111111'
TEMP = '22222222-2222-2222-2222-222222222222'
OTHER = '33333333-3333-3333-3333-333333333333'
BSSID = '02:11:22:33:44:10'
PHY = '* 2412.0 MHz [1] (22.0 dBm)\n* 5200.0 MHz [40] (22.0 dBm) (no IR)\n'


class HotspotTests(unittest.TestCase):
    def startup(self, auto='yes', scan=None, run_error=False, restriction='no IR'):
        state, calls = {}, []
        scan = scan if scan is not None else '\n'.join([
            '02\\:11\\:22\\:33\\:44\\:01:Home:2412 MHz:20',
            '02\\:11\\:22\\:33\\:44\\:02:Home:2437 MHz:80',
            '02\\:11\\:22\\:33\\:44\\:03:Other:2462 MHz:99',
            '02\\:11\\:22\\:33\\:44\\:04:Home:2462 MHz:98'])
        def command(args, **kwargs):
            calls.append(args)
            if 'GENERAL.CON-UUID' in args:
                return 0, TEMP if state.get('fallback') else ORIGINAL, ''
            if '802-11-wireless.ssid' in args:
                return 0, 'Home\n', ''
            if 'BSSID,SSID,FREQ,SIGNAL' in args:
                return 0, scan, ''
            if 'connection.uuid' in args:
                return 0, TEMP, ''
            if args[:2] == ['ip', '-j']:
                return 0, '[{"dst":"10.42.0.128/25"}]', ''
            return 0, '', ''
        with ExitStack() as stack:
            for name, kwargs in {
                'need_root': {}, 'need_tools': {},
                'find_sta': {'return_value': ('wlan0', 0, {'freq': 5200, 'ssid': 'Home'})},
                'phy_text': {'return_value': PHY.replace('no IR', restriction) + '* 2437.0 MHz [6] (22.0 dBm)\n* 2462.0 MHz [11] (disabled)\n'},
                'parse_modes': {'return_value': ['managed', 'AP']},
                'parse_combos': {'return_value': []},
                'find_sta_ap_combo': {'return_value': {'channels': 1}},
                'sta_link': {'return_value': {'freq': 2437, 'ssid': 'Home'}},
                'regdom': {'return_value': 'MA'},
                'read_state': {'side_effect': lambda: dict(state)},
                'write_state': {'side_effect': lambda **kw: state.update(kw)},
                'sh': {'side_effect': command},
                'iw_devs': {'return_value': {}}, 'fw_down': {}, 'kill_pid': {},
            }.items():
                stack.enter_context(patch.object(h, name, **kwargs))
            for name in ['create_vif', 'setup_system', 'start_ap', 'start_dns', 'loop', 'kill_hostapd']:
                stack.enter_context(patch.object(h.Hotspot, name,
                    side_effect=h.HotspotError('mock failure') if run_error and name == 'setup_system' else None))
            result = h.cmd_run(dict(h.DEFAULTS, auto_fallback=auto))
        return result, state, calls

    def test_cmd_run_real_preflight_scans_strongest_allowed_same_ssid_and_restores(self):
        result, state, calls = self.startup()
        self.assertEqual(result, 0)
        modify = next(c for c in calls if 'modify' in c)
        self.assertEqual(modify[modify.index('802-11-wireless.channel') + 1], '6')
        self.assertIn('02:11:22:33:44:02', modify)
        self.assertEqual(state['subnet'], '10.42.1.0/24')
        self.assertEqual(state['fallback'], {})
        self.assertIn(['nmcli', 'connection', 'up', 'uuid', ORIGINAL], calls)
        self.assertIn(['nmcli', 'connection', 'delete', 'uuid', TEMP], calls)

    def test_preflight_disabled_radar_and_noir_all_fallback(self):
        for restriction in ['disabled', 'radar detection', 'no IR']:
            with self.subTest(restriction=restriction):
                result, state, calls = self.startup(restriction=restriction)
                self.assertEqual(result, 0)
                self.assertTrue(any('clone' in call for call in calls))

    def test_stop_calls_cleanup_and_profile_restoration(self):
        state = {'fallback': {'sta': 'wlan0', 'original': ORIGINAL, 'temporary': TEMP}}
        with patch.object(h, 'need_root'), patch.object(h, 'read_state', return_value=state), \
             patch.object(h, 'active_uuid', return_value=TEMP), \
             patch.object(h, 'sh', return_value=(0, '', '')) as command, \
             patch.object(h, 'write_state'), patch.object(h, 'iw_devs', return_value={}), \
             patch.object(h, 'fw_down'), patch.object(h, 'kill_pid'):
            self.assertEqual(h.cmd_stop(dict(h.DEFAULTS)), 0)
        command.assert_any_call(['nmcli', 'connection', 'up', 'uuid', ORIGINAL], timeout=30)
        command.assert_any_call(['nmcli', 'connection', 'delete', 'uuid', TEMP], timeout=15)

    def test_cmd_run_disabled_fallback_and_missing_same_ssid_fail(self):
        for options in [dict(auto='no'), dict(scan='02\\:11\\:22\\:33\\:44\\:02:Other:2437:99')]:
            result, state, calls = self.startup(**options)
            self.assertEqual(result, 2)
            self.assertFalse(any('clone' in call for call in calls))

    def test_cmd_run_failure_also_restores_profile(self):
        result, state, calls = self.startup(run_error=True)
        self.assertEqual(result, 2)
        self.assertEqual(state['fallback'], {})
        self.assertIn(['nmcli', 'connection', 'up', 'uuid', ORIGINAL], calls)

    def test_subnet_search_all_routes_and_exhaustion(self):
        for routes, expected in [
            ([{'dst': '10.42.0.0/16'}], '192.168.0.0/24'),
            ([{'dst': '10.42.0.0/23'}, {'dst': '10.42.2.1/32'}], '10.42.3.0/24'),
            ([], h.DEFAULTS['subnet']),
        ]:
            with patch.object(h, 'sh', return_value=(0, json.dumps(routes), '')):
                self.assertEqual(h.choose_subnet(dict(h.DEFAULTS)), expected)
        with patch.object(h, 'sh', return_value=(0, '[{"dst":"10.0.0.0/8"},{"dst":"192.168.0.0/16"}]', '')):
            with self.assertRaises(h.HotspotError):
                h.choose_subnet(dict(h.DEFAULTS))

    def test_6ghz_error_is_generic(self):
        with self.assertRaises(h.HotspotError) as caught:
            h.hostapd_conf(dict(h.DEFAULTS), 5955, 'MA', '/run/test')
        self.assertNotIn('AX200', str(caught.exception))

    def test_real_frequency_format(self):
        self.assertEqual(h.parse_freq_flags(PHY), {2412: set(), 5200: {'no-ir'}})

    def test_unknown_disabled_dfs_noir_6ghz_rejected(self):
        for freq, flags in [(2412, {'disabled'}), (5200, {'no-ir'}),
                            (5260, {'radar'}), (5955, set())]:
            self.assertFalse(h.ap_allowed(freq, {freq: flags}))
        self.assertFalse(h.ap_allowed(2412, {}))

    def test_same_channel_combo_not_p2p_combo(self):
        text = '''valid interface combinations:
 * #{ managed } <= 1, #{ P2P-client, P2P-GO } <= 1,
   total <= 3, #channels <= 2
 * #{ managed } <= 1, #{ AP, P2P-GO } <= 1,
   total <= 3, #channels <= 1
'''
        self.assertEqual(h.find_sta_ap_combo(h.parse_combos(text))['channels'], 1)

    def test_allowed_upstream_does_not_touch_networkmanager(self):
        link = {'freq': 2412}
        with patch.object(h, 'phy_text', return_value=PHY), patch.object(h, 'sh') as sh:
            self.assertIs(h.compatible_upstream(dict(h.DEFAULTS), 'wlan0', 0, link), link)
            sh.assert_not_called()

    def fallback(self, activation_fails=False, other_ssid=False):
        state, calls = {}, []
        def write(**kw):
            state.update(kw)
        def command(cmd, **kw):
            calls.append(cmd)
            if 'GENERAL.CON-UUID' in cmd:
                return 0, ORIGINAL, ''
            if '802-11-wireless.ssid' in cmd:
                return 0, 'Profile: café\\name\n', ''
            if 'BSSID,SSID,FREQ,SIGNAL' in cmd:
                escape = lambda value: value.replace('\\', '\\\\').replace(':', '\\:')
                name = 'Other' if other_ssid else 'Profile: café\\name'
                return 0, ':'.join([escape(BSSID), escape(name), '2412 MHz', '52']) + '\n', '' 
            if 'connection.uuid' in cmd:
                return 0, TEMP, ''
            if 'up' in cmd and activation_fails:
                return 10, '', 'activation failed'
            return 0, '', ''
        with patch.object(h, 'phy_text', return_value=PHY), \
             patch.object(h, 'read_state', side_effect=lambda: dict(state)), \
             patch.object(h, 'write_state', side_effect=write), \
             patch.object(h, 'sta_link', return_value={'freq': 2412}), \
             patch.object(h, 'sh', side_effect=command):
            if activation_fails or other_ssid:
                with self.assertRaises(h.HotspotError):
                    h.compatible_upstream(dict(h.DEFAULTS), 'wlan0', 0, {'freq': 5200})
            else:
                self.assertEqual(h.compatible_upstream(dict(h.DEFAULTS), 'wlan0', 0,
                                                       {'freq': 5200})['freq'], 2412)
        return state, calls

    def test_fallback_clones_uuid_and_preserves_original(self):
        state, calls = self.fallback()
        clone = next(c for c in calls if 'clone' in c)
        self.assertIn('--temporary', clone)
        self.assertIn(ORIGINAL, clone)
        modify = next(c for c in calls if 'modify' in c)
        self.assertIn(TEMP, modify)
        self.assertNotIn(ORIGINAL, modify)
        self.assertIn(BSSID, modify)
        self.assertEqual(modify[modify.index("802-11-wireless.channel") + 1], "1")
        self.assertEqual(modify[modify.index("802-11-wireless.band") + 1], "bg")
        self.assertEqual(state['fallback']['original'], ORIGINAL)

    def test_failed_activation_removes_temporary_profile(self):
        state, calls = self.fallback(activation_fails=True)
        self.assertEqual(state['fallback'], {})
        self.assertIn(['nmcli', 'connection', 'delete', 'uuid', TEMP], calls)

    def test_never_connect_to_other_ssid(self):
        _, calls = self.fallback(other_ssid=True)
        self.assertFalse(any('clone' in c or 'up' in c for c in calls))

    def test_fallback_can_be_disabled(self):
        with patch.object(h, 'phy_text', return_value=PHY), patch.object(h, 'sh') as sh:
            with self.assertRaises(h.HotspotError):
                h.compatible_upstream(dict(h.DEFAULTS, auto_fallback='no'), 'wlan0', 0, {'freq': 5200})
            sh.assert_not_called()

    def restore(self, current, fail=False):
        state = {'fallback': {'sta': 'wlan0', 'original': ORIGINAL, 'temporary': TEMP}}
        with patch.object(h, 'read_state', return_value=state), \
             patch.object(h, 'active_uuid', return_value=current), \
             patch.object(h, 'write_state') as write, \
             patch.object(h, 'sh', return_value=(1 if fail else 0, '', '')) as sh:
            h.restore_profile()
            return sh.call_args_list, write

    def test_restore_original_when_fallback_active(self):
        calls, write = self.restore(TEMP)
        self.assertIn(ORIGINAL, calls[0].args[0])
        self.assertIn('up', calls[0].args[0])
        write.assert_called_once_with(fallback={})

    def test_restore_does_not_override_user_network_change(self):
        calls, _ = self.restore(OTHER)
        self.assertEqual(len(calls), 1)
        self.assertIn('delete', calls[0].args[0])

    def test_restore_failure_preserves_recovery_state(self):
        calls, write = self.restore(TEMP, fail=True)
        self.assertEqual(len(calls), 1)
        write.assert_not_called()

    def test_subnet_avoids_overlapping_route_not_just_gateway(self):
        with patch.object(h, 'sh', return_value=(0, '[{"dst":"10.42.0.128/25"}]', '')):
            self.assertEqual(h.choose_subnet(dict(h.DEFAULTS)), '10.42.1.0/24')

    def test_subnet_ignores_default_but_includes_ap_routes(self):
        routes = '[{"dst":"default"},{"dst":"10.42.0.0/24","dev":"hotspot0"}]'
        with patch.object(h, 'sh', return_value=(0, routes, '')):
            self.assertEqual(h.choose_subnet(dict(h.DEFAULTS)), '10.42.1.0/24')

    def test_subnet_route_query_failure_is_explicit(self):
        with patch.object(h, 'sh', return_value=(1, '', 'denied')):
            with self.assertRaises(h.HotspotError):
                h.choose_subnet(dict(h.DEFAULTS))

    def test_ssid_is_encoded_for_hostapd(self):
        cfg = dict(h.DEFAULTS, ssid=' café#\\test ')
        conf = h.hostapd_conf(cfg, 2412, 'MA', '/run/test')
        self.assertIn('ssid2=' + cfg['ssid'].encode().hex(), conf)

    def test_ssid_line_injection_rejected(self):
        with self.assertRaises(h.HotspotError):
            h.validate(dict(h.DEFAULTS, ssid='test\nchannel=40'))

    def test_dns_short_response_returns_false(self):
        with patch.object(h.socket, 'socket') as sock:
            sock.return_value.recvfrom.return_value = (b'x', ('10.42.0.1', 53))
            self.assertFalse(h.dns_query('10.42.0.1'))

    def test_running_only_after_dns_start(self):
        events = []
        plan = {'sta': 'wlan0', 'phy': 0, 'subnet': '10.42.1.0/24', 'notes': [],
                'link': {'freq': 2412}}
        with patch.object(h, 'regdom', return_value='MA'), \
             patch.object(h, 'write_state', side_effect=lambda **kw: events.append(kw.get('phase'))), \
             patch.object(h, 'phy_text', return_value=PHY):
            hs = h.Hotspot(dict(h.DEFAULTS), plan)
            for method in ['create_vif', 'setup_system', 'start_ap', 'loop']:
                setattr(hs, method, lambda *a: None)
            hs.start_dns = lambda: events.append('dns-ready')
            hs.run()
        self.assertLess(events.index('dns-ready'), events.index('running'))
        self.assertEqual(hs.gw, '10.42.1.1')

    def test_dns_failure_never_publishes_running(self):
        events = []
        plan = {'sta': 'wlan0', 'phy': 0, 'subnet': '10.42.0.0/24',
                'notes': [], 'link': {'freq': 2412}}
        with patch.object(h, 'regdom', return_value='MA'), \
             patch.object(h, 'write_state', side_effect=lambda **kw: events.append(kw.get('phase'))), \
             patch.object(h, 'phy_text', return_value=PHY):
            hs = h.Hotspot(dict(h.DEFAULTS), plan)
            for method in ['create_vif', 'setup_system', 'start_ap', 'loop']:
                setattr(hs, method, lambda *a: None)
            hs.start_dns = lambda: (_ for _ in ()).throw(h.HotspotError('DNS failed'))
            with self.assertRaises(h.HotspotError):
                hs.run()
        self.assertNotIn('running', events)

    def test_loopback_subnet_rejected(self):
        with self.assertRaises(h.HotspotError):
            h.validate(dict(h.DEFAULTS, subnet='127.0.0.0/24'))

    def test_stop_failure_does_not_cleanup_live_service(self):
        with patch.object(h, 'need_root'), \
             patch.object(h, 'sh', return_value=(1, '', 'stop failed')), \
             patch.object(h, 'cleanup') as cleanup:
            with self.assertRaises(h.HotspotError):
                h.cmd_stop(dict(h.DEFAULTS))
            cleanup.assert_not_called()

    def test_active_degraded_service_is_not_success(self):
        with patch.object(h, 'need_root'), \
             patch.object(h, 'is_active', return_value=True), \
             patch.object(h, 'read_state', return_value={'phase': 'degraded'}):
            with self.assertRaises(h.HotspotError):
                h.cmd_start(dict(h.DEFAULTS))


if __name__ == '__main__':
    unittest.main()
