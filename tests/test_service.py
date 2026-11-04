from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
from concurrent.futures import ThreadPoolExecutor
import threading
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from service import Service
from control import ControlError

MAC = '02:11:22:33:44:55'

class DeviceServiceTests(unittest.TestCase):
    def test_connection_qr_uses_active_session_read_authorization(self):
        api = object.__new__(Service)
        api.controller = Mock()
        api.dispatch = Mock()
        reply, error = Mock(), Mock()
        api.GetConnectionQR(':1.42', reply, error)
        api.dispatch.assert_called_once_with(':1.42', 'read',
                                             api.controller.connection_qr, reply, error)

    def test_reads_complete_while_mutation_is_blocked(self):
        api = object.__new__(Service)
        api.pool = ThreadPoolExecutor(max_workers=1)
        api.read_pool = ThreadPoolExecutor(max_workers=2)
        api.pending = api.read_pending = 0
        api.authority = Mock()
        api.authority.CheckAuthorization.side_effect = lambda *a, **kw: kw['reply_handler']((True,))
        entered, release, read = threading.Event(), threading.Event(), threading.Event()
        def blocked():
            entered.set()
            release.wait(3)
        try:
            with patch('service.GLib.idle_add', side_effect=lambda callback: callback()):
                api.dispatch(':1.1', 'manage', blocked, Mock(), self.fail)
                self.assertTrue(entered.wait(1))
                api.dispatch(':1.1', 'manage', lambda: None, Mock(), self.fail)
                api.dispatch(':1.1', 'read', lambda: 'status', lambda value: read.set(), self.fail)
                self.assertTrue(read.wait(1), 'Read queued behind mutations')
        finally:
            release.set()
            api.pool.shutdown()
            api.read_pool.shutdown()

    def test_device_methods_return_fixed_safe_errors(self):
        api = object.__new__(Service)
        api.devices = Mock()
        api.dispatch = lambda sender, action, work, reply, error: work()
        for method, operation in [(api.DisconnectDevice, 'disconnect'), (api.ResetDeviceUsage, 'reset_usage')]:
            for exception, expected in [
                (ValueError('The hotspot is not active.'), 'The hotspot is not active.'),
                (ValueError('Device history is full (512 MAC addresses). private'), 'Device history is full. Ask an administrator to archive it.'),
                (ValueError('SECRET subprocess output'), 'Invalid device policy or device request.'),
                (RuntimeError('SECRET exception'), 'Device operation failed. Check networking dependencies.'),
            ]:
                with self.subTest(method=operation, exception=type(exception)):
                    getattr(api.devices, operation).side_effect = exception
                    with self.assertRaises(ControlError) as caught:
                        method(MAC, 'sender', Mock(), Mock())
                    self.assertEqual(str(caught.exception), expected)
            with self.assertRaisesRegex(ControlError, '^Invalid MAC address.$'):
                method('invalid', 'sender', Mock(), Mock())

    def test_policy_runtime_error_is_sanitized(self):
        api = object.__new__(Service)
        api.devices = Mock()
        api.devices.set_policy.side_effect = RuntimeError('SECRET')
        with self.assertRaisesRegex(ControlError, '^Device operation failed'):
            api.device_work('set_policy', MAC, '{}')
