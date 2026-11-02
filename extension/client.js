import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export const NAME = 'org.fedoraproject.MobileHotspot1';
export const PATH = '/org/fedoraproject/MobileHotspot1';

export function call(method, parameters, cancellable = null) {
    return new Promise((resolve, reject) => {
        Gio.DBus.system.call(NAME, PATH, NAME, method, parameters,
            ['GetStatus', 'GetDevices'].includes(method) ? new GLib.VariantType('(s)') : null,
            Gio.DBusCallFlags.NONE, 180000, cancellable, (connection, result) => {
                try {
                    const value = connection.call_finish(result).deepUnpack();
                    resolve(['GetStatus', 'GetDevices'].includes(method) ? JSON.parse(value[0]) : null);
                } catch (error) {
                    reject(error);
                }
            });
    });
}

export function errorMessage(error) {
    if (error.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
        return null;
    // Never display raw transport errors, which may contain method arguments.
    return 'Operation failed or authorization was cancelled. Check that the desktop controller is installed. For hotspot failures, run sudo fedora-mobile-hotspot doctor.';
}
