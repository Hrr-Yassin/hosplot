# SPDX-License-Identifier: GPL-3.0-or-later
"""System D-Bus API. Authenticate unique bus senders before dispatching work."""
from concurrent.futures import ThreadPoolExecutor
import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
from control import Controller, load_engine
from devices import Devices
from errors import ControlError
import json
import logging
import threading
import traceback

NAME = 'io.github.hrr_yassin.Hosplot'
PATH = '/io/github/hrr_yassin/Hosplot'
READS = ('read', 'share')
INTERACTIVE = ('manage', 'share')  # Polkit may ask for authentication, if so configured


class Service(dbus.service.Object):
    def __init__(self, bus):
        self.controller = Controller()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.read_pool = ThreadPoolExecutor(max_workers=2)
        self.read_pending = 0
        self.pending = 0
        self.devices = Devices(self.controller)
        self.monitor = threading.Thread(target=self.monitor_devices, daemon=True)
        self.monitor.start()
        self.bus = bus
        # Updates restart Polkit, so address it by name rather than by its current process.
        self.authority = dbus.Interface(bus.get_object('org.freedesktop.PolicyKit1',
            '/org/freedesktop/PolicyKit1/Authority', follow_name_owner_changes=True),
            'org.freedesktop.PolicyKit1.Authority')
        self.name = dbus.service.BusName(NAME, bus, do_not_queue=True)
        super().__init__(bus, PATH)

    def monitor_devices(self):
        while True:
            try:
                self.devices.tick()
            except Exception as exc:
                logging.error('Device monitor failed (%s): %s', type(exc).__name__,
                              [(frame.filename, frame.lineno, frame.name)
                               for frame in traceback.extract_tb(exc.__traceback__)])
            threading.Event().wait(2)

    def dispatch(self, sender, action, work, reply, error):
        counter = 'read_pending' if action in READS else 'pending'
        if getattr(self, counter) >= 8:
            error(dbus.exceptions.DBusException('Hotspot controller is busy.', name=NAME + '.Busy'))
            return
        setattr(self, counter, getattr(self, counter) + 1)
        def fail(message):
            setattr(self, counter, getattr(self, counter) - 1)
            error(dbus.exceptions.DBusException(message, name=NAME + '.Failed'))
        def authorized(result):
            if not result[0]:
                logging.warning('Request refused by Polkit: %s', action)
                fail('Authorization denied or cancelled.')
                return
            future = (self.read_pool if action in READS else self.pool).submit(work)
            def finished(future):
                def deliver():
                    try:
                        value = future.result()
                    except ControlError as exc:
                        # Composed for users, so it contains neither credentials nor raw output.
                        logging.warning('Request failed (%s): %s', action, exc)
                        fail(str(exc))
                    except Exception as exc:
                        logging.error('Controller operation failed (%s): %s', type(exc).__name__,
                                      [(frame.filename, frame.lineno, frame.name)
                               for frame in traceback.extract_tb(exc.__traceback__)])
                        # Never expose subprocess output, exception values or credentials.
                        fail('Hotspot controller failed. Check installation and service logs.')
                    else:
                        setattr(self, counter, getattr(self, counter) - 1)
                        reply(value) if value is not None else reply()
                    return GLib.SOURCE_REMOVE
                GLib.idle_add(deliver)
            future.add_done_callback(finished)
        self.authority.CheckAuthorization(
            ('system-bus-name', {'name': dbus.String(sender, variant_level=1)}),
            'io.github.hrr-yassin.hosplot.' + action, {},
            dbus.UInt32(1 if action in INTERACTIVE else 0), '',
            reply_handler=authorized, error_handler=lambda _exc: fail('Authorization service unavailable.'),
            timeout=120)

    @dbus.service.method(NAME, in_signature='', out_signature='s',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def GetStatus(self, sender, reply, error):
        self.dispatch(sender, 'read', self.controller.status, reply, error)

    @dbus.service.method(NAME, in_signature='', out_signature='s',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def GetConnectionQR(self, sender, reply, error):
        # Reveals the Wi-Fi password: a separate action lets administrators restrict it.
        self.dispatch(sender, 'share', self.controller.connection_qr, reply, error)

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

    def device_work(self, operation, mac, policy=None):
        from devices import mac_address
        try:
            mac = mac_address(str(mac))
        except ValueError:
            raise ControlError('Invalid MAC address.') from None
        try:
            if operation == 'set_policy':
                if len(policy) > 1024:
                    raise ValueError()
                self.devices.set_policy(mac, json.loads(str(policy)))
            else:
                getattr(self.devices, operation)(mac)
        except ValueError as exc:
            # Match known internal conditions, never return arbitrary exception text.
            message = str(exc)
            if message == 'The hotspot is not active.':
                raise ControlError('The hotspot is not active.') from None
            if message.startswith('Device history is full (512 MAC addresses).'):
                raise ControlError('Device history is full. Ask an administrator to archive it.') from None
            raise ControlError('Invalid device policy or device request.') from None
        except RuntimeError:
            raise ControlError('Device operation failed. Check networking dependencies.') from None

    @dbus.service.method(NAME, in_signature='ss', out_signature='',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def SetDevicePolicy(self, mac, policy, sender, reply, error):
        self.dispatch(sender, 'manage', lambda: self.device_work('set_policy', mac, policy), reply, error)

    @dbus.service.method(NAME, in_signature='s', out_signature='',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def DisconnectDevice(self, mac, sender, reply, error):
        self.dispatch(sender, 'manage', lambda: self.device_work('disconnect', mac), reply, error)

    @dbus.service.method(NAME, in_signature='s', out_signature='',
                         sender_keyword='sender', async_callbacks=('reply', 'error'))
    def ResetDeviceUsage(self, mac, sender, reply, error):
        self.dispatch(sender, 'manage', lambda: self.device_work('reset_usage', mac), reply, error)


if __name__ == '__main__':
    DBusGMainLoop(set_as_default=True)
    try:
        # Before anything reads them: import former settings and create a unique Wi-Fi password.
        load_engine().ensure_config()
    except Exception as exc:
        logging.error('Configuration needs attention (%s). Run: sudo hosplot doctor', type(exc).__name__)
    service = Service(dbus.SystemBus())
    GLib.MainLoop().run()
