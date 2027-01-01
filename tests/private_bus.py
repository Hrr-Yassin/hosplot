"""Run with dbus-run-session. Never connects to the system bus or real engine."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import time
import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import service


class Policy(dbus.service.Object):
    def __init__(self, bus):
        self.allowed = False
        self.name = dbus.service.BusName('org.freedesktop.PolicyKit1', bus)
        super().__init__(bus, '/org/freedesktop/PolicyKit1/Authority')

    @dbus.service.method('org.freedesktop.PolicyKit1.Authority',
                         in_signature='(sa{sv})sa{ss}us', out_signature='(bba{ss})')
    def CheckAuthorization(self, subject, action, details, flags, cancellation):
        if not str(action).startswith('io.github.hrr-yassin.hosplot.'):
            return (False, False, {})
        assert subject[0] == 'system-bus-name' and str(subject[1]['name']).startswith(':')
        assert bool(flags) == action.endswith(('manage', 'share'))
        return (self.allowed or action.endswith('read'), False, {})

    @dbus.service.method('org.example.TestPolicy', in_signature='s', out_signature='')
    def SetServiceState(self, state):
        controller.controller.override = str(state)

    @dbus.service.method('org.example.TestPolicy', in_signature='b', out_signature='')
    def AllowManagement(self, allowed):
        self.allowed = bool(allowed)

    @dbus.service.method('org.example.TestPolicy', in_signature='', out_signature='')
    def Restart(self):
        # Like a Polkit update: the same name gets a new owner and the former one is gone.
        global policy
        self.connection.release_name('org.freedesktop.PolicyKit1')
        self.remove_from_connection()
        policy = Policy(dbus.SessionBus(private=True))
        policy.allowed = self.allowed


class FakeController:
    def __init__(self):
        self.enabled = False
        self.ssid = 'Test'
        self.override = ''

    def status(self):
        return json.dumps({'service': self.override or ('active' if self.enabled else 'inactive'),
                           'phase': self.override or ('running' if self.enabled else 'inactive'),
                           'ssid': self.ssid, 'devices': 1, 'error': ''})

    def connection_qr(self):
        from control import Controller
        from unittest.mock import Mock
        return Controller(engine=Mock(load_config=lambda: dict(ssid=self.ssid, passphrase='test-password'))).connection_qr()

    def set_enabled(self, enabled):
        self.enabled = enabled

    def configure(self, ssid, password):
        if ssid == 'Slow close test':
            time.sleep(.5)
        if ssid == 'subprocess':
            raise subprocess.CalledProcessError(1, ['fake', password], output='SECRET-OUTPUT', stderr='SECRET-STDERR')
        if ssid == 'fail':
            raise ValueError(password)
        self.ssid = ssid


if len(sys.argv) > 1 and sys.argv[1] == 'server':
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    policy = Policy(bus)
    service.Controller = FakeController
    class FakeDevices:
        def __init__(self, controller):
            self.policy = dict(blocked=False, upload_kbps=0, download_kbps=0, quota_bytes=0, quota_action='block')
            self.connected = True
            self.upload = 1000
        def snapshot(self):
            return {'devices': [dict(mac='02:11:22:33:44:55', name='Test phone', ipv4='10.42.0.20',
                connected=self.connected, randomized=True, duration_seconds=12, upload_bps=100, download_bps=200,
                upload_bytes=self.upload, download_bytes=2000, quota_reached=False,
                policy=self.policy)],
                'available': True, 'error': ''}
        def set_policy(self, mac, policy):
            self.policy = policy
        def reset_usage(self, mac):
            self.upload = 0
        def disconnect(self, mac):
            self.connected = False
    service.Devices = FakeDevices
    service.Service.monitor_devices = lambda self: None
    controller = service.Service(bus)
    GLib.MainLoop().run()
else:
    bus = dbus.SessionBus()
    def start():
        process = subprocess.Popen([sys.executable, '-B', __file__, 'server'])
        for _ in range(100):
            if bus.name_has_owner(service.NAME):
                return process
            if process.poll() is not None:
                raise RuntimeError('Private D-Bus server failed')
            time.sleep(.02)
        process.terminate()
        raise RuntimeError('Private D-Bus server not ready')
    for restart in range(2):
        process = start()
        try:
            proxy = dbus.Interface(bus.get_object(service.NAME, service.PATH), service.NAME)
            assert json.loads(proxy.GetStatus(timeout=5))['ssid'] == 'Test'
            for method, args in [('GetConnectionQR', ()), ('SetEnabled', (True,)), ('Configure', ('Name', 'test-password')),
                                 ('SetDevicePolicy', ('02:11:22:33:44:55', '{}')),
                                 ('DisconnectDevice', ('02:11:22:33:44:55',)),
                                 ('ResetDeviceUsage', ('02:11:22:33:44:55',))]:
                try:
                    getattr(proxy, method)(*args, timeout=5)
                except dbus.DBusException as error:
                    assert 'Authorization denied' in str(error)
                    assert 'test-password' not in str(error)
                else:
                    raise AssertionError('Authorization bypass')
            policy = dbus.Interface(bus.get_object('org.freedesktop.PolicyKit1',
                '/org/freedesktop/PolicyKit1/Authority'), 'org.example.TestPolicy')
            policy.AllowManagement(True)
            assert json.loads(proxy.GetDevices(timeout=5))['available']
            assert json.loads(proxy.GetConnectionQR(timeout=5))['password'] == 'test-password'
            proxy.SetDevicePolicy('02:11:22:33:44:55', '{}', timeout=5)
            proxy.DisconnectDevice('02:11:22:33:44:55', timeout=5)
            proxy.ResetDeviceUsage('02:11:22:33:44:55', timeout=5)
            policy.Restart()
            proxy.SetEnabled(True, timeout=5)
            assert json.loads(proxy.GetStatus(timeout=5))['service'] == 'active'
            proxy.Configure('Saved', 'test-password', timeout=5)
            assert json.loads(proxy.GetStatus(timeout=5))['ssid'] == 'Saved'
            for failing in ('fail', 'subprocess'):
                try:
                    proxy.Configure(failing, 'test-password', timeout=5)
                except dbus.DBusException as error:
                    assert error.get_dbus_name() == service.NAME + '.Failed'
                    for secret in ('test-password', 'SECRET-OUTPUT', 'SECRET-STDERR', 'CalledProcessError'):
                        assert secret not in str(error)
                    assert 'Hotspot controller failed' in str(error)
                else:
                    raise AssertionError('Backend failure not propagated')
        finally:
            process.terminate()
            process.wait(timeout=5)
        for _ in range(100):
            if not bus.name_has_owner(service.NAME):
                break
            time.sleep(.02)
    print('Private D-Bus: status, sender authorization, denial, authorized changes, sanitized errors and restart passed.')
