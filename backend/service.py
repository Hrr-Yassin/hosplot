#!/usr/bin/python3
"""System D-Bus API. Authenticate unique bus senders before dispatching work."""
from concurrent.futures import ThreadPoolExecutor
import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
from control import Controller, ControlError
from devices import Devices
import json
import logging
import threading

NAME = 'org.fedoraproject.MobileHotspot1'
PATH = '/org/fedoraproject/MobileHotspot1'


class Service(dbus.service.Object):
    def __init__(self, bus):
        self.controller = Controller()
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.pending = 0
        self.devices = Devices(self.controller)
        self.monitor = threading.Thread(target=self.monitor_devices, daemon=True)
        self.monitor.start()
        self.bus = bus
        self.authority = dbus.Interface(bus.get_object('org.freedesktop.PolicyKit1',
            '/org/freedesktop/PolicyKit1/Authority'), 'org.freedesktop.PolicyKit1.Authority')
        self.name = dbus.service.BusName(NAME, bus, do_not_queue=True)
        super().__init__(bus, PATH)

    def monitor_devices(self):
        while True:
            try:
                self.devices.tick()
            except Exception:
                logging.exception('Device monitor failed')
            threading.Event().wait(2)

    def dispatch(self, sender, action, work, reply, error):
        if self.pending >= 8:
            error(dbus.exceptions.DBusException('Hotspot controller is busy.', name=NAME + '.Busy'))
            return
        self.pending += 1
        def fail(message):
            self.pending -= 1
            error(dbus.exceptions.DBusException(message, name=NAME + '.Failed'))
        def authorized(result):
            if not result[0]:
                fail('Authorization denied or cancelled.')
                return
            future = self.pool.submit(work)
            def finished(future):
                def deliver():
                    try:
                        value = future.result()
                    except ControlError as exc:
                        fail(str(exc))
                    except Exception:
                        # Never expose subprocess output, exception values or credentials.
                        fail('Hotspot controller failed. Check installation and service logs.')
                    else:
                        self.pending -= 1
                        reply(value) if value is not None else reply()
                    return GLib.SOURCE_REMOVE
                GLib.idle_add(deliver)
            future.add_done_callback(finished)
        self.authority.CheckAuthorization(
            ('system-bus-name', {'name': dbus.String(sender, variant_level=1)}),
            'org.fedoraproject.mobile-hotspot.' + action, {},
            dbus.UInt32(1 if action == 'manage' else 0), '',
            reply_handler=authorized, error_handler=lambda _exc: fail('Authorization service unavailable.'),
            timeout=120)

    @dbus.service.method(NAME, in_signature='', out_signature='s',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def GetStatus(self, sender, reply, error):
        self.dispatch(sender, 'read', self.controller.status, reply, error)

    @dbus.service.method(NAME, in_signature='b', out_signature='',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def SetEnabled(self, enabled, sender, reply, error):
        self.dispatch(sender, 'power', lambda: self.controller.set_enabled(bool(enabled)), reply, error)

    @dbus.service.method(NAME, in_signature='ss', out_signature='',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def Configure(self, ssid, password, sender, reply, error):
        self.dispatch(sender, 'manage', lambda: self.controller.configure(str(ssid), str(password)), reply, error)

    @dbus.service.method(NAME, in_signature='', out_signature='s',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def GetDevices(self, sender, reply, error):
        self.dispatch(sender, 'read', lambda: json.dumps(self.devices.snapshot()), reply, error)

    @dbus.service.method(NAME, in_signature='ss', out_signature='',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def SetDevicePolicy(self, mac, policy, sender, reply, error):
        def work():
            try:
                if len(policy) > 1024:
                    raise ValueError('Device policy is too large.')
                self.devices.set_policy(str(mac), json.loads(str(policy)))
            except ValueError:
                raise ControlError('Invalid MAC address or device policy.') from None
        self.dispatch(sender, 'manage', work, reply, error)

    @dbus.service.method(NAME, in_signature='s', out_signature='',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def DisconnectDevice(self, mac, sender, reply, error):
        self.dispatch(sender, 'manage', lambda: self.devices.disconnect(str(mac)), reply, error)

    @dbus.service.method(NAME, in_signature='s', out_signature='',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def ResetDeviceUsage(self, mac, sender, reply, error):
        self.dispatch(sender, 'manage', lambda: self.devices.reset_usage(str(mac)), reply, error)


if __name__ == '__main__':
    DBusGMainLoop(set_as_default=True)
    service = Service(dbus.SystemBus())
    GLib.MainLoop().run()
