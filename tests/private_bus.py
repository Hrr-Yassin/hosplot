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
        self.name = dbus.service.BusName('org.freedesktop.PolicyKit1', bus)
        super().__init__(bus, '/org/freedesktop/PolicyKit1/Authority')

    @dbus.service.method('org.freedesktop.PolicyKit1.Authority',
                         in_signature='(sa{sv})sa{ss}us', out_signature='(bba{ss})')
    def CheckAuthorization(self, subject, action, details, flags, cancellation):
        assert subject[0] == 'system-bus-name' and str(subject[1]['name']).startswith(':')
        assert bool(flags) == action.endswith('manage')
        return (not action.endswith('manage'), False, {})


class FakeController:
    def status(self):
        return json.dumps({'service': 'inactive', 'ssid': 'Test', 'devices': -1})

    def set_enabled(self, enabled):
        raise AssertionError('Denied operation reached backend')

    def configure(self, ssid, password):
        raise AssertionError('Denied operation reached backend')


if len(sys.argv) > 1 and sys.argv[1] == 'server':
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    policy = Policy(bus)
    service.Controller = FakeController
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
            for method, args in [('SetEnabled', (True,)), ('Configure', ('Name', 'test-password'))]:
                try:
                    getattr(proxy, method)(*args, timeout=5)
                except dbus.DBusException as error:
                    assert 'Authorization denied' in str(error)
                    assert 'test-password' not in str(error)
                else:
                    raise AssertionError('Authorization bypass')
        finally:
            process.terminate()
            process.wait(timeout=5)
        for _ in range(100):
            if not bus.name_has_owner(service.NAME):
                break
            time.sleep(.02)
    print('Private D-Bus: status, sender authorization, denial, sanitized errors and restart passed.')
