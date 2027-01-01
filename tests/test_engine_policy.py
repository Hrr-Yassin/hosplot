from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from control import load_engine


class EnginePolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine = load_engine(Path(__file__).resolve().parents[1] / 'backend/hosplot')
        self.engine.RUN = Path(self.tmp.name)
        self.hotspot = self.engine.Hotspot(dict(self.engine.DEFAULTS, country='MA', passphrase='test-password'),
            dict(sta='wlan0', phy=0, link=dict(freq=2412)))

    def test_preparation_failure_never_starts_hostapd(self):
        with patch('pathlib.Path.exists', return_value=True), \
             patch.object(self.engine, 'write_state'), \
             patch.object(self.engine, 'sh', return_value=(1, '', 'private details')), \
             patch.object(self.engine.subprocess, 'Popen') as process:
            with self.assertRaises(self.engine.HotspotError) as error:
                self.hotspot.start_ap(2412)
            process.assert_not_called()
            self.assertNotIn('private details', str(error.exception))

    def test_saved_policy_preparation_precedes_hostapd_and_adds_isolation(self):
        events = []
        def command(args, **kwargs):
            if 'prepare.py' in args[-1]:
                events.append('prepare')
            return (0, '', '')
        with patch('pathlib.Path.exists', return_value=True), \
             patch.object(self.engine, 'write_state') as state, \
             patch.object(self.engine, 'sh', side_effect=command), \
             patch.object(self.engine, 'iw_devs', return_value={'hotspot0': {'freq': 2412}}), \
             patch.object(self.engine.subprocess, 'Popen', side_effect=lambda *a, **kw: events.append('hostapd')), \
             patch.object(self.hotspot, 'pids'), \
             patch.object(self.hotspot, 'wait_enabled', return_value=True):
            self.hotspot.start_ap(2412)
        self.assertEqual(events, ['prepare', 'hostapd'])
        self.assertNotIn('running', [call.kwargs.get('phase') for call in state.call_args_list])
        conf = (self.engine.RUN / 'hostapd.conf').read_text()
        self.assertIn('ap_isolate=1', conf)
        self.assertIn('deny_mac_file=' + str(self.engine.RUN / 'device-deny'), conf)
